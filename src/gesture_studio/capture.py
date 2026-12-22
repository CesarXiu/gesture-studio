"""Webcam capture: device probing and a background reader thread that keeps
only the latest frame (bounded buffer of one) and reconnects on failure."""

from __future__ import annotations

import logging
import sys
import threading
import time
from dataclasses import dataclass, field

import cv2
import numpy as np

from .settings import InputSettings

log = logging.getLogger(__name__)

_BACKENDS = {
    "dshow": cv2.CAP_DSHOW,
    "msmf": cv2.CAP_MSMF,
    "any": cv2.CAP_ANY,
}

# after this many consecutive failed reads the device is considered lost
MAX_CONSECUTIVE_FAILURES = 30
RECONNECT_DELAY_S = 2.0


class CaptureError(Exception):
    pass


def _api(backend: str) -> int:
    if backend == "dshow" and sys.platform != "win32":
        return cv2.CAP_ANY
    return _BACKENDS[backend]


def open_camera(cfg: InputSettings) -> cv2.VideoCapture:
    """Open the configured webcam or raise ``CaptureError``."""
    cap = cv2.VideoCapture(cfg.deviceIndex, _api(cfg.backend))
    if not cap.isOpened():
        cap.release()
        raise CaptureError(
            f"Could not open webcam index {cfg.deviceIndex} with backend '{cfg.backend}'. "
            "Run 'studio.py devices' to list cameras, and make sure no other program is using it."
        )
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, cfg.width)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, cfg.height)
    cap.set(cv2.CAP_PROP_FPS, cfg.fps)
    if cfg.fourcc:
        cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*cfg.fourcc))
    return cap


@dataclass
class DeviceInfo:
    index: int
    opened: bool
    width: int = 0
    height: int = 0
    fps: float = 0.0
    frame_ok: bool = False
    black: bool = False
    preview: np.ndarray | None = field(default=None, repr=False)  # last probed frame

    def describe(self) -> str:
        if not self.opened:
            return f"[{self.index}] not available"
        if not self.frame_ok:
            return f"[{self.index}] opens but returns no frames"
        note = "  (frames are black - probably not a usable camera)" if self.black else ""
        return f"[{self.index}] {self.width}x{self.height} @ {self.fps:.0f} fps{note}"


def probe_devices(cfg: InputSettings, max_index: int = 5, stop_after_missing: int = 2) -> list[DeviceInfo]:
    """Open indices 0..max_index-1 with the configured backend/format and
    grab a few frames. Must not be run while a session owns the webcam.

    OpenCV does not expose device names, so devices are identified by index;
    indices can change when cameras are plugged or unplugged."""
    found: list[DeviceInfo] = []
    missing = 0
    for index in range(max_index):
        probe_cfg = InputSettings(**{**cfg.__dict__, "deviceIndex": index})
        try:
            cap = open_camera(probe_cfg)
        except CaptureError:
            found.append(DeviceInfo(index, opened=False))
            missing += 1
            if missing >= stop_after_missing:
                break
            continue
        missing = 0
        info = DeviceInfo(
            index,
            opened=True,
            width=int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)),
            height=int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)),
            fps=float(cap.get(cv2.CAP_PROP_FPS) or 0.0),
        )
        frame = None
        for _ in range(10):  # some cameras deliver a few dark frames first
            ok, f = cap.read()
            if ok and f is not None:
                frame = f
        cap.release()
        if frame is not None:
            info.frame_ok = True
            info.black = float(np.mean(frame)) < 3.0
            info.preview = frame
        found.append(info)
    return found


class CameraWorker:
    """Owns the webcam. Reads continuously on its own thread and publishes
    the most recent (optionally mirrored) frame; older frames are dropped."""

    def __init__(self, cfg: InputSettings, cap: cv2.VideoCapture):
        self.cfg = cfg
        self._cap: cv2.VideoCapture | None = cap
        self._cond = threading.Condition()
        self._frame: np.ndarray | None = None
        self._seq = 0
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, name="capture", daemon=True)
        self.connected = True
        self.frames_read = 0
        self.last_error: str | None = None

    @property
    def size(self) -> tuple[int, int]:
        if self._cap is None:
            return self.cfg.width, self.cfg.height
        return int(self._cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(self._cap.get(cv2.CAP_PROP_FRAME_HEIGHT))

    def start(self):
        self._thread.start()

    def stop(self, timeout: float = 5.0):
        self._stop.set()
        with self._cond:
            self._cond.notify_all()
        if self._thread.is_alive():
            self._thread.join(timeout)
        self._release()

    def latest(self) -> tuple[np.ndarray | None, int]:
        with self._cond:
            return self._frame, self._seq

    def wait_newer(self, seq: int, timeout: float) -> tuple[np.ndarray | None, int]:
        """Block until a frame newer than ``seq`` exists (or timeout/stop)."""
        with self._cond:
            self._cond.wait_for(lambda: self._seq > seq or self._stop.is_set(), timeout)
            return self._frame, self._seq

    def _release(self):
        if self._cap is not None:
            self._cap.release()
            self._cap = None

    def _run(self):
        failures = 0
        try:
            while not self._stop.is_set():
                if self._cap is None:
                    self._reconnect()
                    continue
                ok, frame = self._cap.read()
                if not ok or frame is None:
                    failures += 1
                    if failures >= MAX_CONSECUTIVE_FAILURES:
                        self.last_error = f"Webcam index {self.cfg.deviceIndex} stopped delivering frames"
                        log.warning("%s; reconnecting...", self.last_error)
                        self.connected = False
                        self._release()
                        failures = 0
                    else:
                        time.sleep(0.01)
                    continue
                failures = 0
                if self.cfg.mirror:
                    frame = cv2.flip(frame, 1)
                with self._cond:
                    self._frame = frame
                    self._seq += 1
                    self.frames_read += 1
                    self._cond.notify_all()
        finally:
            self._release()

    def _reconnect(self):
        if self._stop.wait(RECONNECT_DELAY_S):
            return
        try:
            self._cap = open_camera(self.cfg)
            self.connected = True
            self.last_error = None
            log.info("Webcam index %d reconnected", self.cfg.deviceIndex)
        except CaptureError as exc:
            self.last_error = str(exc)
