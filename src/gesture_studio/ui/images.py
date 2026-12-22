"""Image library: thumbnails, add, rename, remove (with usage check)."""

from __future__ import annotations

from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import (
    QFileDialog, QHBoxLayout, QInputDialog, QLabel, QListView, QListWidget, QListWidgetItem, QPushButton,
    QVBoxLayout, QWidget,
)

from ..library import LibraryError
from .common import confirm, error_box, media_thumbnail

FILTER = "Imágenes y vídeos (*.png *.jpg *.jpeg *.webp *.bmp *.mp4 *.mov *.webm *.avi *.mkv)"


class ImagesPage(QWidget):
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
        t = QLabel("Imágenes")
        t.setObjectName("title")
        s = QLabel("Biblioteca común a todos los perfiles. Los archivos se copian a la carpeta de la aplicación.")
        s.setObjectName("subtitle")
        col.addWidget(t)
        col.addWidget(s)
        head.addLayout(col, 1)
        self.rename_btn = QPushButton("Cambiar nombre")
        self.rename_btn.clicked.connect(self._rename)
        self.remove_btn = QPushButton("Eliminar")
        self.remove_btn.setObjectName("danger")
        self.remove_btn.clicked.connect(self._remove)
        add = QPushButton("+ Añadir imágenes")
        add.setObjectName("primary")
        add.clicked.connect(self._add)
        head.addWidget(self.rename_btn)
        head.addWidget(self.remove_btn)
        head.addWidget(add)
        root.addLayout(head)

        self.grid = QListWidget()
        self.grid.setViewMode(QListView.ViewMode.IconMode)
        self.grid.setIconSize(QSize(150, 150))
        self.grid.setGridSize(QSize(180, 200))
        self.grid.setResizeMode(QListView.ResizeMode.Adjust)
        self.grid.setMovement(QListView.Movement.Static)
        self.grid.setWordWrap(True)
        self.grid.setSpacing(8)
        self.grid.itemSelectionChanged.connect(self._selection)
        root.addWidget(self.grid, 1)
        self.info = QLabel("")
        self.info.setObjectName("subtitle")
        self.info.setWordWrap(True)
        root.addWidget(self.info)

        ctl.library_changed.connect(self.reload)
        self.reload()

    def _selected(self):
        items = self.grid.selectedItems()
        return items[0].data(Qt.ItemDataRole.UserRole) if items else None

    def reload(self):
        keep = self._selected()
        try:
            self._lib = lib = self.ctl.load_library()
        except Exception as exc:
            error_box(self, "Biblioteca no válida", exc)
            return
        media = self.ctl.library_service.media_dir
        self.grid.clear()
        for img in lib.images:
            item = QListWidgetItem(media_thumbnail(media / img.file, 150), img.name)
            item.setData(Qt.ItemDataRole.UserRole, img.id)
            refs = lib.image_references(img.id)
            item.setToolTip("Usada en: " + ", ".join(refs) if refs else "Sin usar")
            self.grid.addItem(item)
            if img.id == keep:
                item.setSelected(True)
        self._selection()

    def _selection(self):
        iid = self._selected()
        self.rename_btn.setEnabled(iid is not None)
        self.remove_btn.setEnabled(iid is not None)
        if iid is None or self._lib is None:
            self.info.setText(f"{len(self._lib.images) if self._lib else 0} imágenes")
            return
        refs = self._lib.image_references(iid)
        names = {p.id: p.name for p in self._lib.profiles}
        gnames = {g.id: g.name for g in self._lib.gestures}
        uses = []
        for r in refs:
            pid, what = r.split(": ", 1)
            uses.append(f"{names.get(pid, pid)} → {'neutral' if what == 'neutral' else gnames.get(what, what)}")
        self.info.setText(("Usada en: " + "; ".join(uses)) if uses else "Esta imagen no se usa en ningún perfil.")

    def _add(self):
        files, _ = QFileDialog.getOpenFileNames(self, "Añadir imágenes", "", FILTER)
        errors = []
        for f in files:
            try:
                self.ctl.library_service.add_image(f)
            except LibraryError as exc:
                errors.append(str(exc))
        if files:
            self.ctl.notify_library_changed()
        if errors:
            error_box(self, "Algunos archivos no se añadieron", "\n".join(errors))

    def _rename(self):
        iid = self._selected()
        if not iid:
            return
        name, ok = QInputDialog.getText(self, "Cambiar nombre", "Nombre:", text=self._lib.image(iid).name)
        if ok and name.strip():
            self.ctl.library_service.rename_image(iid, name.strip())
            self.ctl.notify_library_changed()

    def _remove(self):
        iid = self._selected()
        if not iid:
            return
        refs = self._lib.image_references(iid)
        text = f"¿Eliminar «{self._lib.image(iid).name}»?"
        if refs:
            text += f"\n\nSe usa en {len(refs)} asignación(es); esos gestos mostrarán la imagen neutral."
        if confirm(self, "Eliminar imagen", text):
            try:
                self.ctl.library_service.remove_image(iid, force=True)
                self.ctl.notify_library_changed()
            except LibraryError as exc:
                error_box(self, "No se pudo eliminar", exc)
