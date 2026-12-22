"""Video outputs: virtual camera (pyvirtualcam) and a debug preview window."""

from __future__ import annotations

from abc import ABC, abstractmethod

import cv2
import numpy as np

from .settings import OutputSettings


class OutputError(Exception):
    pass


class VideoOutput(ABC):
    """Contract: ``open`` once, ``send`` BGR frames of the configured size,
    ``close`` to release the device. Size/format stay constant per session."""

    name = "output"
    device: str | None = None

    @abstractmethod
    def open(self): ...

    @abstractmethod
    def send(self, frame_bgr: np.ndarray): ...

    @abstractmethod
    def close(self): ...


class VirtualCamOutput(VideoOutput):
    def __init__(self, cfg: OutputSettings):
        self.cfg = cfg
        self.name = cfg.backend
        self._cam = None

    def open(self):
        try:
            import pyvirtualcam
        except ImportError as exc:  # pragma: no cover - dependency missing
            raise OutputError(f"pyvirtualcam is not installed: {exc}") from exc
        try:
            self._cam = pyvirtualcam.Camera(
                width=self.cfg.width,
                height=self.cfg.height,
                fps=self.cfg.fps,
                fmt=pyvirtualcam.PixelFormat.BGR,
                backend=self.cfg.backend,
                device=self.cfg.device,
            )
        except Exception as exc:
            hint = {
                "obs": "Install OBS Studio 26+ and start its Virtual Camera once so the driver is "
                       "registered; stop OBS's own 'Start Virtual Camera' while Gesture Studio publishes.",
                "unitycapture": "Install and register the Unity Capture driver.",
            }.get(self.cfg.backend, "")
            raise OutputError(f"Could not start virtual camera backend '{self.cfg.backend}': {exc}. {hint}") from exc
        self.device = self._cam.device

    def send(self, frame_bgr):
        self._cam.send(frame_bgr)

    def close(self):
        if self._cam is not None:
            self._cam.close()
            self._cam = None


class PreviewWindowOutput(VideoOutput):
    """OpenCV window for checking the output without OBS. All window calls
    happen on the publishing thread."""

    name = "window"
    device = "OpenCV window 'Gesture Studio output'"
    TITLE = "Gesture Studio output"

    def __init__(self, cfg: OutputSettings):
        self.cfg = cfg
        self._shown = False
        self.closed_by_user = False

    def open(self):
        pass

    def send(self, frame_bgr):
        cv2.imshow(self.TITLE, frame_bgr)
        self._shown = True
        key = cv2.waitKey(1) & 0xFF
        if key in (ord("q"), 27):
            self.closed_by_user = True
        elif cv2.getWindowProperty(self.TITLE, cv2.WND_PROP_VISIBLE) < 1:
            self.closed_by_user = True

    def close(self):
        if self._shown:
            cv2.destroyWindow(self.TITLE)
            cv2.waitKey(1)
            self._shown = False


def create_output(cfg: OutputSettings) -> VideoOutput:
    if cfg.backend == "window":
        return PreviewWindowOutput(cfg)
    return VirtualCamOutput(cfg)


def probe_outputs(backends=("obs", "unitycapture")) -> list[tuple[str, bool, str]]:
    """Try to start each virtual camera backend briefly.
    Returns ``(backend, available, device-or-error)``."""
    results = []
    for backend in backends:
        cfg = OutputSettings(backend=backend, width=640, height=480, fps=30)
        out = VirtualCamOutput(cfg)
        try:
            out.open()
            results.append((backend, True, out.device or ""))
        except OutputError as exc:
            results.append((backend, False, str(exc.__cause__ or exc)))
        finally:
            out.close()
    return results
