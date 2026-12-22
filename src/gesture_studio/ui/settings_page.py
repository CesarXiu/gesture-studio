"""Settings: webcam, output, detection and application behaviour.

All values go through ``AppSettings`` validation (same rules as the
console). Camera/output changes apply when the session restarts."""

from __future__ import annotations

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QColor, QIcon, QPixmap
from PySide6.QtWidgets import (
    QCheckBox, QColorDialog, QComboBox, QFormLayout, QGridLayout, QGroupBox, QHBoxLayout, QLabel, QPushButton,
    QScrollArea, QSpinBox, QVBoxLayout, QWidget,
)

from ..capture import probe_devices
from ..settings import AppSettings, SettingsError
from . import autostart
from .common import bgr_to_qimage, confirm, error_box, run_async

RESOLUTIONS = [(640, 480), (1280, 720), (1920, 1080)]
MODES = [("content_only", "Solo contenido (recomendado: tu cámara no sale del equipo)"),
         ("webcam_overlay", "Webcam + contenido (como el prototipo original)")]
BACKENDS = [("obs", "OBS Virtual Camera"), ("unitycapture", "Unity Capture")]


class SettingsPage(QWidget):
    def __init__(self, ctl):
        super().__init__()
        self.ctl = ctl
        self.setObjectName("page")
        self._color = "#000000"

        outer = QVBoxLayout(self)
        outer.setContentsMargins(28, 24, 28, 24)
        head = QHBoxLayout()
        col = QVBoxLayout()
        t = QLabel("Ajustes")
        t.setObjectName("title")
        self.subtitle = QLabel("Los cambios de cámara y salida se aplican al reiniciar el motor.")
        self.subtitle.setObjectName("subtitle")
        col.addWidget(t)
        col.addWidget(self.subtitle)
        head.addLayout(col, 1)
        revert = QPushButton("Descartar cambios")
        revert.clicked.connect(self.load)
        save = QPushButton("Guardar")
        save.setObjectName("primary")
        save.clicked.connect(self.save)
        head.addWidget(revert)
        head.addWidget(save)
        outer.addLayout(head)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        inner = QWidget()
        inner.setObjectName("page")
        lay = QVBoxLayout(inner)
        lay.setSpacing(14)
        scroll.setWidget(inner)
        outer.addWidget(scroll, 1)

        # -- webcam
        cam = QGroupBox("Webcam")
        cl = QVBoxLayout(cam)
        row = QHBoxLayout()
        self.camera = QComboBox()
        self.camera.setIconSize(QSize(96, 54))
        self.camera.setMinimumWidth(360)
        row.addWidget(QLabel("Cámara"))
        row.addWidget(self.camera, 1)
        self.scan_btn = QPushButton("Buscar cámaras")
        self.scan_btn.clicked.connect(self._scan)
        row.addWidget(self.scan_btn)
        cl.addLayout(row)
        self.scan_info = QLabel("Pulsa «Buscar cámaras» para ver una imagen de cada una (el motor debe estar detenido).")
        self.scan_info.setObjectName("caption")
        self.scan_info.setWordWrap(True)
        cl.addWidget(self.scan_info)
        f = QFormLayout()
        self.in_res = QComboBox()
        for w, h in RESOLUTIONS:
            self.in_res.addItem(f"{w} × {h}", (w, h))
        self.in_fps = QSpinBox()
        self.in_fps.setRange(5, 60)
        self.mirror = QCheckBox("Imagen en espejo (como un selfie)")
        self.backend = QComboBox()
        self.backend.addItem("DirectShow (recomendado)", "dshow")
        self.backend.addItem("Media Foundation", "msmf")
        self.backend.addItem("Automático", "any")
        f.addRow("Resolución", self.in_res)
        f.addRow("FPS", self.in_fps)
        f.addRow("", self.mirror)
        f.addRow("Controlador", self.backend)
        cl.addLayout(f)
        lay.addWidget(cam)

        # -- output
        out = QGroupBox("Salida hacia OBS")
        of = QFormLayout(out)
        self.out_backend = QComboBox()
        for v, label in BACKENDS:
            self.out_backend.addItem(label, v)
        self.mode = QComboBox()
        for v, label in MODES:
            self.mode.addItem(label, v)
        self.out_res = QComboBox()
        for w, h in RESOLUTIONS:
            self.out_res.addItem(f"{w} × {h}", (w, h))
        self.out_fps = QSpinBox()
        self.out_fps.setRange(10, 60)
        color_row = QHBoxLayout()
        self.color_btn = QPushButton("")
        self.color_btn.setFixedWidth(120)
        self.color_btn.clicked.connect(self._pick_color)
        color_row.addWidget(self.color_btn)
        color_row.addStretch(1)
        self.neutral = QComboBox()
        self.neutral.addItem("Mostrar la imagen neutral del perfil", "asset")
        self.neutral.addItem("Mostrar solo el color de fondo", "background")
        hint = QLabel("En OBS añade un «Dispositivo de captura de vídeo» y elige OBS Virtual Camera. No uses a la vez "
                      "el botón «Iniciar cámara virtual» de OBS.")
        hint.setObjectName("caption")
        hint.setWordWrap(True)
        of.addRow("Dispositivo", self.out_backend)
        of.addRow("Modo", self.mode)
        of.addRow("Resolución", self.out_res)
        of.addRow("FPS", self.out_fps)
        of.addRow("Color de fondo", color_row)
        of.addRow("Sin gesto", self.neutral)
        of.addRow(hint)
        lay.addWidget(out)

        # -- detection
        det = QGroupBox("Detección")
        df = QFormLayout(det)
        self.det_fps = QSpinBox()
        self.det_fps.setRange(5, 60)
        self.det_fps.setToolTip("Menos detecciones por segundo = menos CPU (útil mientras juegas).")
        self.stable = QSpinBox()
        self.stable.setRange(1, 30)
        self.stable.setToolTip("Detecciones seguidas necesarias para activar un gesto (evita parpadeos).")
        self.fallback = QSpinBox()
        self.fallback.setRange(0, 5000)
        self.fallback.setSingleStep(100)
        self.fallback.setSuffix(" ms")
        df.addRow("Detecciones por segundo", self.det_fps)
        df.addRow("Estabilidad (detecciones)", self.stable)
        df.addRow("Volver a neutral tras", self.fallback)
        lay.addWidget(det)

        # -- app
        app = QGroupBox("Aplicación")
        al = QVBoxLayout(app)
        self.close_to_tray = QCheckBox("Al cerrar la ventana, seguir funcionando en la bandeja del sistema")
        self.start_min = QCheckBox("Abrir minimizado en la bandeja")
        self.start_engine = QCheckBox("Iniciar el motor al abrir la aplicación")
        self.login = QCheckBox("Iniciar con Windows")
        for w in (self.close_to_tray, self.start_min, self.start_engine, self.login):
            al.addWidget(w)
        lay.addWidget(app)
        lay.addStretch(1)

        ctl.status_changed.connect(lambda st: self.scan_btn.setEnabled(not ctl.running and not ctl.busy))
        self.load()

    # ---- load / save ---------------------------------------------------------------
    def load(self):
        try:
            s = self.ctl.load_settings()
        except SettingsError as exc:
            error_box(self, "Ajustes no válidos", f"{exc}\n\nSe muestran los valores por defecto.")
            s = AppSettings()
        self._loaded = s
        self._set_camera_items([(s.input.deviceIndex, None, "")], s.input.deviceIndex)
        self._select(self.in_res, (s.input.width, s.input.height), f"{s.input.width} × {s.input.height}")
        self.in_fps.setValue(s.input.fps)
        self.mirror.setChecked(s.input.mirror)
        self._select(self.backend, s.input.backend)
        self._select(self.out_backend, s.output.backend, s.output.backend)
        self._select(self.mode, s.output.mode)
        self._select(self.out_res, (s.output.width, s.output.height), f"{s.output.width} × {s.output.height}")
        self.out_fps.setValue(s.output.fps)
        self._set_color(s.output.backgroundColor)
        self._select(self.neutral, s.output.neutral)
        self.det_fps.setValue(s.detection.fps)
        self.stable.setValue(s.detection.stableFrames)
        self.fallback.setValue(s.detection.neutralFallbackMs)
        self.close_to_tray.setChecked(s.app.closeToTray)
        self.start_min.setChecked(s.app.startMinimized)
        self.start_engine.setChecked(s.app.startEngineOnLaunch)
        self.login.setChecked(autostart.is_enabled())  # the registry is the source of truth

    @staticmethod
    def _select(combo: QComboBox, value, label: str | None = None):
        idx = combo.findData(value)
        if idx < 0 and label is not None:
            combo.addItem(label, value)
            idx = combo.count() - 1
        combo.setCurrentIndex(max(0, idx))

    def collect(self) -> AppSettings:
        s = self._loaded
        data = s.to_dict()
        w, h = self.in_res.currentData()
        data["input"].update(deviceIndex=self.camera.currentData(), width=w, height=h, fps=self.in_fps.value(),
                             mirror=self.mirror.isChecked(), backend=self.backend.currentData())
        ow, oh = self.out_res.currentData()
        data["output"].update(backend=self.out_backend.currentData(), mode=self.mode.currentData(), width=ow,
                              height=oh, fps=self.out_fps.value(), backgroundColor=self._color,
                              neutral=self.neutral.currentData())
        data["detection"].update(fps=self.det_fps.value(), stableFrames=self.stable.value(),
                                 neutralFallbackMs=self.fallback.value())
        data["app"].update(closeToTray=self.close_to_tray.isChecked(), startMinimized=self.start_min.isChecked(),
                           startEngineOnLaunch=self.start_engine.isChecked(), launchAtLogin=self.login.isChecked())
        return AppSettings.from_dict(data)

    def save(self):
        try:
            new = self.collect()
            self.ctl.settings_service.save(new)
        except SettingsError as exc:
            error_box(self, "Ajustes no válidos", exc)
            return
        try:
            autostart.set_enabled(new.app.launchAtLogin)
        except OSError as exc:
            error_box(self, "Inicio con Windows", f"No se pudo cambiar el inicio automático: {exc}")
        engine_changed = (new.input, new.output, new.detection) != (
            self._loaded.input, self._loaded.output, self._loaded.detection)
        self._loaded = new
        self.ctl.settings_changed.emit()
        if engine_changed and self.ctl.running and confirm(
                self, "Reiniciar el motor", "Ajustes guardados. ¿Reiniciar el motor ahora para aplicarlos?\n"
                "OBS dejará de recibir imagen un par de segundos."):
            self.ctl.restart()
        else:
            self.subtitle.setText("Ajustes guardados.")

    # ---- camera scan -------------------------------------------------------------------
    def _set_camera_items(self, devices, selected):
        self.camera.clear()
        for index, preview, desc in devices:
            label = f"Cámara {index}" + (f"  ·  {desc}" if desc else "")
            if preview is not None:
                self.camera.addItem(QIcon(QPixmap.fromImage(bgr_to_qimage(preview)).scaled(
                    96, 54, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)),
                    label, index)
            else:
                self.camera.addItem(label, index)
        idx = self.camera.findData(selected)
        if idx < 0:
            self.camera.addItem(f"Cámara {selected}", selected)
            idx = self.camera.count() - 1
        self.camera.setCurrentIndex(idx)

    def _scan(self):
        if self.ctl.running or self.ctl.busy:
            error_box(self, "Motor en marcha", "Detén el motor para buscar cámaras (la webcam solo puede usarla "
                                               "un programa a la vez).")
            return
        self.scan_btn.setEnabled(False)
        self.scan_info.setText("Buscando cámaras… (cierra otros programas que usen la webcam)")
        cfg = self.collect().input

        def done(devices, err):
            self.scan_btn.setEnabled(True)
            if err:
                self.scan_info.setText(f"Error al buscar: {err}")
                return
            usable = []
            for d in devices:
                if not d.opened:
                    continue
                if not d.frame_ok:
                    desc = "no entrega imagen"
                elif d.black:
                    desc = f"{d.width}×{d.height} · imagen negra"
                else:
                    desc = f"{d.width}×{d.height}"
                usable.append((d.index, d.preview, desc))
            current = self.camera.currentData()
            self._set_camera_items(usable or [(current, None, "")], current)
            self.scan_info.setText(f"{len(usable)} cámara(s) encontradas. Elige la que muestra tu imagen y pulsa "
                                   "Guardar." if usable else "No se encontró ninguna cámara.")

        run_async(probe_devices, done, cfg, 6)

    # ---- color ---------------------------------------------------------------------------
    def _set_color(self, color):
        self._color = color
        self.color_btn.setText(color)
        text = "black" if QColor(color).lightness() > 128 else "white"
        self.color_btn.setStyleSheet(f"background:{color};color:{text};")

    def _pick_color(self):
        c = QColorDialog.getColor(QColor(self._color), self, "Color de fondo")
        if c.isValid():
            self._set_color(c.name())
