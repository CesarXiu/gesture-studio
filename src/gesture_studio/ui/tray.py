"""System tray icon: state colour, start/stop, active profile, quit."""

from __future__ import annotations

from PySide6.QtGui import QAction, QActionGroup, QGuiApplication
from PySide6.QtWidgets import QMenu, QSystemTrayIcon

from ..engine import ERROR, RECONNECTING, RUNNING, STARTING
from .common import ERROR_COLOR, MUTED, OK_COLOR, WARN_COLOR, status_icon

STATE_COLOR = {RUNNING: OK_COLOR, RECONNECTING: WARN_COLOR, STARTING: WARN_COLOR, ERROR: ERROR_COLOR}
STATE_LABEL = {RUNNING: "Activo", RECONNECTING: "Reconectando la cámara", STARTING: "Iniciando", ERROR: "Error"}


class Tray:
    def __init__(self, ctl, show_window, quit_app, is_window_visible, backend=None):
        self.ctl = ctl
        self.backend = backend
        self._show = show_window
        self._visible = is_window_visible
        self._hint_shown = False
        self._last_state = None
        self._base_tooltip = "Gesture Studio"
        self.available = QSystemTrayIcon.isSystemTrayAvailable()

        self.icon = QSystemTrayIcon(status_icon(MUTED))
        self.icon.setToolTip("Gesture Studio")
        self.icon.activated.connect(self._activated)
        self.menu = QMenu()
        self.act_show = QAction("Abrir Gesture Studio")
        self.act_show.triggered.connect(show_window)
        self.act_toggle = QAction("Iniciar")
        self.act_toggle.triggered.connect(lambda: ctl.stop() if ctl.running else ctl.start())
        self.profile_menu = QMenu("Perfil activo")
        self.act_performance = QAction("Rendimiento", self.menu)
        self.act_performance.setEnabled(False)
        self.act_performance.setVisible(False)
        self.act_quit = QAction("Salir (libera la cámara)")
        self.act_quit.triggered.connect(quit_app)
        self.menu.addAction(self.act_show)
        self.menu.addAction(self.act_toggle)
        self.menu.addMenu(self.profile_menu)
        self.menu.addAction(self.act_performance)
        self.menu.addSeparator()
        self.menu.addAction(self.act_quit)
        self.icon.setContextMenu(self.menu)
        self.menu.aboutToShow.connect(self._refresh_performance_action)
        self.icon.show()

        ctl.status_changed.connect(self._on_status)
        ctl.busy_changed.connect(lambda _b: self._on_status(ctl.status))
        ctl.library_changed.connect(self._rebuild_profiles)
        if backend is not None:
            backend.performanceChanged.connect(self._update_performance)
        self._rebuild_profiles()
        self._on_status(ctl.status)

    def hide(self):
        self.icon.hide()

    def _activated(self, reason):
        if reason in (QSystemTrayIcon.ActivationReason.Trigger, QSystemTrayIcon.ActivationReason.DoubleClick):
            self._show()

    def hint_hidden(self):
        """First time the window hides: explain where the app went."""
        if self._hint_shown:
            return
        self._hint_shown = True
        state = "sigue enviando imagen a OBS" if self.ctl.running else "sigue disponible"
        self.icon.showMessage("Gesture Studio", f"La aplicación {state} aquí, junto al reloj. "
                              "Usa «Salir» en su menú para cerrarla.", status_icon(OK_COLOR), 4000)

    def _on_status(self, st):
        running = st.state in (RUNNING, RECONNECTING, STARTING)
        self.act_toggle.setText("Detener" if running else "Iniciar")
        self.act_toggle.setEnabled(not self.ctl.busy)
        if st.state != self._last_state:
            self._last_state = st.state
            icon = status_icon(STATE_COLOR.get(st.state, MUTED))
            self.icon.setIcon(icon)
            QGuiApplication.setWindowIcon(icon)
            if st.state == ERROR and st.error and not self._visible():
                self.icon.showMessage("Gesture Studio: error", st.error[:200], QSystemTrayIcon.MessageIcon.Warning)
        label = STATE_LABEL.get(st.state, "Detenido")
        profile = st.profile_name or ""
        self._base_tooltip = f"Gesture Studio · {label}" + (f" · {profile}" if running and profile else "")
        self._update_performance()

    def _update_performance(self):
        performance = self.backend.performance if self.backend is not None else ""
        self.icon.setToolTip(self._base_tooltip + (f"\n{performance}" if performance else ""))

    def _refresh_performance_action(self):
        performance = self.backend.performance if self.backend is not None else ""
        self.act_performance.setVisible(bool(performance))
        if performance:
            self.act_performance.setText(performance)

    def _rebuild_profiles(self):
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
            self.icon.showMessage("Gesture Studio", f"No se pudo activar el perfil: {exc}",
                                  QSystemTrayIcon.MessageIcon.Warning)
