"""Bridge between the Qt UI and the engine.

Owns the single ``Engine`` (and therefore the webcam), runs the blocking
start/stop calls on worker threads, polls the engine status and the library
file, and re-emits everything as Qt signals for the pages."""

from __future__ import annotations

import logging

from PySide6.QtCore import QObject, QTimer, Signal

from ..engine import ERROR, RECONNECTING, RUNNING, STARTING, STOPPING, Engine, EngineStatus
from ..library import Library, LibraryService
from ..settings import AppSettings, SettingsService
from .common import run_async

log = logging.getLogger(__name__)


class EngineController(QObject):
    status_changed = Signal(object)    # EngineStatus, every poll
    busy_changed = Signal(bool)        # start/stop in progress
    start_failed = Signal(str)
    library_changed = Signal()         # library.json changed (any source)
    settings_changed = Signal()

    POLL_MS = 400

    def __init__(self, settings: SettingsService, library: LibraryService):
        super().__init__()
        self.settings_service = settings
        self.library_service = library
        self.engine = Engine()
        self.busy = False
        self._lib_mtime = library.mtime()
        self._status = EngineStatus()
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._poll)
        self._timer.start(self.POLL_MS)

    # ---- state -----------------------------------------------------------------
    @property
    def status(self) -> EngineStatus:
        return self._status

    @property
    def running(self) -> bool:
        return self._status.state in (STARTING, RUNNING, RECONNECTING)

    def load_settings(self) -> AppSettings:
        return self.settings_service.load()

    def load_library(self) -> Library:
        return self.library_service.load()

    # ---- engine control ----------------------------------------------------------
    def _set_busy(self, value: bool):
        self.busy = value
        self.busy_changed.emit(value)

    def start(self, on_started=None):
        if self.busy or self.running:
            if on_started and self.running:
                on_started(True)
            return
        try:
            settings = self.settings_service.load()
        except Exception as exc:
            self.start_failed.emit(f"Ajustes no válidos:\n{exc}")
            return
        self._set_busy(True)

        def done(_res, err):
            self._set_busy(False)
            self._poll()
            if err is not None:
                self.start_failed.emit(str(err))
            if on_started:
                on_started(err is None)

        run_async(self.engine.start, done, settings, self.library_service)

    def stop(self, on_stopped=None):
        if self.busy:
            return
        self._set_busy(True)

        def done(_res, _err):
            self._set_busy(False)
            self._poll()
            if on_stopped:
                on_stopped()

        run_async(self.engine.stop, done)

    def restart(self):
        """Apply new settings: stop and start again if running."""
        if self.running:
            self.stop(on_stopped=self.start)

    def stop_blocking(self):
        """Used when quitting: release the webcam before the process exits."""
        self._timer.stop()
        try:
            self.engine.stop()
        except Exception:
            log.exception("Error stopping the engine")

    def switch_profile(self, profile_id: str):
        """Persist the active profile; a running engine applies it at once."""
        if self.running:
            self.engine.switch_profile(profile_id)
        else:
            lib = self.library_service.load()
            self.library_service.resolve(lib, profile_id)
            self.library_service.set_active_profile(profile_id)
        self.notify_library_changed()

    def notify_library_changed(self):
        """Tell the pages the library changed. Deferred to the next event
        loop turn so a widget can trigger it from its own signal safely."""
        self._lib_mtime = self.library_service.mtime()
        QTimer.singleShot(0, self.library_changed.emit)

    # ---- polling -------------------------------------------------------------------
    def _poll(self):
        st = self.engine.status()
        if st.state == ERROR and self._status.state != ERROR and st.error:
            log.error("Engine error: %s", st.error)
        self._status = st
        self.status_changed.emit(st)
        mtime = self.library_service.mtime()
        if mtime != self._lib_mtime:
            self._lib_mtime = mtime
            self.library_changed.emit()

    @staticmethod
    def is_transitioning(st: EngineStatus) -> bool:
        return st.state in (STARTING, STOPPING)
