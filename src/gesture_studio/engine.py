"""Headless engine: one session owns the webcam, the trackers and the
virtual camera.

Threads per session:
  capture   reads the webcam, keeps only the latest frame (CameraWorker)
  detect    runs MediaPipe + rules + stabilization at ``detection.fps``
  publish   renders and sends frames at ``output.fps``, repeating the last
            content when detection is slower or the webcam is lost

``Engine`` is the contract the console tool uses today and the desktop UI /
tray will use later: ``start(settings)``, ``stop()``, ``status()``.
"""

from __future__ import annotations

import logging
import threading
import time
from dataclasses import dataclass, field

from .capture import CameraWorker, CaptureError, open_camera
from .catalog import NEUTRAL_GESTURE
from .output import OutputError, PreviewWindowOutput, VideoOutput, create_output
from .recognition import Recognizer
from .rendering import ContentError, ContentLibrary, Renderer
from .settings import AppSettings
from .tracking import MediaPipeTracker, TrackingError

log = logging.getLogger(__name__)

STOPPED, STARTING, RUNNING, RECONNECTING, STOPPING, ERROR = (
    "stopped", "starting", "running", "reconnecting", "stopping", "error",
)

# errors raised by ``start`` that have a user-facing explanation
StartError = (CaptureError, TrackingError, ContentError, OutputError)


@dataclass
class EngineStatus:
    state: str = STOPPED
    gesture: str = NEUTRAL_GESTURE
    raw_gesture: str = NEUTRAL_GESTURE
    camera_index: int | None = None
    camera_size: tuple[int, int] | None = None
    camera_connected: bool = False
    camera_error: str | None = None
    output_backend: str | None = None
    output_device: str | None = None
    output_mode: str | None = None
    capture_fps: float = 0.0
    detection_fps: float = 0.0
    output_fps: float = 0.0
    error: str | None = None
    warnings: list[str] = field(default_factory=list)


class _Rate:
    """Frames-per-second over a sliding interval."""

    def __init__(self):
        self.count = 0
        self._last_count = 0
        self._last_t = time.monotonic()
        self.value = 0.0

    def sample(self) -> float:
        now = time.monotonic()
        dt = now - self._last_t
        if dt >= 1.0:
            self.value = (self.count - self._last_count) / dt
            self._last_count, self._last_t = self.count, now
        return self.value


