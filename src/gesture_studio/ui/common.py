"""Shared UI helpers: brand colours, frame/thumbnail conversion, background tasks."""

from __future__ import annotations

import logging
import threading
from collections import OrderedDict
from pathlib import Path

import cv2
import numpy as np
from PySide6.QtCore import QObject, QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QIcon, QImage, QPainter, QPixmap

from ..library import VIDEO_EXTENSIONS
from ..paths import LOGO
from ..rendering import open_video
from ..rules import HAND_CONNECTIONS

# Brand palette (taken from assets/logo.png); the QML Theme mirrors it.
PURPLE = "#8a3dee"
ORANGE = "#f26a0c"
YELLOW = "#ffc542"
OK_COLOR = "#3ddc97"
WARN_COLOR = YELLOW
ERROR_COLOR = "#ff5d6c"
MUTED = "#8f8bb5"


# ---- frames and images --------------------------------------------------------
def bgr_to_qimage(frame: np.ndarray) -> QImage:
    h, w = frame.shape[:2]
    frame = np.ascontiguousarray(frame)
    return QImage(frame.data, w, h, frame.strides[0], QImage.Format.Format_BGR888).copy()


def fit_width(frame: np.ndarray, width: int) -> np.ndarray:
    """Downscale a frame for on-screen previews (never upscales)."""
    h, w = frame.shape[:2]
    if w <= width:
        return frame
    return cv2.resize(frame, (width, int(h * width / w)), interpolation=cv2.INTER_AREA)


def draw_hands(frame: np.ndarray, hands) -> np.ndarray:
    """Draw hand observations (aspect-corrected coords) onto a copy."""
    out = frame.copy()
    if not hands:
        return out
    h, w = out.shape[:2]
    aspect = w / h
    thick = max(1, w // 480)
    for hand in hands:
        pts = [(int(p[0] / aspect * w), int(p[1] * h)) for p in hand.points]
        for a, b in HAND_CONNECTIONS:
            cv2.line(out, pts[a], pts[b], (66, 197, 255), thick + 1, cv2.LINE_AA)   # brand yellow (BGR)
        for x, y in pts:
            cv2.circle(out, (x, y), thick + 2, (12, 106, 242), -1, cv2.LINE_AA)     # brand orange (BGR)
    return out


# Thumbnails shown by the QML pages, least recently used first. Bounded by
# bytes and emptied when the QML interface is released to the tray.
THUMB_CACHE_BYTES = 12 * 1024 * 1024
_thumb_cache: OrderedDict[tuple[str, float, int], QImage] = OrderedDict()
_thumb_bytes = 0
_thumb_lock = threading.Lock()


def _thumb_side(size: int) -> int:
    """Round requests to two sizes so one file has at most two variants."""
    return 256 if size <= 256 else 512


def media_thumbnail(path: Path, size: int = 256) -> QImage:
    """Thumbnail for an image or the first frame of a video (cached)."""
    global _thumb_bytes
    size = _thumb_side(size)
    try:
        key = (str(path), path.stat().st_mtime, size)
    except OSError:
        return QImage()
    with _thumb_lock:
        img = _thumb_cache.get(key)
        if img is not None:
            _thumb_cache.move_to_end(key)
            return img
    img = QImage()
    if path.suffix.lower() in VIDEO_EXTENSIONS:
        cap = open_video(path)
        ok, frame = cap.read()
        cap.release()
        if ok:
            img = bgr_to_qimage(fit_width(frame, size * 2))
    else:
        img = QImage(str(path))
    if not img.isNull():
        img = img.scaled(size, size, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
    with _thumb_lock:
        # an edited file gets a new mtime: forget its old variants
        for old in [k for k in _thumb_cache if k[0] == key[0] and k[1] != key[1]]:
            _thumb_bytes -= _thumb_cache.pop(old).sizeInBytes()
        _thumb_cache[key] = img
        _thumb_bytes += img.sizeInBytes()
        while _thumb_bytes > THUMB_CACHE_BYTES and len(_thumb_cache) > 1:
            _thumb_bytes -= _thumb_cache.popitem(last=False)[1].sizeInBytes()
    return img


def clear_thumbnails():
    """Drop every cached thumbnail (the QML interface was released)."""
    global _thumb_bytes
    with _thumb_lock:
        _thumb_cache.clear()
        _thumb_bytes = 0


# ---- logo / icons ---------------------------------------------------------------
_LOGO: QPixmap | None = None


def logo_pixmap() -> QPixmap:
    """The app logo (assets/logo.png), loaded once. Null pixmap if missing."""
    global _LOGO
    if _LOGO is None:
        _LOGO = QPixmap(str(LOGO)) if LOGO.exists() else QPixmap()
    return _LOGO


def status_icon(color: str | None) -> QIcon:
    """App logo with a dot tinted by engine state (tray / window)."""
    logo = logo_pixmap()
    icon = QIcon()
    for size in (16, 24, 32, 48, 64, 128, 256):
        pix = QPixmap(size, size)
        pix.fill(Qt.GlobalColor.transparent)
        p = QPainter(pix)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.setPen(Qt.PenStyle.NoPen)
        if not logo.isNull():
            p.drawPixmap(QRectF(0, 0, size, size), logo, QRectF(logo.rect()))
        else:  # fallback: plain brand tile
            p.setBrush(QColor(PURPLE))
            p.drawRoundedRect(QRectF(0, 0, size, size), size * 0.28, size * 0.28)
        if color:
            p.setBrush(QColor("#15152e"))
            p.drawEllipse(QPointF(size * 0.83, size * 0.83), size * 0.16, size * 0.16)
            p.setBrush(QColor(color))
            p.drawEllipse(QPointF(size * 0.83, size * 0.83), size * 0.115, size * 0.115)
        p.end()
        icon.addPixmap(pix)
    return icon


# ---- background work ----------------------------------------------------------
class _Bridge(QObject):
    done = Signal(object, object)  # (result, error)


_alive: set = set()


def run_async(fn, on_done, *args):
    """Run ``fn(*args)`` on a worker thread; ``on_done(result, error)`` runs
    on the UI thread. ``error`` is an exception or None."""
    bridge = _Bridge()
    _alive.add(bridge)

    def finish(res, err):
        _alive.discard(bridge)
        bridge.deleteLater()
        on_done(res, err)

    bridge.done.connect(finish)

    def work():
        try:
            res, err = fn(*args), None
        except Exception as exc:  # reported to the UI
            logging.getLogger(__name__).exception("Background task failed")
            res, err = None, exc
        bridge.done.emit(res, err)

    threading.Thread(target=work, daemon=True).start()
