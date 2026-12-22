"""Shared UI helpers: theme, frame/thumbnail conversion, background tasks."""

from __future__ import annotations

import logging
import threading
from pathlib import Path

import cv2
import numpy as np
from PySide6.QtCore import QObject, QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QIcon, QImage, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QLabel, QMessageBox, QSizePolicy, QWidget

from ..library import VIDEO_EXTENSIONS
from ..rules import HAND_CONNECTIONS

ACCENT = "#7c5cff"
OK_COLOR = "#2ecc71"
WARN_COLOR = "#f5a623"
ERROR_COLOR = "#ff5c5c"
MUTED = "#8b8fa3"

STYLE = f"""
* {{ font-family: "Segoe UI"; font-size: 10pt; color: #e6e7ee; }}
QMainWindow, QDialog, QWidget#page {{ background: #15161c; }}
QWidget#sidebar {{ background: #101116; }}
QListWidget#nav {{ background: transparent; border: none; outline: none; }}
QListWidget#nav::item {{ padding: 11px 16px; margin: 2px 8px; border-radius: 8px; color: #b9bccb; }}
QListWidget#nav::item:selected {{ background: #262838; color: white; }}
QListWidget#nav::item:hover:!selected {{ background: #1c1d26; }}
QLabel#title {{ font-size: 17pt; font-weight: 600; }}
QLabel#subtitle {{ color: {MUTED}; }}
QLabel#brand {{ font-size: 13pt; font-weight: 700; padding: 18px 18px 10px 18px; }}
QLabel#bigvalue {{ font-size: 15pt; font-weight: 600; }}
QLabel#caption {{ color: {MUTED}; font-size: 9pt; }}
QFrame#card {{ background: #1d1e27; border: 1px solid #272938; border-radius: 12px; }}
QLabel#preview {{ background: #0c0d11; border-radius: 10px; color: {MUTED}; }}
QPushButton {{ background: #262838; border: 1px solid #33364a; border-radius: 8px; padding: 7px 14px; }}
QPushButton:hover {{ background: #2e3144; }}
QPushButton:pressed {{ background: #22243a; }}
QPushButton:disabled {{ color: #5d6072; background: #1c1d26; }}
QPushButton#primary {{ background: {ACCENT}; border: none; color: white; font-weight: 600; }}
QPushButton#primary:hover {{ background: #8d70ff; }}
QPushButton#danger {{ background: #3a2026; border: 1px solid #5a2a33; color: #ffb3b3; }}
QPushButton#danger:hover {{ background: #4a2530; }}
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox {{
    background: #101116; border: 1px solid #2c2f40; border-radius: 7px; padding: 5px 8px; }}
QComboBox QAbstractItemView {{ background: #1d1e27; selection-background-color: #34375a; }}
QTableWidget, QListWidget {{ background: #181920; border: 1px solid #272938; border-radius: 10px;
    gridline-color: #24263a; selection-background-color: #34375a; }}
QHeaderView::section {{ background: #1d1e27; border: none; padding: 6px; color: {MUTED}; }}
QProgressBar {{ background: #101116; border: 1px solid #2c2f40; border-radius: 7px; text-align: center; height: 18px; }}
QProgressBar::chunk {{ background: {ACCENT}; border-radius: 6px; }}
QSlider::groove:horizontal {{ height: 6px; background: #2c2f40; border-radius: 3px; }}
QSlider::handle:horizontal {{ background: {ACCENT}; width: 16px; margin: -6px 0; border-radius: 8px; }}
QCheckBox::indicator, QRadioButton::indicator {{ width: 16px; height: 16px; }}
QGroupBox {{ border: 1px solid #272938; border-radius: 10px; margin-top: 14px; padding-top: 10px; }}
QGroupBox::title {{ subcontrol-origin: margin; left: 12px; padding: 0 4px; color: {MUTED}; }}
QToolTip {{ background: #262838; border: 1px solid #33364a; color: white; }}
QScrollArea {{ border: none; background: transparent; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px; }}
QScrollBar::handle {{ background: #33364a; border-radius: 4px; min-height: 30px; min-width: 30px; }}
QScrollBar::handle:hover {{ background: #45496a; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
"""