class Engine:
    def __init__(self):
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._threads: list[threading.Thread] = []
        self._status = EngineStatus()
        self._settings: AppSettings | None = None
        self._camera: CameraWorker | None = None
        self._tracker: MediaPipeTracker | None = None
        self._library: ContentLibrary | None = None
        self._output: VideoOutput | None = None
        self._recognition = None  # latest Recognition, read by the publisher
        self._detect_rate = _Rate()
        self._output_rate = _Rate()
        self._capture_rate = _Rate()

    # ---- public contract ---------------------------------------------------
    def start(self, settings: AppSettings) -> EngineStatus:
        """Open every device and start the session threads. Raises one of
        ``StartError`` (with a readable message) if something is missing;
        in that case everything opened so far is released."""
        settings.validate()
        with self._lock:
            if self._status.state not in (STOPPED, ERROR):
                raise RuntimeError(f"Engine already {self._status.state}")
            self._status = EngineStatus(state=STARTING, output_mode=settings.output.mode)
        self._settings = settings
        self._stop.clear()
        self._recognition = None
        try:
            log.info("Loading MediaPipe models...")
            self._tracker = MediaPipeTracker()
            log.info("Loading content...")
            self._library = ContentLibrary()
            log.info("Opening webcam index %d (%s)...", settings.input.deviceIndex, settings.input.backend)
            cap = open_camera(settings.input)
            self._camera = CameraWorker(settings.input, cap)
            log.info("Starting output '%s'...", settings.output.backend)
            self._output = create_output(settings.output)
            self._output.open()
        except BaseException as exc:
            self._release()
            with self._lock:
                self._status.state = ERROR
                self._status.error = str(exc)
            raise

        with self._lock:
            s = self._status
            s.camera_index = settings.input.deviceIndex
            s.camera_size = self._camera.size
            s.camera_connected = True
            s.output_backend = self._output.name
            s.output_device = self._output.device
            if s.camera_size != (settings.input.width, settings.input.height):
                s.warnings.append(
                    f"Webcam delivers {s.camera_size[0]}x{s.camera_size[1]} instead of the requested "
                    f"{settings.input.width}x{settings.input.height}"
                )
            s.state = RUNNING

        self._camera.start()
        self._threads = [
            threading.Thread(target=self._guard(self._detect_loop), name="detect", daemon=True),
            threading.Thread(target=self._guard(self._publish_loop), name="publish", daemon=True),
        ]
        for t in self._threads:
            t.start()
        return self.status()

    def stop(self, timeout: float = 5.0) -> None:
        """Stop the session and release webcam, trackers and output. Safe to
        call more than once and from any thread except the session's own."""
        with self._lock:
            if self._status.state in (STOPPED,):
                return
            failed = self._status.state == ERROR
            self._status.state = STOPPING
        self._stop.set()
        for t in self._threads:
            if t is not threading.current_thread():
                t.join(timeout)
        self._threads = []
        self._release()
        with self._lock:
            self._status.state = ERROR if failed else STOPPED
            self._status.camera_connected = False
        log.info("Engine stopped; webcam and output released")

    def status(self) -> EngineStatus:
        with self._lock:
            s = self._status
            if self._camera is not None:
                self._capture_rate.count = self._camera.frames_read
                s.capture_fps = self._capture_rate.sample()
                s.camera_connected = self._camera.connected
                s.camera_error = None if self._camera.connected else self._camera.last_error
                if s.state in (RUNNING, RECONNECTING):
                    s.state = RUNNING if self._camera.connected else RECONNECTING
            s.detection_fps = self._detect_rate.sample()
            s.output_fps = self._output_rate.sample()
            return EngineStatus(**{**s.__dict__, "warnings": list(s.warnings)})

    def request_stop(self) -> None:
        """Ask the session to stop without blocking (signal handlers, tray).
        Call ``stop()`` afterwards to wait for the release of the devices."""
        self._stop.set()

    def wait(self, timeout: float | None = None) -> bool:
        """Block until the session is asked to stop. True if stopping."""
        return self._stop.wait(timeout)

    @property
    def running(self) -> bool:
        return self._status.state in (STARTING, RUNNING, RECONNECTING)

    # ---- session threads ---------------------------------------------------
    def _guard(self, fn):
        def run():
            try:
                fn()
            except Exception as exc:  # keep the process alive, surface the error
                log.exception("Thread %s failed", threading.current_thread().name)
                with self._lock:
                    self._status.state = ERROR
                    self._status.error = f"{threading.current_thread().name}: {exc}"
                self._stop.set()
        return run

    def _detect_loop(self):
        cfg = self._settings.detection
        recognizer = Recognizer(self._tracker, cfg.stableFrames, cfg.neutralFallbackMs)
        interval = 1.0 / cfg.fps
        seq = 0
        next_at = time.monotonic()
        while not self._stop.is_set():
            delay = next_at - time.monotonic()
            if delay > 0 and self._stop.wait(delay):
                break
            frame, new_seq = self._camera.wait_newer(seq, timeout=0.5)
            if frame is None or new_seq == seq:
                continue
            seq = new_seq
            next_at = max(next_at + interval, time.monotonic())
            result = recognizer.process(frame)
            self._recognition = result
            self._detect_rate.count += 1
            if result.changed:
                log.info("Gesture: %s", result.gesture)
            with self._lock:
                self._status.gesture = result.gesture
                self._status.raw_gesture = result.raw

    def _publish_loop(self):
        out_cfg = self._settings.output
        renderer = Renderer(out_cfg, self._library)
        renderer.set_gesture(NEUTRAL_GESTURE)
        interval = 1.0 / out_cfg.fps
        overlay = out_cfg.mode == "webcam_overlay"
        next_at = time.monotonic()
        try:
            self._publish_frames(renderer, interval, overlay, next_at)
        finally:
            # window outputs must be closed on the thread that created them
            self._output.close()

    def _publish_frames(self, renderer, interval, overlay, next_at):
        while not self._stop.is_set():
            rec = self._recognition
            if rec is not None:
                renderer.set_gesture(rec.gesture)
            webcam = self._camera.latest()[0] if overlay else None
            frame = renderer.render(webcam, rec.face_x if rec else None)
            self._output.send(frame)
            self._output_rate.count += 1
            if isinstance(self._output, PreviewWindowOutput) and self._output.closed_by_user:
                log.info("Preview window closed; stopping")
                self._stop.set()
                break
            next_at += interval
            delay = next_at - time.monotonic()
            if delay > 0:
                self._stop.wait(delay)
            else:
                next_at = time.monotonic()  # fell behind: don't try to catch up

    # ---- cleanup -----------------------------------------------------------
    def _release(self):
        for name, closer in (
            ("camera", lambda: self._camera and self._camera.stop()),
            ("output", lambda: self._output and self._output.close()),
            ("tracker", lambda: self._tracker and self._tracker.close()),
            ("content", lambda: self._library and self._library.close()),
        ):
            try:
                closer()
            except Exception:
                log.exception("Error releasing %s", name)
        self._camera = self._output = self._tracker = self._library = None
