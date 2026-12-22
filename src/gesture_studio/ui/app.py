"""Desktop application entry point.

    .\\.venv\\Scripts\\pythonw.exe studio_app.py            (no console window)
    .\\.venv\\Scripts\\python.exe  studio_app.py --minimized
"""

from __future__ import annotations

import argparse
import logging
import logging.handlers
import os
import sys

from PySide6.QtCore import Qt
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication, QMessageBox

from ..library import LibraryService
from ..paths import user_data_dir
from ..settings import SettingsError, SettingsService
from .common import STYLE
from .controller import EngineController

INSTANCE_KEY = "GestureStudio-" + (os.environ.get("USERNAME") or "user")
log = logging.getLogger("gesture_studio")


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


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="studio_app.py", description="Gesture Studio desktop app")
    parser.add_argument("--minimized", action="store_true", help="start hidden in the system tray")
    parser.add_argument("--config", help="settings JSON path")
    parser.add_argument("--data-dir", help="library/media folder")
    args = parser.parse_args(argv)

    QApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication(sys.argv[:1])
    app.setApplicationName("Gesture Studio")
    app.setQuitOnLastWindowClosed(False)  # keeps running in the tray
    app.setStyle("Fusion")
    app.setStyleSheet(STYLE)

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
        QMessageBox.warning(None, "Gesture Studio", f"Los ajustes no son válidos; revisa la página Ajustes.\n\n{exc}")
        from ..settings import AppPreferences

        prefs = AppPreferences()
    try:
        library.load()  # creates the initial library on first run
    except Exception as exc:
        QMessageBox.critical(None, "Gesture Studio", f"No se pudo abrir la biblioteca:\n{exc}")
        return 1

    ctl = EngineController(settings, library)
    from .main_window import MainWindow

    def quit_app():
        log.info("Quitting: stopping engine")
        window.hide()
        window.tray.hide()
        ctl.stop_blocking()
        server.close()
        app.quit()

    window = MainWindow(ctl, quit_app)

    def on_connection():
        sock = server.nextPendingConnection()
        if sock is not None:
            sock.readyRead.connect(lambda: (sock.readAll(), window.show_and_raise()))

    server.newConnection.connect(on_connection)
    app.aboutToQuit.connect(ctl.stop_blocking)

    if not (args.minimized or prefs.startMinimized):
        window.show()
    if prefs.startEngineOnLaunch:
        ctl.start()
    code = app.exec()
    log.info("Gesture Studio closed")
    return code
