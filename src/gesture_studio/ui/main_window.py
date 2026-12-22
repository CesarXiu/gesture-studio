"""Main window (sidebar navigation) and system tray."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QActionGroup
from PySide6.QtWidgets import (
    QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QMainWindow, QMenu, QStackedWidget, QSystemTrayIcon,
    QVBoxLayout, QWidget,
)

from ..engine import ERROR, RECONNECTING, RUNNING, STARTING
from .common import ERROR_COLOR, MUTED, OK_COLOR, WARN_COLOR, status_icon
from .dashboard import DashboardPage
from .gestures import GesturesPage
from .images import ImagesPage
from .profiles import ProfilesPage
from .settings_page import SettingsPage

PAGES = (("Panel", DashboardPage), ("Gestos", GesturesPage), ("Imágenes", ImagesPage),
         ("Perfiles", ProfilesPage), ("Ajustes", SettingsPage))


class MainWindow(QMainWindow):
    def __init__(self, ctl, quit_callback):
        super().__init__()
        self.ctl = ctl
        self._quit = quit_callback
        self._tray_hint_shown = False
        self.setWindowTitle("Gesture Studio")
        self.resize(1240, 800)
        self.setMinimumSize(980, 640)

        central = QWidget()
        lay = QHBoxLayout(central)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        side = QWidget()
        side.setObjectName("sidebar")
        side.setFixedWidth(210)
        sl = QVBoxLayout(side)
        sl.setContentsMargins(0, 0, 0, 12)
        brand = QLabel("Gesture Studio")
        brand.setObjectName("brand")
        sl.addWidget(brand)
        self.nav = QListWidget()
        self.nav.setObjectName("nav")
        sl.addWidget(self.nav, 1)
        self.side_status = QLabel("")
        self.side_status.setObjectName("caption")
        self.side_status.setContentsMargins(18, 0, 12, 0)
        self.side_status.setWordWrap(True)
        sl.addWidget(self.side_status)
        lay.addWidget(side)

        self.stack = QStackedWidget()
        lay.addWidget(self.stack, 1)
        self.pages = {}
        for name, cls in PAGES:
            page = cls(ctl)
            self.pages[name] = page
            self.stack.addWidget(page)
            QListWidgetItem(name, self.nav)
        self.nav.currentRowChanged.connect(self.stack.setCurrentIndex)
        self.nav.setCurrentRow(0)
        self.setCentralWidget(central)

        # -- tray
        self.tray = QSystemTrayIcon(status_icon(MUTED), self)
        self.tray.setToolTip("Gesture Studio")
        self.tray.activated.connect(self._tray_activated)
        self.tray_menu = QMenu()
        self.act_show = QAction("Abrir Gesture Studio", self)
        self.act_show.triggered.connect(self.show_and_raise)
        self.act_toggle = QAction("Iniciar", self)
        self.act_toggle.triggered.connect(lambda: ctl.stop() if ctl.running else ctl.start())
        self.profile_menu = QMenu("Perfil activo")
        self.act_quit = QAction("Salir (libera la webcam)", self)
        self.act_quit.triggered.connect(self._quit)
        self.tray_menu.addAction(self.act_show)
        self.tray_menu.addAction(self.act_toggle)
        self.tray_menu.addMenu(self.profile_menu)
        self.tray_menu.addSeparator()
        self.tray_menu.addAction(self.act_quit)
        self.tray.setContextMenu(self.tray_menu)
        self.tray.show()

        self._last_state = None
        ctl.status_changed.connect(self._on_status)
        ctl.busy_changed.connect(lambda _b: self._on_status(ctl.status))
        ctl.start_failed.connect(self._start_failed)
        ctl.library_changed.connect(self._rebuild_profile_menu)
        self._rebuild_profile_menu()
        self._on_status(ctl.status)
        self.setWindowIcon(status_icon(MUTED))

    # ---- window / tray behaviour ----------------------------------------------------
    def show_and_raise(self):
        self.show()
        self.setWindowState(self.windowState() & ~Qt.WindowState.WindowMinimized)
        self.raise_()
        self.activateWindow()

    def _tray_activated(self, reason):
        if reason in (QSystemTrayIcon.ActivationReason.Trigger, QSystemTrayIcon.ActivationReason.DoubleClick):
            if self.isVisible() and not self.isMinimized():
                self.hide()
            else:
                self.show_and_raise()

    def closeEvent(self, event):
        try:
            close_to_tray = self.ctl.load_settings().app.closeToTray
        except Exception:
            close_to_tray = True
        if close_to_tray and QSystemTrayIcon.isSystemTrayAvailable():
            event.ignore()
            self.hide()
            if not self._tray_hint_shown:
                self._tray_hint_shown = True
                state = "sigue enviando imagen a OBS" if self.ctl.running else "sigue disponible"
                self.tray.showMessage("Gesture Studio", f"La aplicación {state} desde la bandeja del sistema. "
                                      "Usa «Salir» en su menú para cerrarla.", status_icon(OK_COLOR), 4000)
        else:
            event.ignore()
            self._quit()

    # ---- status ---------------------------------------------------------------------------
    def _on_status(self, st):
        running = st.state in (RUNNING, RECONNECTING, STARTING)
        self.act_toggle.setText("Detener" if running else "Iniciar")
        self.act_toggle.setEnabled(not self.ctl.busy)
        color = {RUNNING: OK_COLOR, RECONNECTING: WARN_COLOR, STARTING: WARN_COLOR, ERROR: ERROR_COLOR}.get(
            st.state, MUTED)
        if st.state != self._last_state:
            self._last_state = st.state
            icon = status_icon(color)
            self.tray.setIcon(icon)
            self.setWindowIcon(icon)
            if st.state == ERROR and st.error and not self.isVisible():
                self.tray.showMessage("Gesture Studio: error", st.error[:200], QSystemTrayIcon.MessageIcon.Warning)
        label = {RUNNING: "Activo", RECONNECTING: "Reconectando webcam", STARTING: "Iniciando",
                 ERROR: "Error"}.get(st.state, "Detenido")
        profile = st.profile_name or ""
        self.tray.setToolTip(f"Gesture Studio · {label}" + (f" · {profile}" if running and profile else ""))
        self.side_status.setText(f"<span style='color:{color}'>●</span> {label}"
                                 + (f"<br>Perfil: {profile}" if running and profile else ""))

    def _start_failed(self, message):
        """Bring the window up on the Panel, where the error banner explains it."""
        self.nav.setCurrentRow(0)
        self.show_and_raise()

    def _rebuild_profile_menu(self):
        self.profile_menu.clear()
        try:
            lib = self.ctl.load_library()
        except Exception:
            return
        group = QActionGroup(self.profile_menu)
        for p in lib.profiles:
            act = QAction(p.name, self.profile_menu, checkable=True)
            act.setChecked(p.id == lib.activeProfileId)
            act.triggered.connect(lambda _c=False, pid=p.id: self._switch(pid))
            group.addAction(act)
            self.profile_menu.addAction(act)

    def _switch(self, pid):
        try:
            self.ctl.switch_profile(pid)
        except Exception as exc:
            self.tray.showMessage("Gesture Studio", f"No se pudo activar el perfil: {exc}",
                                  QSystemTrayIcon.MessageIcon.Warning)
