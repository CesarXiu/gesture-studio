"""Guided sample capture and the "new gesture" wizard.

Frames come from the running engine (``Engine.last_recognition``), so the
webcam is opened only once; the engine is started automatically if needed."""

from __future__ import annotations

import time

from PySide6.QtCore import QSize, Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QButtonGroup, QComboBox, QDialog, QFileDialog, QFormLayout, QHBoxLayout, QLabel, QLineEdit,
    QProgressBar, QPushButton, QRadioButton, QStackedWidget, QVBoxLayout, QWidget,
)

from ..catalog import NEUTRAL_GESTURE
from ..library import LibraryError, slugify
from ..registration import SampleRecorder
from .common import ACCENT, ERROR_COLOR, MUTED, OK_COLOR, Preview, draw_hands, error_box, media_thumbnail

COUNTDOWN_S = 3.0


class CaptureWidget(QWidget):
    """Live preview + automatic capture. Emits ``finished`` when the target
    is reached or the user saves early."""

    finished = Signal()

    def __init__(self, ctl, parent=None):
        super().__init__(parent)
        self.ctl = ctl
        self.recorder: SampleRecorder | None = None
        self._last_rec = None
        self._start_at = 0.0
        self._paused = False
        self._flash_until = 0.0

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.instructions = QLabel("")
        self.instructions.setWordWrap(True)
        self.instructions.setObjectName("subtitle")
        lay.addWidget(self.instructions)
        self.preview = Preview("Iniciando la cámara…")
        self.preview.setMinimumSize(560, 315)
        lay.addWidget(self.preview, 1)
        self.message = QLabel("")
        self.message.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.message.setStyleSheet("font-size:14pt;font-weight:600;")
        lay.addWidget(self.message)
        self.progress = QProgressBar()
        lay.addWidget(self.progress)
        row = QHBoxLayout()
        self.pause_btn = QPushButton("Pausa")
        self.pause_btn.clicked.connect(self._toggle_pause)
        self.restart_btn = QPushButton("Descartar y repetir")
        self.restart_btn.clicked.connect(self._restart)
        self.save_btn = QPushButton("Terminar ya")
        self.save_btn.clicked.connect(self.finished.emit)
        row.addWidget(self.pause_btn)
        row.addWidget(self.restart_btn)
        row.addStretch(1)
        row.addWidget(self.save_btn)
        lay.addLayout(row)

        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)

    def begin(self, gesture_id: str, hands: int | None, handedness: str, target: int, instructions: str):
        self.recorder = SampleRecorder(gesture_id, hands, target, handedness)
        self._args = (gesture_id, hands, handedness, target)
        self.instructions.setText(instructions)
        self.progress.setRange(0, target)
        self.progress.setValue(0)
        self.progress.setFormat(f"%v / {target} ejemplos")
        self._paused = False
        self.pause_btn.setText("Pausa")
        self._start_at = time.monotonic() + 0.5
        self._waiting_engine = not self.ctl.running
        if self._waiting_engine:
            self.ctl.start(on_started=self._engine_started)
        self._timer.start(33)

    def _engine_started(self, ok: bool):
        self._waiting_engine = False
        self._start_at = time.monotonic()
        if not ok:
            self.message.setText("No se pudo iniciar la cámara")
            self.message.setStyleSheet(f"font-size:13pt;font-weight:600;color:{ERROR_COLOR};")

    def stop(self):
        self._timer.stop()

    @property
    def samples(self):
        return self.recorder.samples if self.recorder else []

    def _restart(self):
        if self.recorder:
            self.begin(*self._args, self.instructions.text())

    def _toggle_pause(self):
        self._paused = not self._paused
        self.pause_btn.setText("Continuar" if self._paused else "Pausa")

    def _set_message(self, text, color="white"):
        self.message.setText(text)
        self.message.setStyleSheet(f"font-size:14pt;font-weight:600;color:{color};")

    def _tick(self):
        eng = self.ctl.engine
        frame = eng.latest_camera_frame()
        rec = eng.last_recognition()
        now = time.monotonic()
        if frame is not None:
            frame = draw_hands(frame, rec.hands if rec else None)
            if now < self._flash_until:
                frame = frame.copy()
                frame[:12, :] = 255
                frame[-12:, :] = 255
                frame[:, :12] = 255
                frame[:, -12:] = 255
        self.preview.show_frame(frame)

        if self._waiting_engine or self.recorder is None:
            if self._waiting_engine:
                self._set_message("Iniciando la cámara…", MUTED)
            return
        remaining = COUNTDOWN_S - (now - self._start_at)
        if remaining > 0:
            self._set_message(f"Prepárate… {remaining:.0f}", ACCENT)
            return
        if self._paused:
            self._set_message("En pausa", MUTED)
            return
        if rec is None or rec is self._last_rec:
            return  # wait for a new detection
        self._last_rec = rec
        st = self.recorder.feed(rec.hands or [], now)
        self.progress.setValue(st.captured)
        if st.just_captured:
            self._flash_until = now + 0.15
        color = OK_COLOR if st.message in ("Capturada", "Listo") else "white"
        self._set_message(st.message, color)
        if st.done:
            self._timer.stop()
            self.finished.emit()


