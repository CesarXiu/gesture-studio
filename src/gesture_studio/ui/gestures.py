"""Gesture catalog: built-in rule gestures and gestures recorded by example."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView, QCheckBox, QFrame, QHBoxLayout, QHeaderView, QInputDialog, QLabel, QPushButton,
    QSlider, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from ..catalog import NEUTRAL_GESTURE
from ..examples import MIN_SAMPLES, ExampleClassifier
from ..library import LibraryError
from .common import MUTED, OK_COLOR, WARN_COLOR, confirm, error_box
from .recording import NewGestureWizard, RecordDialog

RULE_HINT = "Gesto incluido: se detecta con reglas fijas. Puedes cambiar su nombre, desactivarlo o su imagen en Perfiles."


class GesturesPage(QWidget):
    def __init__(self, ctl):
        super().__init__()
        self.ctl = ctl
        self.setObjectName("page")
        self._lib = None

        root = QVBoxLayout(self)
        root.setContentsMargins(28, 24, 28, 24)
        root.setSpacing(14)
        head = QHBoxLayout()
        col = QVBoxLayout()
        t = QLabel("Gestos")
        t.setObjectName("title")
        s = QLabel("Los gestos son comunes a todos los perfiles. Crea los tuyos enseñándole ejemplos a la cámara.")
        s.setObjectName("subtitle")
        col.addWidget(t)
        col.addWidget(s)
        head.addLayout(col, 1)
        self.neg_btn = QPushButton("Ejemplos negativos")
        self.neg_btn.setToolTip("Poses que NO deben activar nada (manos relajadas, teclado…). Reducen activaciones por error.")
        self.neg_btn.clicked.connect(lambda: self._record(NEUTRAL_GESTURE))
        head.addWidget(self.neg_btn)
        new_btn = QPushButton("+ Nuevo gesto")
        new_btn.setObjectName("primary")
        new_btn.clicked.connect(self._new)
        head.addWidget(new_btn)
        root.addLayout(head)

        body = QHBoxLayout()
        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["Activo", "Nombre", "Tipo", "Ejemplos", "Imagen en el perfil activo"])
        self.table.verticalHeader().hide()
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setShowGrid(False)
        hh = self.table.horizontalHeader()
        hh.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        for c in (0, 2, 3, 4):
            hh.setSectionResizeMode(c, QHeaderView.ResizeMode.ResizeToContents)
        self.table.itemSelectionChanged.connect(self._selection_changed)
        body.addWidget(self.table, 3)

        detail = QFrame()
        detail.setObjectName("card")
        detail.setMinimumWidth(300)
        dl = QVBoxLayout(detail)
        dl.setContentsMargins(16, 14, 16, 14)
        self.d_name = QLabel("Selecciona un gesto")
        self.d_name.setObjectName("bigvalue")
        self.d_name.setWordWrap(True)
        dl.addWidget(self.d_name)
        self.d_info = QLabel("")
        self.d_info.setWordWrap(True)
        self.d_info.setObjectName("subtitle")
        dl.addWidget(self.d_info)
        self.sens_lbl = QLabel("")
        dl.addWidget(self.sens_lbl)
        self.sens = QSlider(Qt.Orientation.Horizontal)
        self.sens.setRange(50, 200)
        self.sens.setSingleStep(5)
        self.sens.setToolTip("Más alto = se activa con más facilidad (y más riesgo de activarse por error).")
        self.sens.valueChanged.connect(lambda v: self.sens_lbl.setText(f"Sensibilidad: {v / 100:.2f}"))
        self.sens.sliderReleased.connect(self._sens_changed)
        dl.addWidget(self.sens)
        self.rec_btn = QPushButton("Grabar más ejemplos")
        self.rec_btn.clicked.connect(lambda: self._record(self._selected()))
        self.clear_btn = QPushButton("Borrar ejemplos y volver a grabar")
        self.clear_btn.clicked.connect(self._clear)
        self.rename_btn = QPushButton("Cambiar nombre")
        self.rename_btn.clicked.connect(self._rename)
        self.delete_btn = QPushButton("Eliminar gesto")
        self.delete_btn.setObjectName("danger")
        self.delete_btn.clicked.connect(self._delete)
        for b in (self.rec_btn, self.clear_btn, self.rename_btn, self.delete_btn):
            dl.addWidget(b)
        dl.addSpacing(10)
        diag_t = QLabel("Diagnóstico")
        diag_t.setObjectName("caption")
        dl.addWidget(diag_t)
        self.diag = QLabel("")
        self.diag.setWordWrap(True)
        self.diag.setTextFormat(Qt.TextFormat.RichText)
        dl.addWidget(self.diag)
        dl.addStretch(1)
        body.addWidget(detail, 2)
        root.addLayout(body, 1)

        ctl.library_changed.connect(self.reload)
        self.reload()

    # ---- data -------------------------------------------------------------------
    def _selected(self) -> str | None:
        rows = self.table.selectionModel().selectedRows()
        if not rows:
            return None
        return self.table.item(rows[0].row(), 1).data(Qt.ItemDataRole.UserRole)

    def reload(self):
        keep = self._selected()
        try:
            self._lib = lib = self.ctl.load_library()
        except Exception as exc:
            error_box(self, "Biblioteca no válida", exc)
            return
        active = lib.profile(lib.activeProfileId)
        images = {i.id: i.name for i in lib.images}
        self.table.setRowCount(0)
        for g in lib.gestures:
            r = self.table.rowCount()
            self.table.insertRow(r)
            box = QCheckBox()
            box.setChecked(g.enabled)
            box.toggled.connect(lambda on, gid=g.id: self._toggle(gid, on))
            holder = QWidget()
            hl = QHBoxLayout(holder)
            hl.setContentsMargins(10, 0, 0, 0)
            hl.addWidget(box)
            self.table.setCellWidget(r, 0, holder)
            name = QTableWidgetItem(g.name)
            name.setData(Qt.ItemDataRole.UserRole, g.id)
            self.table.setItem(r, 1, name)
            if g.detector.type == "rule":
                kind, n = "Incluido", "—"
            else:
                kind = "Propio · " + ("2 manos" if g.detector.hands == 2 else "1 mano")
                count = len(lib.samples_of(g.id))
                n = str(count)
            self.table.setItem(r, 2, QTableWidgetItem(kind))
            n_item = QTableWidgetItem(n)
            if g.detector.type == "examples" and int(n) < MIN_SAMPLES:
                n_item.setForeground(Qt.GlobalColor.yellow)
            self.table.setItem(r, 3, n_item)
            img = active.bindings.get(g.id)
            img_item = QTableWidgetItem(images.get(img, img) if img else "(neutral)")
            if not img:
                img_item.setForeground(Qt.GlobalColor.gray)
            self.table.setItem(r, 4, img_item)
            self.table.setRowHeight(r, 38)
        self.neg_btn.setText(f"Ejemplos negativos ({len(lib.samples_of(NEUTRAL_GESTURE))})")
        if keep:
            for r in range(self.table.rowCount()):
                if self.table.item(r, 1).data(Qt.ItemDataRole.UserRole) == keep:
                    self.table.selectRow(r)
                    break
        self._selection_changed()
        self._update_diagnostics()

    def _selection_changed(self):
        gid = self._selected()
        lib = self._lib
        g = None
        if gid and lib:
            try:
                g = lib.gesture(gid)
            except LibraryError:
                g = None
        examples = g is not None and g.detector.type == "examples"
        for w in (self.rec_btn, self.clear_btn, self.delete_btn, self.sens, self.sens_lbl):
            w.setVisible(examples)
        self.rename_btn.setVisible(g is not None)
        if g is None:
            self.d_name.setText("Selecciona un gesto")
            self.d_info.setText("")
            return
        self.d_name.setText(g.name)
        if examples:
            n = len(lib.samples_of(g.id))
            side = {"any": "cualquier mano", "left": "solo mano izquierda", "right": "solo mano derecha"}
            hands = "dos manos" if g.detector.hands == 2 else side[g.detector.handedness]
            warn = f"  ·  graba al menos {MIN_SAMPLES}" if n < MIN_SAMPLES else ""
            self.d_info.setText(f"Gesto propio · {hands} · {n} ejemplos{warn}")
            self.sens.blockSignals(True)
            self.sens.setValue(int(round(g.detector.sensitivity * 100)))
            self.sens.blockSignals(False)
            self.sens_lbl.setText(f"Sensibilidad: {g.detector.sensitivity:.2f}")
        else:
            self.d_info.setText(RULE_HINT)

    def _update_diagnostics(self):
        lib = self._lib
        if lib is None or not any(g.detector.type == "examples" for g in lib.gestures):
            self.diag.setText(f"<span style='color:{MUTED}'>Aún no hay gestos propios.</span>")
            return
        clf = ExampleClassifier.from_library(lib)
        names = {g.id: g.name for g in lib.gestures}
        lines = []
        loo = clf.leave_one_out() if sum(len(m.samples) for m in clf.models) <= 600 else {}
        for m in clf.models:
            ok, wrong, rej = loo.get(m.id, (0, 0, 0))
            total = ok + wrong + rej
            if total:
                rate = ok / total
                color = OK_COLOR if rate >= 0.9 else WARN_COLOR
                lines.append(f"<b>{names.get(m.id, m.id)}</b>: <span style='color:{color}'>{rate:.0%}</span> "
                             f"de sus ejemplos se reconocen sin haberlos visto")
        for a, b, frac in clf.collisions():
            if frac >= 0.2:
                lines.append(f"<span style='color:{WARN_COLOR}'>«{names.get(a, a)}» se parece a «{names.get(b, b)}»"
                             f"</span> ({frac:.0%}). Si se confunden, grábalos más distintos o baja la sensibilidad.")
        disabled = [g.name for g in lib.gestures if g.detector.type == "examples" and not g.enabled]
        if disabled:
            lines.append(f"<span style='color:{MUTED}'>Desactivados: {', '.join(disabled)}</span>")
        self.diag.setText("<br>".join(lines) or f"<span style='color:{MUTED}'>Graba ejemplos para ver el diagnóstico.</span>")

    # ---- actions ---------------------------------------------------------------------
    def _new(self):
        NewGestureWizard(self.ctl, self).exec()
        self.reload()

    def _record(self, gid):
        if gid is None:
            return
        RecordDialog(self.ctl, gid, self).exec()
        self.reload()

    def _toggle(self, gid, on):
        try:
            self.ctl.library_service.set_gesture_enabled(gid, on)
            self.ctl.notify_library_changed()
        except LibraryError as exc:
            error_box(self, "No se pudo cambiar", exc)

    def _sens_changed(self):
        gid = self._selected()
        if not gid:
            return
        try:
            self.ctl.library_service.set_sensitivity(gid, self.sens.value() / 100)
            self.ctl.notify_library_changed()
        except LibraryError as exc:
            error_box(self, "No se pudo cambiar", exc)

    def _clear(self):
        gid = self._selected()
        if gid and confirm(self, "Borrar ejemplos",
                           "Se borrarán los ejemplos de este gesto (conserva su nombre y sus imágenes). "
                           "¿Grabarlos de nuevo ahora?"):
            self.ctl.library_service.clear_samples(gid)
            self.ctl.notify_library_changed()
            self._record(gid)

    def _rename(self):
        gid = self._selected()
        if not gid:
            return
        name, ok = QInputDialog.getText(self, "Cambiar nombre", "Nombre:", text=self._lib.gesture(gid).name)
        if ok and name.strip():
            self.ctl.library_service.rename_gesture(gid, name.strip())
            self.ctl.notify_library_changed()

    def _delete(self):
        gid = self._selected()
        if gid and confirm(self, "Eliminar gesto",
                           f"¿Eliminar «{self._lib.gesture(gid).name}», sus ejemplos y sus imágenes asignadas en "
                           "todos los perfiles?"):
            try:
                self.ctl.library_service.delete_gesture(gid)
                self.ctl.notify_library_changed()
            except LibraryError as exc:
                error_box(self, "No se pudo eliminar", exc)
