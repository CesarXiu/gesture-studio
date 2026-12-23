"""Image providers that feed QML ``Image`` elements.

    image://frames/camera/<n>   live webcam (with hand landmarks), downscaled
    image://frames/output/<n>   what is being sent to OBS
    image://media/<imageId>/<v> library image/video thumbnail
    image://probe/<index>/<n>   snapshot taken while scanning cameras

The trailing counter only defeats QML's cache so a new frame is requested."""

from __future__ import annotations

from PySide6.QtCore import QSize
from PySide6.QtGui import QColor, QImage
from PySide6.QtQuick import QQuickImageProvider

from .common import bgr_to_qimage, draw_hands, fit_width, media_thumbnail

PREVIEW_WIDTH = 960


def _empty() -> QImage:
    img = QImage(16, 9, QImage.Format.Format_ARGB32)
    img.fill(QColor(0, 0, 0, 0))
    return img


class FrameProvider(QQuickImageProvider):
    def __init__(self, ctl):
        super().__init__(QQuickImageProvider.ImageType.Image)
        self.ctl = ctl

    def requestImage(self, id_: str, size: QSize, requested: QSize) -> QImage:
        eng = self.ctl.engine
        kind = id_.split("/", 1)[0]
        if kind == "camera":
            frame = eng.latest_camera_frame()
            if frame is None:
                return _empty()
            rec = eng.last_recognition()
            frame = draw_hands(fit_width(frame, PREVIEW_WIDTH), rec.hands if rec else None)
        else:
            frame = eng.latest_output_frame()
            if frame is None:
                return _empty()
            frame = fit_width(frame, PREVIEW_WIDTH)
        return bgr_to_qimage(frame)


class MediaProvider(QQuickImageProvider):
    """Resolves image ids through the backend's current library paths."""

    def __init__(self, backend):
        super().__init__(QQuickImageProvider.ImageType.Image)
        self.backend = backend

    def requestImage(self, id_: str, size: QSize, requested: QSize) -> QImage:
        path = self.backend.media_files.get(id_.split("/", 1)[0])
        if path is None:
            return _empty()
        side = max(requested.width(), requested.height(), 256) if requested.isValid() else 256
        img = media_thumbnail(path, min(side, 512))
        return img if not img.isNull() else _empty()


class ProbeProvider(QQuickImageProvider):
    def __init__(self, backend):
        super().__init__(QQuickImageProvider.ImageType.Image)
        self.backend = backend

    def requestImage(self, id_: str, size: QSize, requested: QSize) -> QImage:
        try:
            frame = self.backend.probe_previews.get(int(id_.split("/", 1)[0]))
        except ValueError:
            frame = None
        if frame is None:
            return _empty()
        return bgr_to_qimage(fit_width(frame, 480))