class RecordDialog(QDialog):
    """Record more samples for an existing gesture, or negative samples."""

    def __init__(self, ctl, gesture_id: str, parent=None, target: int = 20):
        super().__init__(parent)
        self.ctl = ctl
        self.gesture_id = gesture_id
        self.setWindowTitle("Grabar ejemplos")
        self.resize(760, 640)
        lay = QVBoxLayout(self)
        self.capture = CaptureWidget(ctl, self)
        lay.addWidget(self.capture, 1)
        row = QHBoxLayout()
        row.addStretch(1)
        cancel = QPushButton("Cancelar")
        cancel.clicked.connect(self.reject)
        row.addWidget(cancel)
        lay.addLayout(row)
        self.capture.finished.connect(self._save)

        if gesture_id == NEUTRAL_GESTURE:
            self.capture.begin(gesture_id, None, "any", target,
                               "Ejemplos NEGATIVOS: pon las manos en posiciones normales (relajadas, apoyadas, "
                               "tocando el teclado o la cara) que NO deben activar ningún gesto. Ayudan a evitar "
                               "activaciones por error.")
        else:
            g = ctl.load_library().gesture(gesture_id)
            hands = "las dos manos" if g.detector.hands == 2 else "una mano"
            self.capture.begin(gesture_id, g.detector.hands, g.detector.handedness, target,
                               f"Haz el gesto «{g.name}» con {hands}. Mantén la pose un momento en cada captura "
                               "y cambia ligeramente la posición, el giro o la distancia entre capturas.")

    def _save(self):
        self.capture.stop()
        samples = self.capture.samples
        if samples:
            try:
                self.ctl.library_service.add_samples(self.gesture_id, samples)
                self.ctl.notify_library_changed()
            except LibraryError as exc:
                error_box(self, "No se pudieron guardar los ejemplos", exc)
                return
        self.accept()

    def reject(self):
        self.capture.stop()
        super().reject()


class ImagePicker(QComboBox):
    """Combo box with image thumbnails; first entry can be 'no image'."""

    def __init__(self, ctl, none_label: str | None = "Imagen neutral del perfil", parent=None,
                 lib=None, selected: str | None = None):
        super().__init__(parent)
        self.ctl = ctl
        self.none_label = none_label
        self.setIconSize(QSize(40, 40))
        self.setMinimumWidth(240)
        self.reload(selected, lib)

    def reload(self, selected: str | None = None, lib=None):
        lib = lib or self.ctl.load_library()
        media = self.ctl.library_service.media_dir
        self.blockSignals(True)
        self.clear()
        if self.none_label is not None:
            self.addItem(self.none_label, None)
        for img in lib.images:
            self.addItem(media_thumbnail(media / img.file, 40), img.name, img.id)
        idx = self.findData(selected) if selected is not None else 0
        self.setCurrentIndex(max(0, idx))
        self.blockSignals(False)


