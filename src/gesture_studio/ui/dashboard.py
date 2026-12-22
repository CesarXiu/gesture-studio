"""Main panel: previews, start/stop, active profile and live status."""

from __future__ import annotations

import time

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QComboBox, QFrame, QGridLayout, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget,
)

from ..catalog import NEUTRAL_GESTURE
from ..engine import ERROR, RECONNECTING, RUNNING, STARTING, STOPPED, STOPPING
from .common import ERROR_COLOR, MUTED, OK_COLOR, WARN_COLOR, Preview, draw_hands, error_box

STATE_TEXT = {
    STOPPED: ("Detenido", MUTED),
    STARTING: ("Iniciando…", WARN_COLOR),
    RUNNING: ("Activo", OK_COLOR),
    RECONNECTING: ("Reconectando webcam…", WARN_COLOR),
    STOPPING: ("Deteniendo…", WARN_COLOR),
    ERROR: ("Error", ERROR_COLOR),
}


def card(title: str | None = None) -> tuple[QFrame, QVBoxLayout]:
    frame = QFrame()
    frame.setObjectName("card")
    lay = QVBoxLayout(frame)
    lay.setContentsMargins(16, 14, 16, 14)
    lay.setSpacing(8)
    if title:
        t = QLabel(title)
        t.setObjectName("caption")
        lay.addWidget(t)
    return frame, lay


