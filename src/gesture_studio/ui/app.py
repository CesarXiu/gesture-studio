"""Desktop application entry point (PySide6 + QML).

    .\\.venv\\Scripts\\pythonw.exe studio_app.py            (no console window)
    .\\.venv\\Scripts\\python.exe  studio_app.py --minimized
    .\\.venv\\Scripts\\python.exe  studio_app.py --dev      (reload on save)

In ``--dev`` mode saving a ``.qml`` file reloads the window in place (the
engine keeps running) and saving a ``.py`` file restarts the app."""

from __future__ import annotations

import argparse
import gc
import logging
import logging.handlers
import os
import sys
from pathlib import Path

import shiboken6

from PySide6.QtCore import QFileSystemWatcher, QProcess, Qt, QTimer, QUrl
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuick import QQuickWindow, QSGRendererInterface
from PySide6.QtQuickControls2 import QQuickStyle
from PySide6.QtWidgets import QApplication, QMessageBox

from ..library import LibraryService
from ..settings import AppPreferences, SettingsError, SettingsService
from .backend import Backend
from .common import MUTED, clear_thumbnails, status_icon
from .controller import EngineController
from .providers import FrameProvider, MediaProvider, ProbeProvider
from .tray import Tray

INSTANCE_KEY = "GestureStudio-" + (os.environ.get("USERNAME") or "user")
QML_DIR = Path(__file__).resolve().parent / "qml"
SRC_DIR = Path(__file__).resolve().parents[1]
log = logging.getLogger("gesture_studio")


def _choose_renderer() -> None:
    """Draw the interface with Qt's software renderer. The UI (cards, text,
    a 15 fps preview) does not need the GPU, and Direct3D would load the
    graphics driver into the process, where it stays after the window is
    released to the tray. ``GESTURE_STUDIO_GPU=1`` (or an explicit
    ``QT_QUICK_BACKEND``) keeps Qt's default renderer."""
    if os.environ.get("GESTURE_STUDIO_GPU") == "1" or os.environ.get("QT_QUICK_BACKEND"):
        return
    QQuickWindow.setGraphicsApi(QSGRendererInterface.GraphicsApi.Software)


