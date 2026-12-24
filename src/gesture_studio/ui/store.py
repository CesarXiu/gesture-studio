"""Gesture pack store for QML (``backend.store``): browse the configured
sources, download and import packs, import files or links and export
profiles. Network and ZIP work runs on worker threads; the library is only
changed through ``packs.import_pack``, which validates everything first."""

from __future__ import annotations

import logging
import os
import tempfile
from pathlib import Path

from PySide6.QtCore import Property, QObject, QUrl, Signal, Slot

from .. import packs, packsource
from .. import catalog
from ..library import LibraryError, slugify
from .common import run_async

log = logging.getLogger(__name__)


def _local_path(url) -> str:
    if isinstance(url, QUrl):
        return url.toLocalFile()
    url = str(url or "")
    return QUrl(url).toLocalFile() if url.startswith("file:") else url


def _size_text(n: int) -> str:
    if not n:
        return ""
    return f"{n / 1e6:.1f} MB" if n >= 1e5 else f"{max(1, round(n / 1e3))} KB"


class Store(QObject):
    changed = Signal()
    progressChanged = Signal()
    installed = Signal(str, str)        # profile id, profile name (offer to activate)
    _progress_from_worker = Signal(float)

    def __init__(self, backend):
        super().__init__(backend)
        self.backend = backend
        self.svc = backend.svc
        self._raw: list[dict] = []
        self._items: list[dict] = []
        self._errors: list[str] = []
        self._loading = False
        self._loaded_once = False
        self._busy = ""            # url being downloaded / "file" / "export"
        self._progress = 0.0
        self._progress_from_worker.connect(self._set_progress)
        backend.libraryChanged.connect(self._annotate)
        backend.settingsChanged.connect(self.changed)

    # ---- properties --------------------------------------------------------------
    @Property("QVariant", notify=changed)
    def items(self):
        return self._items

    @Property("QVariant", notify=changed)
    def errors(self):
        return self._errors

    @Property(bool, notify=changed)
    def loading(self):
        return self._loading

    @Property(bool, notify=changed)
    def loadedOnce(self):
        return self._loaded_once

    @Property(str, notify=changed)
    def busy(self):
        return self._busy

    @Property(float, notify=progressChanged)
    def progress(self):
        return self._progress

    @Property("QVariant", notify=changed)
    def sources(self):
        out = []
        for text in self._source_texts():
            try:
                src = packsource.parse_source(text)
                label = src.label
            except packsource.SourceError:
                label = text
            out.append({"text": text, "label": label, "official": text == packsource.DEFAULT_SOURCE})
        return out

    @Property(str, constant=True)
    def defaultSource(self):
        return packsource.DEFAULT_SOURCE

    def _set_progress(self, value: float):
        self._progress = value
        self.progressChanged.emit()

    def _source_texts(self) -> list[str]:
        return list(self.backend._loaded.app.packSources)

    # ---- browsing ------------------------------------------------------------------
    @Slot()
    def refresh(self):
        if self._loading:
            return
        texts = self._source_texts()
        self._loading = True
        self.changed.emit()

        def work():
            found, errors = [], []
            for text in texts:
                try:
                    found += packsource.list_packs(packsource.parse_source(text))
                except packsource.SourceError as exc:
                    errors.append(f"{text}: {exc}")
            return found, errors

        def done(result, err):
            self._loading = False
            self._loaded_once = True
            if err is not None:
                self._raw, self._errors = [], [str(err)]
            else:
                self._raw, self._errors = result
            self._annotate()

        run_async(work, done)

    def _annotate(self):
        """Mark packs already installed (a profile imported from them)."""
        installed = {}  # pack id -> (version, profile id, profile name)
        try:
            for p in self.backend.ctl.load_library().profiles:
                if p.pack and p.pack.get("id"):
                    installed.setdefault(p.pack["id"], (p.pack.get("version", ""), p.id, p.name))
        except Exception:  # library errors are reported elsewhere
            pass
        items = []
        for e in self._raw:
            have = installed.get(e["id"]) if e["id"] else None
            items.append({**e,
                          "installed": have is not None,
                          "update": have is not None and packs.is_newer(e["version"], have[0]),
                          "installedVersion": have[0] if have else "",
                          "localProfileId": have[1] if have else "",
                          "localProfileName": have[2] if have else ""})
        self._items = items
        self.changed.emit()

    # ---- sources ---------------------------------------------------------------------
    @Slot(str, result=str)
    def addSource(self, text) -> str:
        try:
            src = packsource.parse_source(text)
        except packsource.SourceError as exc:
            return str(exc)
        if src.kind == "file":
            return "Eso es un paquete, no una fuente: usa «Importar desde enlace»."
        texts = self._source_texts()
        if src.text in texts:
            return "Esa fuente ya está en la lista."
        err = self.backend.setSetting("app", "packSources", texts + [src.text])
        if not err:
            self.backend.toast.emit(f"Fuente añadida: {src.label}", "ok")
            self.refresh()
        return err

    @Slot(str)
    def removeSource(self, text):
        texts = [t for t in self._source_texts() if t != text]
        if not self.backend.setSetting("app", "packSources", texts):
            self._raw = [e for e in self._raw if e["source"] != text]
            self._annotate()

    @Slot()
    def restoreOfficial(self):
        texts = self._source_texts()
        if packsource.DEFAULT_SOURCE not in texts:
            if not self.backend.setSetting("app", "packSources", [packsource.DEFAULT_SOURCE] + texts):
                self.refresh()

    # ---- installing ------------------------------------------------------------------
    def _run_import(self, busy: str, work, label: str, replacing: bool = False, quiet: bool = False):
        if self._busy:
            self.backend.toast.emit("Espera a que termine la descarga en curso.", "info")
            return
        self._busy = busy
        self._set_progress(0.0)
        self.changed.emit()

        def done(result, err):
            self._busy = ""
            self.changed.emit()
            if err is not None:
                msg = str(err)
                self.backend.toast.emit(f"No se pudo {label}: {msg.splitlines()[0]}"
                                        + ("\n" + "\n".join(err.problems[:3]) if getattr(err, "problems", None) else ""),
                                        "error")
                return
            self.backend.ctl.notify_library_changed()
            try:  # the first profile of the library is activated by the import
                active = self.svc.load().activeProfileId == result.profile_id
            except LibraryError:
                active = False
            if replacing:
                text = f"Perfil «{result.profile_name}» actualizado"
            else:
                text = f"Perfil «{result.profile_name}» añadido" + (" y activado" if active else "")
            if result.gestures_created:
                text += f" con {len(result.gestures_created)} gesto(s) nuevo(s)"
            self.backend.toast.emit(text, "ok")
            for w in result.warnings:
                self.backend.toast.emit(w, "info")
            if not replacing and not quiet and not active:
                self.installed.emit(result.profile_id, result.profile_name)

        run_async(work, done)

    def _download_and_import(self, url: str, sha: str, source: str, replace: str = "", activate: bool = False):
        fd, tmp = tempfile.mkstemp(prefix="gesturepack-", suffix=packs.EXTENSION)
        os.close(fd)
        try:
            packsource.download(url, tmp, sha or None,
                                progress=lambda d, t: self._progress_from_worker.emit(d / t if t else 0.0))
            return packs.import_pack(self.svc, tmp, source=source, replace_profile=replace or None, activate=activate)
        finally:
            Path(tmp).unlink(missing_ok=True)

    @Slot(str, str, str)
    def install(self, url, sha, source):
        """Install as a new profile."""
        self._run_import(url, lambda: self._download_and_import(url, sha, source), "instalar el paquete")

    @Slot(str, str, str)
    def installQuiet(self, url, sha, source):
        """Install as a new profile without offering to activate it."""
        self._run_import(url, lambda: self._download_and_import(url, sha, source), "instalar el paquete", quiet=True)

    @Slot(str, str, str)
    def installAndActivate(self, url, sha, source):
        """First-run assistant: install, make it the active profile and drop
        the empty starter profile if it is still untouched."""
        def work():
            result = self._download_and_import(url, sha, source, activate=True)
            try:
                lib = self.svc.load()
                starter = next((p for p in lib.profiles if p.id == catalog.STARTER_PROFILE_ID), None)
                if starter and not starter.bindings and not starter.neutralImageId and lib.activeProfileId != starter.id:
                    self.svc.delete_profile(starter.id)
            except LibraryError:
                pass
            return result

        self._run_import(url, work, "instalar el paquete", quiet=True)

    @Slot(str, str, str, str)
    def update(self, url, sha, source, profile_id):
        """Replace ``profile_id`` (installed from this pack) with the new version."""
        self._run_import(url, lambda: self._download_and_import(url, sha, source, profile_id),
                         "actualizar el perfil", replacing=True)

    @Slot("QVariant")
    def importFile(self, file_url):
        path = _local_path(file_url)
        if not path:
            return
        self._run_import("file", lambda: packs.import_pack(self.svc, path, source=""), "importar el paquete")

    @Slot(str, result=str)
    def importLink(self, text) -> str:
        """A direct link to a pack is downloaded; any other source is added."""
        try:
            src = packsource.parse_source(text)
        except packsource.SourceError as exc:
            return str(exc)
        if src.kind != "file":
            return self.addSource(text)
        self._run_import(src.url, lambda: self._download_and_import(src.url, "", src.text), "importar el paquete")
        return ""

    # ---- export -----------------------------------------------------------------------
    @Slot(str, result="QVariant")
    def exportDefaults(self, pid):
        prof = next((p for p in self.backend._profiles if p["id"] == pid), {})
        name = prof.get("name", "")
        # a profile that came from a pack keeps the pack id, so publishing it
        # again is seen as an update of that pack
        pack_id, version = prof.get("packId", ""), prof.get("packVersion", "")
        return {"name": name, "version": packs.next_version(version) if pack_id else "1.0.0",
                "packId": pack_id, "author": "", "description": "",
                "file": QUrl.fromLocalFile(str(Path.home() / "Documents" / ((slugify(name) or "paquete") + packs.EXTENSION))).toString()}

    @Slot(str, "QVariant", str, str, str, str, str, result=str)
    def exportProfile(self, pid, file_url, name, description, author, version, pack_id="") -> str:
        path = _local_path(file_url)
        if not path:
            return "Elige dónde guardar el paquete."
        try:
            packs._check_meta(name.strip(), description, author, version)
        except packs.PackError as exc:
            return "; ".join(exc.problems)

        def work():
            return packs.export_profile(self.svc, pid, path, name=name, description=description,
                                        author=author, version=version, pack_id=pack_id or None)

        def done(result, err):
            self._busy = ""
            self.changed.emit()
            if err is not None:
                msg = "; ".join(err.problems) if getattr(err, "problems", None) else str(err)
                self.backend.toast.emit(f"No se pudo exportar: {msg}", "error")
            else:
                self.backend.toast.emit(f"Paquete guardado: {Path(result).name} ({_size_text(Path(result).stat().st_size)})", "ok")

        self._busy = "export"
        self.changed.emit()
        run_async(work, done)
        return ""

