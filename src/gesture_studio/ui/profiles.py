"""Profiles: which image each gesture shows, plus the neutral image."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView, QHBoxLayout, QHeaderView, QInputDialog, QLabel, QListWidget, QListWidgetItem,
    QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from ..library import LibraryError, slugify
from .common import confirm, error_box
from .recording import ImagePicker


class ProfilesPage(QWidget):
    def __init__(self, ctl):
        super().__init__()
        self.ctl = ctl
        self.setObjectName("page")
        self._lib = None

        root = QVBoxLayout(self)
        root.setContentsMargins(28, 24, 28, 24)
        root.setSpacing(14)
        t = QLabel("Perfiles")
        t.setObjectName("title")
        s = QLabel("Cada perfil decide qué imagen muestra cada gesto. Solo un perfil está activo; "
                   "cambiarlo no corta la cámara virtual.")
        s.setObjectName("subtitle")
        root.addWidget(t)
        root.addWidget(s)

        body = QHBoxLayout()
        left = QVBoxLayout()
        self.list = QListWidget()
        self.list.setMaximumWidth(260)
        self.list.itemSelectionChanged.connect(self._show_profile)
        left.addWidget(self.list, 1)
        for text, slot, name in (("Activar", self._activate, "primary"), ("+ Nuevo", self._new, None),
                                 ("Duplicar", self._duplicate, None), ("Cambiar nombre", self._rename, None),
                                 ("Eliminar", self._delete, "danger")):
            b = QPushButton(text)
            if name:
                b.setObjectName(name)
            b.clicked.connect(slot)
            b.setMaximumWidth(260)
            left.addWidget(b)
            if text == "Activar":
                self.activate_btn = b
            if text == "Eliminar":
                self.delete_btn = b
        body.addLayout(left)

        right = QVBoxLayout()
        neutral_row = QHBoxLayout()
        neutral_row.addWidget(QLabel("Imagen neutral (sin gesto)"))
        self.neutral = ImagePicker(ctl, none_label="(solo color de fondo)")
        self.neutral.activated.connect(self._neutral_changed)
        neutral_row.addWidget(self.neutral, 1)
        right.addLayout(neutral_row)
        self.table = QTableWidget(0, 2)
        self.table.setHorizontalHeaderLabels(["Gesto", "Imagen"])
        self.table.verticalHeader().hide()
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setShowGrid(False)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        right.addWidget(self.table, 1)
        body.addLayout(right, 1)
        root.addLayout(body, 1)

        ctl.library_changed.connect(self.reload)
        self.reload()

    def _selected(self):
        items = self.list.selectedItems()
        return items[0].data(Qt.ItemDataRole.UserRole) if items else None

    def reload(self):
        keep = self._selected()
        try:
            self._lib = lib = self.ctl.load_library()
        except Exception as exc:
            error_box(self, "Biblioteca no válida", exc)
            return
        self.list.blockSignals(True)
        self.list.clear()
        target = keep if any(p.id == keep for p in lib.profiles) else lib.activeProfileId
        for p in lib.profiles:
            active = p.id == lib.activeProfileId
            item = QListWidgetItem(("● " if active else "   ") + p.name)
            item.setData(Qt.ItemDataRole.UserRole, p.id)
            if active:
                item.setForeground(Qt.GlobalColor.green)
                item.setToolTip("Perfil activo")
            self.list.addItem(item)
            if p.id == target:
                item.setSelected(True)
        self.list.blockSignals(False)
        self._show_profile()

    def _show_profile(self):
        pid = self._selected()
        lib = self._lib
        if not pid or lib is None:
            self.table.setRowCount(0)
            return
        prof = lib.profile(pid)
        self.activate_btn.setEnabled(pid != lib.activeProfileId)
        self.delete_btn.setEnabled(pid != lib.activeProfileId)
        self.neutral.reload(selected=prof.neutralImageId, lib=lib)
        self.table.setRowCount(0)
        for g in lib.gestures:
            r = self.table.rowCount()
            self.table.insertRow(r)
            label = g.name + ("" if g.enabled else "  (desactivado)")
            item = QTableWidgetItem(label)
            if not g.enabled:
                item.setForeground(Qt.GlobalColor.gray)
            self.table.setItem(r, 0, item)
            picker = ImagePicker(self.ctl, lib=lib, selected=prof.bindings.get(g.id))
            picker.activated.connect(lambda _i, gid=g.id, w=picker: self._bind(gid, w.currentData()))
            self.table.setCellWidget(r, 1, picker)
            self.table.setRowHeight(r, 48)

    # ---- actions ------------------------------------------------------------------
    def _bind(self, gid, image):
        pid = self._selected()
        try:
            if image:
                self.ctl.library_service.bind(pid, gid, image)
            elif gid in self._lib.profile(pid).bindings:
                self.ctl.library_service.unbind(pid, gid)
            self.ctl.notify_library_changed()
        except LibraryError as exc:
            error_box(self, "No se pudo asignar", exc)

    def _neutral_changed(self, _i):
        try:
            self.ctl.library_service.set_neutral(self._selected(), self.neutral.currentData())
            self.ctl.notify_library_changed()
        except LibraryError as exc:
            error_box(self, "No se pudo cambiar", exc)

    def _activate(self):
        pid = self._selected()
        if pid:
            try:
                self.ctl.switch_profile(pid)
            except Exception as exc:
                error_box(self, "No se pudo activar", exc)

    def _ask_name(self, title, text=""):
        name, ok = QInputDialog.getText(self, title, "Nombre del perfil:", text=text)
        return name.strip() if ok and name.strip() else None

    def _unique_id(self, name):
        base = slugify(name)
        taken = {p.id for p in self._lib.profiles}
        pid, n = base, 2
        while pid in taken:
            pid, n = f"{base}-{n}", n + 1
        return pid

    def _new(self):
        name = self._ask_name("Nuevo perfil")
        if name:
            self.ctl.library_service.create_profile(self._unique_id(name), name)
            self.ctl.notify_library_changed()

    def _duplicate(self):
        pid = self._selected()
        if not pid:
            return
        name = self._ask_name("Duplicar perfil", f"{self._lib.profile(pid).name} (copia)")
        if name:
            self.ctl.library_service.create_profile(self._unique_id(name), name, copy_from=pid)
            self.ctl.notify_library_changed()

    def _rename(self):
        pid = self._selected()
        if not pid:
            return
        name = self._ask_name("Cambiar nombre", self._lib.profile(pid).name)
        if name:
            self.ctl.library_service.rename_profile(pid, name)
            self.ctl.notify_library_changed()

    def _delete(self):
        pid = self._selected()
        if pid and confirm(self, "Eliminar perfil", f"¿Eliminar el perfil «{self._lib.profile(pid).name}»?"):
            try:
                self.ctl.library_service.delete_profile(pid)
                self.ctl.notify_library_changed()
            except LibraryError as exc:
                error_box(self, "No se pudo eliminar", exc)