# ---- frames and images --------------------------------------------------------
def bgr_to_qimage(frame: np.ndarray) -> QImage:
    h, w = frame.shape[:2]
    frame = np.ascontiguousarray(frame)
    return QImage(frame.data, w, h, frame.strides[0], QImage.Format.Format_BGR888).copy()


def draw_hands(frame: np.ndarray, hands) -> np.ndarray:
    """Draw hand observations (aspect-corrected coords) onto a copy."""
    out = frame.copy()
    if not hands:
        return out
    h, w = out.shape[:2]
    aspect = w / h
    for hand in hands:
        pts = [(int(p[0] / aspect * w), int(p[1] * h)) for p in hand.points]
        for a, b in HAND_CONNECTIONS:
            cv2.line(out, pts[a], pts[b], (120, 230, 140), 2, cv2.LINE_AA)
        for x, y in pts:
            cv2.circle(out, (x, y), 4, (255, 140, 90), -1, cv2.LINE_AA)
    return out


_thumb_cache: dict[tuple[str, float, int], QPixmap] = {}


def media_thumbnail(path: Path, size: int = 120) -> QPixmap:
    """Thumbnail for an image or the first frame of a video (cached)."""
    try:
        key = (str(path), path.stat().st_mtime, size)
    except OSError:
        return placeholder_pixmap(size, "?")
    if key in _thumb_cache:
        return _thumb_cache[key]
    pix = QPixmap()
    if path.suffix.lower() in VIDEO_EXTENSIONS:
        cap = cv2.VideoCapture(str(path))
        ok, frame = cap.read()
        cap.release()
        if ok:
            pix = QPixmap.fromImage(bgr_to_qimage(frame))
    else:
        pix = QPixmap(str(path))
    if pix.isNull():
        pix = placeholder_pixmap(size, "?")
    else:
        pix = pix.scaled(size, size, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
    if path.suffix.lower() in VIDEO_EXTENSIONS:
        painter = QPainter(pix)
        painter.setPen(QColor("white"))
        painter.setFont(QFont("Segoe UI", 9, QFont.Weight.Bold))
        painter.drawText(pix.rect().adjusted(4, 2, -4, -2), Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft, "▶ vídeo")
        painter.end()
    _thumb_cache[key] = pix
    return pix


def placeholder_pixmap(size: int, text: str = "") -> QPixmap:
    pix = QPixmap(size, size)
    pix.fill(QColor("#101116"))
    if text:
        painter = QPainter(pix)
        painter.setPen(QColor(MUTED))
        painter.drawText(pix.rect(), Qt.AlignmentFlag.AlignCenter, text)
        painter.end()
    return pix


MANE_DARK = ACCENT
MANE_LIGHT = "#a993ff"
FACE = "#ffc845"
MUZZLE = "#ffe29a"
FEATURES = "#1f2340"


def draw_lion(p: QPainter, size: float, status: str | None = None) -> None:
    """Flat lion face: purple mane, yellow face; optional status dot."""
    import math

    def circle(cx, cy, r, color):
        p.setBrush(QColor(color))
        p.drawEllipse(QPointF(cx * size, cy * size), r * size, r * size)

    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(Qt.PenStyle.NoPen)
    # Mane: ring of petals alternating dark/light purple.
    circle(0.5, 0.5, 0.36, MANE_DARK)
    for i in range(10):
        a = math.radians(i * 36 - 90)
        circle(0.5 + 0.30 * math.cos(a), 0.5 + 0.30 * math.sin(a), 0.17,
               MANE_DARK if i % 2 == 0 else MANE_LIGHT)
    # Ears and face.
    for ex in (0.33, 0.67):
        circle(ex, 0.33, 0.075, FACE)
        if size >= 32:
            circle(ex, 0.33, 0.035, MANE_LIGHT)
    circle(0.5, 0.53, 0.27, FACE)
    p.setBrush(QColor(MUZZLE))
    p.drawEllipse(QRectF(0.36 * size, 0.56 * size, 0.28 * size, 0.20 * size))
    # Eyes and nose.
    eye = max(0.045, 1.0 / size)
    circle(0.40, 0.47, eye, FEATURES)
    circle(0.60, 0.47, eye, FEATURES)
    nose = QPainterPath()
    nose.moveTo(0.44 * size, 0.575 * size)
    nose.lineTo(0.56 * size, 0.575 * size)
    nose.lineTo(0.50 * size, 0.645 * size)
    nose.closeSubpath()
    p.setBrush(QColor(FEATURES))
    p.drawPath(nose)
    if size >= 32:  # smile only where it is legible
        pen = QPen(QColor(FEATURES), max(1.0, size * 0.025))
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawArc(QRectF(0.40 * size, 0.60 * size, 0.10 * size, 0.08 * size), 180 * 16, 180 * 16)
        p.drawArc(QRectF(0.50 * size, 0.60 * size, 0.10 * size, 0.08 * size), 180 * 16, 180 * 16)
        p.setPen(Qt.PenStyle.NoPen)
    if status:
        circle(0.83, 0.83, 0.16, "#15161c")
        circle(0.83, 0.83, 0.115, status)


def status_icon(color: str | None) -> QIcon:
    """Lion app icon with a dot tinted by engine state (tray / window)."""
    icon = QIcon()
    for size in (16, 24, 32, 48, 64, 128, 256):
        pix = QPixmap(size, size)
        pix.fill(Qt.GlobalColor.transparent)
        p = QPainter(pix)
        draw_lion(p, size, color)
        p.end()
        icon.addPixmap(pix)
    return icon


class Preview(QLabel):
    """Label that shows a frame scaled to fit, keeping the aspect ratio."""

    def __init__(self, placeholder: str = "", parent: QWidget | None = None):
        super().__init__(placeholder, parent)
        self.setObjectName("preview")
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setMinimumSize(QSize(320, 180))
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self._placeholder = placeholder

    def show_frame(self, frame: np.ndarray | None):
        if frame is None:
            self.setPixmap(QPixmap())
            self.setText(self._placeholder)
            return
        h, w = frame.shape[:2]
        tw, th = self.width(), self.height()
        scale = min(tw / w, th / h)
        if 0 < scale < 1:
            frame = cv2.resize(frame, (max(1, int(w * scale)), max(1, int(h * scale))), interpolation=cv2.INTER_AREA)
        self.setPixmap(QPixmap.fromImage(bgr_to_qimage(frame)))


# ---- background work ----------------------------------------------------------
class _Bridge(QObject):
    done = Signal(object, object)  # (result, error)


def run_async(fn, on_done, *args):
    """Run ``fn(*args)`` on a worker thread; ``on_done(result, error)`` runs
    on the UI thread. ``error`` is an exception or None."""
    bridge = _Bridge()
    bridge.done.connect(lambda res, err: (on_done(res, err), bridge.deleteLater()))
    _alive.add(bridge)

    def work():
        try:
            res, err = fn(*args), None
        except Exception as exc:  # reported to the UI
            logging.getLogger(__name__).exception("Background task failed")
            res, err = None, exc
        bridge.done.emit(res, err)
        _alive.discard(bridge)

    threading.Thread(target=work, daemon=True).start()


_alive: set = set()


def error_box(parent, title: str, exc_or_text) -> None:
    QMessageBox.warning(parent, title, str(exc_or_text))


def confirm(parent, title: str, text: str) -> bool:
    return QMessageBox.question(parent, title, text) == QMessageBox.StandardButton.Yes