class DashboardPage(QWidget):
    PREVIEW_MS = 66  # ~15 fps; previews never slow down detection or output

    def __init__(self, ctl):
        super().__init__()
        self.ctl = ctl
        self.setObjectName("page")
        self._names: dict[str, str] = {}

        root = QVBoxLayout(self)
        root.setContentsMargins(28, 24, 28, 24)
        root.setSpacing(16)

        head = QHBoxLayout()
        titles = QVBoxLayout()
        title = QLabel("Panel")
        title.setObjectName("title")
        self.subtitle = QLabel("")
        self.subtitle.setObjectName("subtitle")
        titles.addWidget(title)
        titles.addWidget(self.subtitle)
        head.addLayout(titles, 1)
        head.addWidget(QLabel("Perfil"))
        self.profile_combo = QComboBox()
        self.profile_combo.setMinimumWidth(200)
        self.profile_combo.activated.connect(self._profile_chosen)
        head.addWidget(self.profile_combo)
        self.start_btn = QPushButton("Iniciar")
        self.start_btn.setObjectName("primary")
        self.start_btn.setMinimumWidth(130)
        self.start_btn.clicked.connect(self._toggle)
        head.addWidget(self.start_btn)
        root.addLayout(head)

        self.banner = QLabel("")
        self.banner.setWordWrap(True)
        self.banner.setStyleSheet(
            f"background:#3a2026;border:1px solid #5a2a33;border-radius:8px;padding:10px;color:#ffd0d0;")
        self.banner.hide()
        root.addWidget(self.banner)

        previews = QHBoxLayout()
        cam_card, cam_lay = card("Webcam (solo en este equipo)")
        self.cam_preview = Preview("La vista previa aparece al iniciar")
        cam_lay.addWidget(self.cam_preview)
        out_card, out_lay = card("Salida hacia OBS")
        self.out_preview = Preview("Sin salida")
        out_lay.addWidget(self.out_preview)
        previews.addWidget(cam_card, 1)
        previews.addWidget(out_card, 1)
        root.addLayout(previews, 1)

        stats_card, stats_lay = card()
        grid = QGridLayout()
        grid.setHorizontalSpacing(28)
        stats_lay.addLayout(grid)
        self.state_lbl = self._stat(grid, 0, "Estado")
        self.gesture_lbl = self._stat(grid, 1, "Gesto")
        self.match_lbl = self._stat(grid, 2, "Gesto propio más cercano")
        self.output_lbl = self._stat(grid, 3, "Cámara virtual")
        self.fps_lbl = QLabel("")
        self.fps_lbl.setObjectName("caption")
        stats_lay.addWidget(self.fps_lbl)
        root.addWidget(stats_card)

        self._dark_since = None
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._refresh_previews)

        ctl.status_changed.connect(self._on_status)
        ctl.busy_changed.connect(lambda _b: self._on_status(ctl.status))
        ctl.library_changed.connect(self.reload_library)
        self.reload_library()
        self._on_status(ctl.status)

    def _stat(self, grid, col, caption):
        cap = QLabel(caption)
        cap.setObjectName("caption")
        val = QLabel("—")
        val.setObjectName("bigvalue")
        val.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        grid.addWidget(cap, 0, col)
        grid.addWidget(val, 1, col)
        return val

    # ---- visibility: previews only run while the page is shown -----------------------
    def showEvent(self, e):
        self._timer.start(self.PREVIEW_MS)
        super().showEvent(e)

    def hideEvent(self, e):
        self._timer.stop()
        super().hideEvent(e)

    def _refresh_previews(self):
        if not self.window().isVisible() or self.window().isMinimized():
            return
        eng = self.ctl.engine
        frame = eng.latest_camera_frame()
        self._track_dark(frame)
        if frame is not None:
            rec = eng.last_recognition()
            frame = draw_hands(frame, rec.hands if rec else None)
        self.cam_preview.show_frame(frame)
        self.out_preview.show_frame(eng.latest_output_frame())

    def _track_dark(self, frame):
        """Remember since when the webcam has delivered only black frames."""
        if frame is None or not self.ctl.running:
            self._dark_since = None
            return
        if float(frame[::16, ::16].max()) < 12:
            if self._dark_since is None:
                self._dark_since = time.monotonic()
        else:
            self._dark_since = None

    # ---- library / profile ----------------------------------------------------------------
    def reload_library(self):
        try:
            lib = self.ctl.load_library()
        except Exception as exc:
            self._show_banner(f"La biblioteca no es válida: {exc}")
            return
        self._names = {g.id: g.name for g in lib.gestures}
        self.profile_combo.blockSignals(True)
        self.profile_combo.clear()
        for p in lib.profiles:
            self.profile_combo.addItem(p.name, p.id)
            if p.id == lib.activeProfileId:
                self.profile_combo.setCurrentIndex(self.profile_combo.count() - 1)
        self.profile_combo.blockSignals(False)

    def _profile_chosen(self, index):
        pid = self.profile_combo.itemData(index)
        try:
            self.ctl.switch_profile(pid)
        except Exception as exc:
            error_box(self, "No se pudo activar el perfil", exc)
            self.reload_library()

    # ---- engine ----------------------------------------------------------------------------
    def _toggle(self):
        if self.ctl.running:
            self.ctl.stop()
        else:
            self.ctl.start()

    def _show_banner(self, text):
        self.banner.setText(text)
        self.banner.setVisible(bool(text))

    def _on_status(self, st):
        text, color = STATE_TEXT.get(st.state, (st.state, MUTED))
        if self.ctl.busy and st.state == STOPPED:
            text, color = "Iniciando…", WARN_COLOR
        self.state_lbl.setText(text)
        self.state_lbl.setStyleSheet(f"color:{color};")
        running = st.state in (RUNNING, RECONNECTING, STARTING)
        self.start_btn.setText("Detener" if running else "Iniciar")
        self.start_btn.setObjectName("danger" if running else "primary")
        self.start_btn.style().unpolish(self.start_btn)
        self.start_btn.style().polish(self.start_btn)
        self.start_btn.setEnabled(not self.ctl.busy)

        if st.gesture == NEUTRAL_GESTURE or not running:
            self.gesture_lbl.setText("Ninguno" if running else "—")
        else:
            self.gesture_lbl.setText(self._names.get(st.gesture, st.gesture))
        if running and st.example_gestures and st.match_gesture:
            name = self._names.get(st.match_gesture, st.match_gesture)
            self.match_lbl.setText(f"{name} · {st.match_similarity:.0%}")
            self.match_lbl.setToolTip(st.match_reason or "")
        else:
            self.match_lbl.setText("—" if not st.example_gestures else "Sin manos")
        self.output_lbl.setText(st.output_device or "—" if running else "—")

        if running:
            self.subtitle.setText(
                f"Webcam {st.camera_index} · {st.camera_size[0]}×{st.camera_size[1]}  ·  "
                f"modo {'solo contenido' if st.output_mode == 'content_only' else 'webcam + contenido'}"
                if st.camera_size else "")
            self.fps_lbl.setText(
                f"Captura {st.capture_fps:.0f} fps · Detección {st.detection_fps:.0f} fps · "
                f"Salida {st.output_fps:.0f} fps")
        else:
            self.subtitle.setText("El motor está detenido. OBS no recibe imagen.")
            self.fps_lbl.setText("")

        problems = []
        if st.state == ERROR and st.error:
            problems.append(st.error)
        if st.camera_error:
            problems.append(st.camera_error)
        if st.library_error:
            problems.append(st.library_error)
        dark = getattr(self, "_dark_since", None)
        if running and dark is not None and time.monotonic() - dark > 2:
            problems.append(
                f"La webcam {st.camera_index} solo envía imagen negra. Puede ser una cámara "
                "virtual (por ejemplo OBS Virtual Camera), estar tapada o en uso por otra "
                "aplicación. Ve a Ajustes → «Buscar cámaras» y elige otra.")
        self._show_banner("\n".join(problems))