class NewGestureWizard(QDialog):
    """1) name and hands, 2) guided capture, 3) live test and image."""

    def __init__(self, ctl, parent=None):
        super().__init__(parent)
        self.ctl = ctl
        self.gesture_id: str | None = None
        self.setWindowTitle("Nuevo gesto")
        self.resize(780, 680)
        root = QVBoxLayout(self)
        self.step_lbl = QLabel("")
        self.step_lbl.setObjectName("title")
        root.addWidget(self.step_lbl)
        self.stack = QStackedWidget()
        root.addWidget(self.stack, 1)

        # -- step 1
        p1 = QWidget()
        f = QFormLayout(p1)
        f.setVerticalSpacing(14)
        self.name_edit = QLineEdit()
        self.name_edit.setPlaceholderText("Ej.: Victoria, Corazón, Pulgar arriba…")
        self.name_edit.textChanged.connect(self._name_changed)
        f.addRow("Nombre", self.name_edit)
        self.id_edit = QLineEdit()
        self.id_edit.setPlaceholderText("se genera a partir del nombre")
        f.addRow("Identificador", self.id_edit)
        hands_row = QHBoxLayout()
        self.one_hand = QRadioButton("Una mano")
        self.two_hands = QRadioButton("Dos manos")
        self.one_hand.setChecked(True)
        grp = QButtonGroup(self)
        grp.addButton(self.one_hand)
        grp.addButton(self.two_hands)
        hands_row.addWidget(self.one_hand)
        hands_row.addWidget(self.two_hands)
        hands_row.addStretch(1)
        f.addRow("Manos", hands_row)
        self.side_combo = QComboBox()
        self.side_combo.addItem("Cualquiera (izquierda o derecha)", "any")
        self.side_combo.addItem("Solo la izquierda", "left")
        self.side_combo.addItem("Solo la derecha", "right")
        self.two_hands.toggled.connect(lambda on: self.side_combo.setEnabled(not on))
        f.addRow("Mano", self.side_combo)
        hint = QLabel("Solo se guardan medidas de la posición de los dedos, nunca imágenes de la cámara.")
        hint.setObjectName("caption")
        f.addRow(hint)
        self.stack.addWidget(p1)

        # -- step 2
        self.capture = CaptureWidget(ctl)
        self.capture.finished.connect(self._capture_done)
        self.stack.addWidget(self.capture)

        # -- step 3
        p3 = QWidget()
        l3 = QVBoxLayout(p3)
        l3.addWidget(QLabel("Haz el gesto y comprueba que se reconoce. Después elige la imagen que mostrará."))
        self.test_preview = Preview("")
        l3.addWidget(self.test_preview, 1)
        self.test_lbl = QLabel("")
        self.test_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.test_lbl.setStyleSheet("font-size:15pt;font-weight:600;")
        l3.addWidget(self.test_lbl)
        img_row = QHBoxLayout()
        img_row.addWidget(QLabel("Imagen en el perfil activo"))
        self.picker = ImagePicker(ctl, none_label="(sin imagen: muestra la neutral)")
        img_row.addWidget(self.picker, 1)
        add_img = QPushButton("Añadir imagen…")
        add_img.clicked.connect(self._add_image)
        img_row.addWidget(add_img)
        l3.addLayout(img_row)
        self.stack.addWidget(p3)
        self._test_timer = QTimer(self)
        self._test_timer.timeout.connect(self._test_tick)

        nav = QHBoxLayout()
        self.cancel_btn = QPushButton("Cancelar")
        self.cancel_btn.clicked.connect(self.reject)
        self.next_btn = QPushButton("Siguiente")
        self.next_btn.setObjectName("primary")
        self.next_btn.clicked.connect(self._next)
        nav.addWidget(self.cancel_btn)
        nav.addStretch(1)
        nav.addWidget(self.next_btn)
        root.addLayout(nav)
        self._go(0)

    def _name_changed(self, text):
        if not self.id_edit.isModified():
            self.id_edit.setText(slugify(text) if text.strip() else "")

    def _go(self, index):
        self.stack.setCurrentIndex(index)
        self.step_lbl.setText(["1 · Datos del gesto", "2 · Captura de ejemplos", "3 · Prueba e imagen"][index])
        self.next_btn.setText("Guardar" if index == 2 else "Siguiente")
        self.next_btn.setVisible(index != 1)

    def _next(self):
        i = self.stack.currentIndex()
        if i == 0:
            name = self.name_edit.text().strip()
            gid = self.id_edit.text().strip() or slugify(name)
            if not name:
                error_box(self, "Falta el nombre", "Escribe un nombre para el gesto.")
                return
            lib = self.ctl.load_library()
            if any(g.id == gid for g in lib.gestures):
                error_box(self, "Identificador en uso", f"Ya existe un gesto con el identificador «{gid}».")
                return
            self._pending = (gid, name, 2 if self.two_hands.isChecked() else 1,
                             "any" if self.two_hands.isChecked() else self.side_combo.currentData())
            hands_txt = "las dos manos" if self._pending[2] == 2 else "una mano"
            self.capture.begin(gid, self._pending[2], self._pending[3], 20,
                               f"Haz el gesto «{name}» con {hands_txt}. Se captura solo cuando mantienes la pose; "
                               "entre capturas cambia un poco la posición, el giro o la distancia.")
            self._go(1)
        elif i == 2:
            self._finish()

    def _capture_done(self):
        self.capture.stop()
        samples = self.capture.samples
        if len(samples) < 5:
            error_box(self, "Pocos ejemplos", "Captura al menos 5 ejemplos para crear el gesto.")
            self.capture._restart()
            return
        gid, name, hands, side = self._pending
        svc = self.ctl.library_service
        try:
            svc.create_gesture(gid, name, hands=hands, handedness=side)
            svc.add_samples(gid, samples)
        except LibraryError as exc:
            error_box(self, "No se pudo crear el gesto", exc)
            return
        self.gesture_id = gid
        self.ctl.notify_library_changed()
        self.cancel_btn.setText("Cerrar sin imagen")
        self.picker.reload()
        self._go(2)
        self._test_timer.start(66)

    def _test_tick(self):
        eng = self.ctl.engine
        frame = eng.latest_camera_frame()
        rec = eng.last_recognition()
        if frame is not None:
            frame = draw_hands(frame, rec.hands if rec else None)
        self.test_preview.show_frame(frame)
        m = rec.match if rec else None
        st = self.ctl.status
        if st.example_gestures == 0 or m is None:
            self.test_lbl.setText("Cargando el gesto…")
            self.test_lbl.setStyleSheet(f"font-size:15pt;font-weight:600;color:{MUTED};")
            return
        sim = m.scores.get(self.gesture_id, 0.0)
        if m.gesture == self.gesture_id:
            self.test_lbl.setText(f"✔ Reconocido ({sim:.0%})")
            color = OK_COLOR
        else:
            other = f" — se parece más a «{m.best}»" if m.best and m.best != self.gesture_id else ""
            self.test_lbl.setText(f"No reconocido ({sim:.0%}){other}")
            color = MUTED
        self.test_lbl.setStyleSheet(f"font-size:15pt;font-weight:600;color:{color};")

    def _add_image(self):
        files, _ = QFileDialog.getOpenFileNames(
            self, "Añadir imagen", "", "Imágenes y vídeos (*.png *.jpg *.jpeg *.webp *.bmp *.mp4 *.mov *.webm)")
        last = None
        for f in files:
            try:
                last = self.ctl.library_service.add_image(f).id
            except LibraryError as exc:
                error_box(self, "No se pudo añadir", exc)
        if last:
            self.ctl.notify_library_changed()
            self.picker.reload(selected=last)

    def _finish(self):
        image = self.picker.currentData()
        if image and self.gesture_id:
            lib = self.ctl.load_library()
            try:
                self.ctl.library_service.bind(lib.activeProfileId, self.gesture_id, image)
                self.ctl.notify_library_changed()
            except LibraryError as exc:
                error_box(self, "No se pudo asignar la imagen", exc)
                return
        self._test_timer.stop()
        self.accept()

    def reject(self):
        self.capture.stop()
        self._test_timer.stop()
        super().reject()