def _setup_logging(data_dir) -> None:
    data_dir.mkdir(parents=True, exist_ok=True)
    handler = logging.handlers.RotatingFileHandler(
        data_dir / "gesture-studio.log", maxBytes=1_000_000, backupCount=2, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(threadName)s %(name)s: %(message)s"))
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    root.addHandler(handler)
    if sys.stderr is not None:  # pythonw has no console
        root.addHandler(logging.StreamHandler())


def _notify_running_instance() -> bool:
    """True if another instance is running (it is asked to show itself)."""
    sock = QLocalSocket()
    sock.connectToServer(INSTANCE_KEY)
    if sock.waitForConnected(300):
        sock.write(b"show")
        sock.flush()
        sock.waitForBytesWritten(300)
        sock.disconnectFromServer()
        return True
    return False


class Window:
    """Owns the disposable QML engine; the application backend stays alive."""

    def __init__(self, backend: Backend):
        self.backend = backend
        self.engine = None
        self.root = None
        self._geometry = None
        self._maximized = False
        self._unload_scheduled = False

    def _create(self):
        engine = QQmlApplicationEngine()
        engine.addImageProvider("frames", FrameProvider(self.backend.ctl))
        engine.addImageProvider("media", MediaProvider(self.backend))
        engine.addImageProvider("probe", ProbeProvider(self.backend))
        engine.rootContext().setContextProperty("backend", self.backend)
        engine.load(QUrl.fromLocalFile(str(QML_DIR / "Main.qml")))
        roots = engine.rootObjects()
        if not roots:
            shiboken6.delete(engine)
            raise RuntimeError("No se pudo cargar la interfaz (Main.qml). Revisa el registro.")
        return engine, roots[-1]

    def _attach(self, engine, root):
        self.engine, self.root = engine, root
        if self._geometry is not None:
            self.root.setGeometry(self._geometry)
        self.backend.attach_window(self.root)
        self.root.canUnloadChanged.connect(self.schedule_unload)

    def load(self, visible: bool):
        if visible:
            self._attach(*self._create())
            self._activate()

    def _remember_geometry(self):
        if self.root is not None:
            self._maximized = bool(self.root.windowState() & Qt.WindowState.WindowMaximized)
            if not self._maximized:
                self._geometry = self.root.geometry()

    def reload(self):
        """Dev mode: rebuild the QML tree; Python state (engine, page) survives."""
        if self.root is None:
            return  # the next opening will load fresh QML from disk
        visible = self.visible()
        old_engine, old_root = self.engine, self.root
        self._remember_geometry()
        try:
            replacement = self._create()
        except RuntimeError as exc:
            log.error("%s", exc)
            return
        old_root.setProperty("allowClose", True)
        old_root.hide()
        shiboken6.delete(old_engine)
        self._attach(*replacement)
        if visible:
            self._activate()
        else:
            self.schedule_unload()
        log.info("QML reloaded")

    def show(self):
        if self.root is None:
            try:
                self._attach(*self._create())
            except RuntimeError as exc:
                log.error("%s", exc)
                QMessageBox.critical(None, "Gesture Studio", str(exc))
                return
            log.info("QML interface restored from tray")
        self._activate()

    def _activate(self):
        if self.root.windowState() & Qt.WindowState.WindowMaximized or self._maximized:
            self.root.showMaximized()
            self._maximized = False
        elif self.root.windowState() & Qt.WindowState.WindowMinimized:
            self.root.showNormal()
        else:
            self.root.show()
        self.root.raise_()
        self.root.requestActivate()

    def schedule_unload(self):
        # Closing is a QML callback; delete its engine on the next event turn.
        if not self._unload_scheduled:
            self._unload_scheduled = True
            QTimer.singleShot(0, self.release_hidden)

    def release_hidden(self):
        self._unload_scheduled = False
        if self.root is None or self.visible() or not self.root.property("canUnload"):
            return
        self.dispose()
        log.info("QML interface released while running in the tray")

    def dispose(self):
        if self.engine is None:
            return
        self._remember_geometry()
        engine, root = self.engine, self.root
        self.engine = self.root = None
        root.setProperty("allowClose", True)
        root.hide()
        shiboken6.delete(engine)
        self.backend.detach_window()
        del engine, root
        clear_thumbnails()
        gc.collect()

    def hide(self):
        if self.root is not None:
            self.root.hide()

    def visible(self) -> bool:
        return bool(self.root is not None and self.root.isVisible())


def _watch_dev(app, window: Window, restart):
    """--dev: reload QML on .qml changes, restart the app on .py changes."""
    watcher = QFileSystemWatcher(app)
    timer = QTimer(app)
    timer.setSingleShot(True)
    timer.setInterval(250)
    pending = {"py": False}

    def add_all():
        paths = [str(p) for p in QML_DIR.rglob("*.qml")] + [str(p) for p in SRC_DIR.rglob("*.py")]
        paths += [str(QML_DIR)] + [str(p) for p in QML_DIR.rglob("*") if p.is_dir()]
        known = set(watcher.files()) | set(watcher.directories())
        new = [p for p in paths if p not in known]
        if new:
            watcher.addPaths(new)

    def changed(path):
        if path.endswith(".py"):
            pending["py"] = True
        timer.start()

    def fire():
        if pending["py"]:
            log.info("Python source changed: restarting")
            restart()
            return
        add_all()  # editors replace files on save; re-arm the watch
        window.reload()

    watcher.fileChanged.connect(changed)
    watcher.directoryChanged.connect(changed)
    timer.timeout.connect(fire)
    add_all()
    return watcher


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="studio_app.py", description="Gesture Studio desktop app")
    parser.add_argument("--minimized", action="store_true", help="start hidden in the system tray")
    parser.add_argument("--config", help="settings JSON path")
    parser.add_argument("--data-dir", help="library/media folder")
    parser.add_argument("--dev", action="store_true", help="reload the interface when source files change")
    raw_args = list(sys.argv[1:] if argv is None else argv)
    args = parser.parse_args(raw_args)

    QApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    _choose_renderer()
    QQuickStyle.setStyle("Basic")
    app = QApplication(sys.argv[:1])
    app.setApplicationName("Gesture Studio")
    app.setOrganizationName("GestureStudio")
    app.setQuitOnLastWindowClosed(False)  # keeps running in the tray
    app.setWindowIcon(status_icon(MUTED))

    if _notify_running_instance():
        return 0
    QLocalServer.removeServer(INSTANCE_KEY)
    server = QLocalServer()
    server.listen(INSTANCE_KEY)

    library = LibraryService(args.data_dir)
    _setup_logging(library.data_dir)
    log.info("Gesture Studio starting (data: %s)", library.data_dir)
    settings = SettingsService(args.config)
    try:
        prefs = settings.load().app
    except SettingsError as exc:
        log.warning("Invalid settings: %s", exc)
        prefs = AppPreferences()
    try:
        library.load()  # creates the initial library on first run
    except Exception as exc:
        QMessageBox.critical(None, "Gesture Studio", f"No se pudo abrir la biblioteca:\n{exc}")
        return 1

    ctl = EngineController(settings, library)
    backend = Backend(ctl, dev_mode=args.dev)
    window = Window(backend)

    def shutdown():
        window.hide()
        tray.hide()
        backend.stop_desktop_services()
        ctl.stop_blocking()
        server.close()

    def quit_app():
        log.info("Quitting: stopping engine")
        shutdown()
        app.quit()

    def restart_app():
        shutdown()
        if getattr(sys, "frozen", False):  # packaged app: relaunch the .exe itself
            QProcess.startDetached(sys.executable, raw_args)
        else:
            QProcess.startDetached(sys.executable, [str(Path(sys.argv[0]).resolve()), *raw_args])
        app.quit()

    tray = Tray(ctl, window.show, quit_app, window.visible, backend)
    backend.tray_available = tray.available
    backend.quitRequested.connect(quit_app)
    backend.windowHidden.connect(tray.hint_hidden)
    backend.windowHidden.connect(window.schedule_unload)
    ctl.start_failed.connect(lambda _m: window.show())

    def on_connection():
        sock = server.nextPendingConnection()
        if sock is not None:
            sock.readyRead.connect(lambda: (sock.readAll(), window.show()))

    server.newConnection.connect(on_connection)
    app.aboutToQuit.connect(ctl.stop_blocking)
    app.aboutToQuit.connect(backend.stop_desktop_services)

    show = backend.setupNeeded or not tray.available or not (args.minimized or prefs.startMinimized)
    try:
        window.load(visible=show)
    except RuntimeError as exc:
        QMessageBox.critical(None, "Gesture Studio", str(exc))
        return 1
    if args.dev:
        app._dev_watcher = _watch_dev(app, window, restart_app)
        log.info("Dev mode: QML reloads on save, Python changes restart the app")
    if prefs.startEngineOnLaunch and not backend.setupNeeded:
        ctl.start()
    code = app.exec()
    # Destroy the QML tree before the Python objects it binds to (backend).
    window.dispose()
    log.info("Gesture Studio closed")
    return code
