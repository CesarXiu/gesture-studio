"""The object QML talks to (context property ``backend``).

Wraps ``EngineController`` and ``LibraryService``: exposes engine status,
library contents and settings as plain lists/maps, and every user action as
a slot. Validation stays in the engine modules; slots return an error text
("" on success) or report it through ``toast``."""

from __future__ import annotations

import copy
import logging
import os
import time

import psutil
from PySide6.QtCore import Property, QObject, QTimer, QUrl, Signal, Slot
from PySide6.QtGui import QDesktopServices

from ..capture import probe_devices
from ..catalog import NEUTRAL_GESTURE
from ..engine import ERROR, RECONNECTING, RUNNING, STARTING, STOPPING
from ..examples import MIN_SAMPLES, ExampleClassifier
from ..library import LibraryError, slugify
from ..paths import LOGO
from ..settings import AppSettings, SettingsError
from . import about, autostart
from .common import run_async
from .obs_monitor import ObsMonitor, should_cover
from .session import CaptureSession
from .store import Store

log = logging.getLogger(__name__)

STATE_TEXT = {STARTING: "Iniciando…", RUNNING: "Activo", RECONNECTING: "Reconectando la cámara…",
              STOPPING: "Deteniendo…", ERROR: "Error"}
ENGINE_SECTIONS = ("input", "output", "detection")
SIDE_TEXT = {"any": "Cualquier mano", "left": "Mano izquierda", "right": "Mano derecha"}
# Generic picture of each built-in gesture, shown while it has no image.
GESTURE_EMOJI = {
    "rockstar": "🤙", "oneFingerUp": "☝️", "fist": "✊", "shhh": "🤫", "muehehe": "👉👈",
    "uwuCat": "🥺👉👈", "handCoverFace": "🤦", "twoHandsOnHead": "🙆", "handStretchedOut": "✋",
    "sideEyeCat": "👀👉", "sideEyeCatFlip": "👈👀",
}


def gesture_emoji(g) -> str:
    d = g.detector
    if d.type == "rule":
        return GESTURE_EMOJI.get(d.rule, "🖐️")
    return "🙌" if d.hands == 2 else "🖐️"


def _err(exc) -> str:
    problems = getattr(exc, "problems", None)
    return "; ".join(problems) if problems else str(exc)


class Backend(QObject):
    statusChanged = Signal()
    libraryChanged = Signal()
    diagnosticsChanged = Signal()
    settingsChanged = Signal()
    camerasChanged = Signal()
    obsChanged = Signal()
    pageChanged = Signal()
    streamerChanged = Signal()
    performanceChanged = Signal()
    toast = Signal(str, str)          # message, kind (info | ok | error)
    showPage = Signal(int)
    quitRequested = Signal()
    windowHidden = Signal()

    def __init__(self, ctl, dev_mode: bool = False):
        super().__init__()
        self.ctl = ctl
        self.svc = ctl.library_service
        self.media_files: dict = {}
        self.probe_previews: dict[int, object] = {}
        self._dev = dev_mode
        self._status: dict = {}
        self._gestures: list = []
        self._images: list = []
        self._profiles: list = []
        self._names: dict[str, str] = {}
        self._active = ""
        self._negatives = 0
        self._diagnostics: list = []
        self._diag_key = None
        self._settings: dict = {}
        self._setup_needed = False
        self._restart_needed = False
        self._cameras: list = []
        self._scanning = False
        self._scan_rev = 0
        self._obs = {"state": "unknown", "message": ""}
        self._page = 0
        self._dark_since = None
        self._media_rev = 0
        self._record_target = None   # gesture id being recorded (existing gesture)
        self._pending_new = None     # (gid, name, hands, side) for the wizard

        self._streamer_covered = False
        self._streamer_status = "Desactivado"
        self._obs_sources = None
        self._obs_connection = None
        self._obs_message = ""
        self._window_handle = 0
        self._obs_monitor = ObsMonitor(self)
        self._obs_monitor.changed.connect(self._on_obs_capture)
        self._streamer_timer = QTimer(self)
        self._streamer_timer.setInterval(250)
        self._streamer_timer.timeout.connect(self._refresh_streamer)
        self._performance = ""
        self._process = psutil.Process()
        self._performance_timer = QTimer(self)
        self._performance_timer.setInterval(1000)
        self._performance_timer.timeout.connect(self._sample_performance)

        self.session = CaptureSession(ctl, lambda gid: self._names.get(gid, gid))
        ctl.status_changed.connect(self._on_status)
        ctl.busy_changed.connect(lambda _b: self._on_status(ctl.status))
        ctl.library_changed.connect(self._reload_library)
        ctl.settings_changed.connect(self._reload_settings)
        ctl.start_failed.connect(lambda msg: self.toast.emit(f"No se pudo iniciar: {msg}", "error"))
        self._reload_settings()
        self._reload_library()
        self._on_status(ctl.status)
        self._store = Store(self)

    # ==== generic properties =====================================================
    def _ro(attr, signal):  # noqa: N805 - read-only property factory
        return Property("QVariant", lambda self: getattr(self, attr), notify=signal)

    status = _ro("_status", statusChanged)
    gestures = _ro("_gestures", libraryChanged)
    images = _ro("_images", libraryChanged)
    profiles = _ro("_profiles", libraryChanged)
    diagnostics = _ro("_diagnostics", diagnosticsChanged)
    settings = _ro("_settings", settingsChanged)
    cameras = _ro("_cameras", camerasChanged)
    obsCheck = _ro("_obs", obsChanged)

    @Property(bool, notify=streamerChanged)
    def streamerCovered(self):
        return self._streamer_covered

    @Property(str, notify=streamerChanged)
    def streamerStatus(self):
        return self._streamer_status

    @Property(str, notify=performanceChanged)
    def performance(self):
        return self._performance

    def attach_window(self, window):
        self._window_handle = int(window.winId())
        for signal in (window.xChanged, window.yChanged, window.widthChanged, window.heightChanged,
                       window.screenChanged, window.visibilityChanged):
            signal.connect(self._refresh_streamer)
        self._refresh_streamer()
        if self._obs_connection is not None:
            self._streamer_timer.start()

    def detach_window(self):
        self._window_handle = 0
        self._streamer_timer.stop()
        self.probe_previews = {}
        self._cameras = []
        self.camerasChanged.emit()
        self.cancelRecording()
        self._refresh_streamer()

    def _configure_desktop_services(self):
        prefs = self._loaded.app
        connection = (prefs.obsPort, prefs.obsPassword) if prefs.streamerMode == "auto" else None
        if connection != self._obs_connection:
            self._obs_connection = connection
            self._obs_sources = None
            self._obs_message = "Conectando con OBS…"
            if connection is None:
                self._obs_monitor.stop()
                self._streamer_timer.stop()
            else:
                self._obs_monitor.start(*connection)
                if self._window_handle:
                    self._streamer_timer.start()
        self._refresh_streamer()
        if prefs.showPerformance and not self._performance_timer.isActive():
            self._process.cpu_percent(None)
            self._sample_performance()
            self._performance_timer.start()
        elif not prefs.showPerformance:
            self._performance_timer.stop()
            if self._performance:
                self._performance = ""
                self.performanceChanged.emit()

    def _on_obs_capture(self, generation, sources, message):
        if generation != self._obs_monitor.generation:
            return
        self._obs_sources = sources
        self._obs_message = message
        self._refresh_streamer()

    def _refresh_streamer(self, *_args):
        mode = self._loaded.app.streamerMode
        covered = mode == "always" or (mode == "auto" and should_cover(self._obs_sources, self._window_handle))
        if mode == "auto":
            status = self._obs_message + (" · Cámara oculta" if covered else " · Vista previa visible")
        else:
            status = "Cámara oculta" if covered else "Desactivado"
        if (covered, status) != (self._streamer_covered, self._streamer_status):
            self._streamer_covered, self._streamer_status = covered, status
            self.streamerChanged.emit()

    def _sample_performance(self):
        try:
            cpu = self._process.cpu_percent(None) / (os.cpu_count() or 1)
            ram = self._process.memory_info().rss / 1_000_000
            text = f"CPU {cpu:.1f}%  ·  RAM {ram:.0f} MB"
        except psutil.Error:
            text = "Rendimiento no disponible"
        if self._performance != text:
            self._performance = text
            self.performanceChanged.emit()

    def stop_desktop_services(self):
        self._obs_monitor.stop()
        self._streamer_timer.stop()
        self._performance_timer.stop()

    @Property(str, notify=libraryChanged)
    def activeProfileId(self):
        return self._active

    @Property(int, notify=libraryChanged)
    def negatives(self):
        return self._negatives

    @Property(int, constant=True)
    def minSamples(self):
        return MIN_SAMPLES

    @Property(bool, notify=settingsChanged)
    def setupNeeded(self):
        return self._setup_needed

    @Property(bool, notify=settingsChanged)
    def restartNeeded(self):
        return self._restart_needed

    @Property(bool, notify=camerasChanged)
    def scanning(self):
        return self._scanning

    @Property(bool, constant=True)
    def devMode(self):
        return self._dev

    @Property(str, constant=True)
    def logoUrl(self):
        return QUrl.fromLocalFile(str(LOGO)).toString()

    @Property("QVariant", constant=True)
    def about(self):
        return {"name": about.APP_NAME, "version": about.VERSION, "tagline": about.TAGLINE,
                "description": about.DESCRIPTION, "credits": about.CREDITS}

    @Property(QObject, constant=True)
    def capture(self):
        return self.session

    @Property(QObject, constant=True)
    def store(self):
        return self._store

    def _get_page(self):
        return self._page

    def _set_page(self, value):
        if value != self._page:
            self._page = value
            self.pageChanged.emit()

    currentPage = Property(int, _get_page, _set_page, notify=pageChanged)

    def media_url(self, image_id: str | None) -> str:
        return f"image://media/{image_id}/{self._media_rev}" if image_id else ""

    # ==== engine status =============================================================
    def _on_status(self, st):
        running = st.state in (STARTING, RUNNING, RECONNECTING)
        busy = self.ctl.busy
        state_text = STATE_TEXT.get(st.state, "Detenido")
        if busy and not running and st.state != ERROR:
            state_text = "Iniciando…"
        gesture = None if st.gesture == NEUTRAL_GESTURE or not running else st.gesture
        match = ""
        if running and st.example_gestures and st.match_gesture:
            match = f"{self._names.get(st.match_gesture, st.match_gesture)} · {st.match_similarity:.0%}"
        problems = []
        if st.state == ERROR and st.error:
            problems.append(st.error)
        if st.camera_error:
            problems.append(st.camera_error)
        if st.library_error:
            problems.append(st.library_error)
        if self._camera_is_dark(st.state == RUNNING):
            problems.append(f"La cámara {st.camera_index} solo envía imagen negra. Puede ser una cámara virtual "
                            "(como OBS Virtual Camera), estar tapada o en uso por otro programa. "
                            "Elige otra en Ajustes → Cámara.")
        self._status = {
            "state": st.state, "stateText": state_text, "running": running, "busy": busy,
            "live": st.state == RUNNING, "error": st.state == ERROR,
            "gestureId": gesture or "", "gesture": self._names.get(gesture, gesture) if gesture else "",
            "imageUrl": self.media_url(st.image_id) if gesture else "",
            "match": match, "exampleGestures": st.example_gestures, "faceTracking": st.face_tracking,
            "profile": st.profile_name or "", "outputDevice": st.output_device or "",
            "camera": "" if st.camera_index is None else f"Cámara {st.camera_index}",
            "cameraSize": f"{st.camera_size[0]}×{st.camera_size[1]}" if st.camera_size else "",
            "fps": (f"{st.capture_fps:.0f} · {st.detection_fps:.0f} · {st.output_fps:.0f}" if running else ""),
            "captureFps": round(st.capture_fps), "detectionFps": round(st.detection_fps),
            "outputFps": round(st.output_fps), "mode": st.output_mode or "",
            "problems": problems,
        }
        self.statusChanged.emit()

    def _camera_is_dark(self, running: bool) -> bool:
        """True when the webcam has delivered only black frames for > 2 s."""
        frame = self.ctl.engine.latest_camera_frame() if running else None
        if frame is None:
            self._dark_since = None
            return False
        if float(frame[::16, ::16].max()) >= 12:
            self._dark_since = None
            return False
        now = time.monotonic()
        if self._dark_since is None:
            self._dark_since = now
        return now - self._dark_since > 2.0

    @Slot()
    def toggleEngine(self):
        if self.ctl.running:
            self.ctl.stop()
        else:
            self.ctl.start()

    @Slot()
    def startEngine(self):
        self.ctl.start()

    @Slot()
    def stopEngine(self):
        self.ctl.stop()

    # ==== library ========================================================================
    def _reload_library(self):
        try:
            lib = self.ctl.load_library()
        except Exception as exc:
            self.toast.emit(f"La biblioteca no es válida: {exc}", "error")
            return
        self._media_rev += 1
        media = self.svc.media_dir
        self.media_files = {img.id: media / img.file for img in lib.images}
        self._names = {g.id: g.name for g in lib.gestures}
        self._active = lib.activeProfileId or ""
        active = lib.profile(lib.activeProfileId) if lib.activeProfileId else None
        img_names = {i.id: i.name for i in lib.images}

        gestures = []
        for g in lib.gestures:
            d = g.detector
            examples = d.type == "examples"
            iid = active.bindings.get(g.id) if active else None
            n = len(lib.samples_of(g.id)) if examples else 0
            if examples:
                kind = "Dos manos" if d.hands == 2 else SIDE_TEXT.get(d.handedness, "Una mano")
            else:
                kind = "Incluido"
            gestures.append({
                "id": g.id, "name": g.name, "enabled": g.enabled, "custom": examples,
                "kind": kind, "hands": d.hands or 1, "handedness": d.handedness,
                "sensitivity": float(d.sensitivity or 1.0), "samples": n,
                "needsSamples": examples and n < MIN_SAMPLES,
                "imageId": iid or "", "imageName": img_names.get(iid, "") if iid else "",
                "imageUrl": self.media_url(iid), "emoji": gesture_emoji(g),
            })
        gnames = self._names
        pnames = {p.id: p.name for p in lib.profiles}
        images = []
        for img in lib.images:
            uses = []
            for ref in lib.image_references(img.id):
                pid, what = ref.split(": ", 1)
                target = "imagen neutral" if what == "neutral" else gnames.get(what, what)
                uses.append(f"{pnames.get(pid, pid)} → {target}")
            images.append({"id": img.id, "name": img.name, "video": img.is_video,
                           "url": self.media_url(img.id), "uses": uses})
        profiles = []
        for p in lib.profiles:
            rows = [{"gestureId": g.id, "gesture": g.name, "enabled": g.enabled,
                     "imageId": p.bindings.get(g.id, ""), "imageName": img_names.get(p.bindings.get(g.id), ""),
                     "imageUrl": self.media_url(p.bindings.get(g.id)), "emoji": gesture_emoji(g)}
                    for g in lib.gestures]
            profiles.append({"id": p.id, "name": p.name, "active": p.id == lib.activeProfileId,
                             "neutralImageId": p.neutralImageId or "",
                             "neutralUrl": self.media_url(p.neutralImageId),
                             "assigned": sum(1 for r in rows if r["imageId"]), "rows": rows,
                             "packId": (p.pack or {}).get("id", ""), "packVersion": (p.pack or {}).get("version", "")})
        self._gestures, self._images, self._profiles = gestures, images, profiles
        self._negatives = len(lib.samples_of(NEUTRAL_GESTURE))
        self.libraryChanged.emit()
        self._on_status(self.ctl.status)
        self._update_diagnostics(lib)

    def _update_diagnostics(self, lib):
        key = (tuple((g.id, g.name, g.enabled, g.detector.sensitivity) for g in lib.gestures), len(lib.samples))
        if key == self._diag_key:
            return
        self._diag_key = key
        names = dict(self._names)

        def compute():
            if not any(g.detector.type == "examples" for g in lib.gestures):
                return []
            clf = ExampleClassifier.from_library(lib)
            out = []
            loo = clf.leave_one_out() if sum(len(m.samples) for m in clf.models) <= 600 else {}
            for m in clf.models:
                ok, wrong, rej = loo.get(m.id, (0, 0, 0))
                total = ok + wrong + rej
                if total:
                    rate = ok / total
                    out.append({"level": "ok" if rate >= 0.9 else "warn", "gestureId": m.id,
                                "text": f"«{names.get(m.id, m.id)}» se reconoce el {rate:.0%} de las veces"})
            for a, b, frac in clf.collisions():
                if frac >= 0.2:
                    out.append({"level": "warn", "gestureId": a,
                                "text": f"«{names.get(a, a)}» se parece a «{names.get(b, b)}» ({frac:.0%}). "
                                        "Grábalos más distintos o baja la sensibilidad."})
            return out

        def done(result, err):
            if err is None:
                self._diagnostics = result
                self.diagnosticsChanged.emit()

        run_async(compute, done)

    def _apply(self, fn, *args, ok_text: str | None = None) -> str:
        """Run a LibraryService mutation; report errors; refresh views."""
        try:
            fn(*args)
        except (LibraryError, SettingsError, ValueError, KeyError) as exc:
            msg = _err(exc)
            self.toast.emit(msg, "error")
            return msg
        self.ctl.notify_library_changed()
        if ok_text:
            self.toast.emit(ok_text, "ok")
        return ""

    def _lib(self):
        return self.ctl.load_library()

    def _unique(self, base: str, taken) -> str:
        base = slugify(base) or "item"
        uid, n = base, 2
        while uid in taken:
            uid, n = f"{base}-{n}", n + 1
        return uid

    # -- profiles
    @Slot(str, result=str)
    def switchProfile(self, pid):
        try:
            self.ctl.switch_profile(pid)
        except Exception as exc:
            self.toast.emit(f"No se pudo activar el perfil: {_err(exc)}", "error")
            return _err(exc)
        return ""

    @Slot(str, str, result=str)
    def createProfile(self, name, copy_from):
        name = name.strip()
        if not name:
            return "Escribe un nombre."
        pid = self._unique(name, {p.id for p in self._lib().profiles})
        err = self._apply(self.svc.create_profile, pid, name, copy_from or None, ok_text=f"Perfil «{name}» creado")
        return err

    @Slot(str, result=str)
    def createAndActivateProfile(self, name):
        """Inicio's "+": new profile copied from the active one, then active."""
        name = name.strip()
        if not name:
            return "Escribe un nombre."
        pid = self._unique(name, {p.id for p in self._lib().profiles})
        try:
            self.svc.create_profile(pid, name, copy_from=self._active or None)
        except LibraryError as exc:
            return _err(exc)
        self.ctl.notify_library_changed()
        err = self.switchProfile(pid)
        if not err:
            self.toast.emit(f"Perfil «{name}» creado y activado", "ok")
        return err

    @Slot(str, str, result=str)
    def renameProfile(self, pid, name):
        if not name.strip():
            return "Escribe un nombre."
        return self._apply(self.svc.rename_profile, pid, name.strip())

    @Slot(str, result=str)
    def deleteProfile(self, pid):
        return self._apply(self.svc.delete_profile, pid, ok_text="Perfil eliminado")

    @Slot(str, str, str, result=str)
    def bindImage(self, pid, gid, iid):
        pid = pid or self._active
        if not pid:
            return self._no_profile()
        if iid:
            return self._apply(self.svc.bind, pid, gid, iid)
        if gid in self._lib().profile(pid).bindings:
            return self._apply(self.svc.unbind, pid, gid)
        return ""

    def _no_profile(self) -> str:
        msg = "Primero instala un paquete o crea un perfil."
        self.toast.emit(msg, "error")
        return msg

    @Slot(str, str, result=str)
    def setNeutral(self, pid, iid):
        if not (pid or self._active):
            return self._no_profile()
        return self._apply(self.svc.set_neutral, pid or self._active, iid or None)

    # -- gestures
    @Slot(str, bool)
    def setGestureEnabled(self, gid, on):
        self._apply(self.svc.set_gesture_enabled, gid, on)

    @Slot(str, str, result=str)
    def renameGesture(self, gid, name):
        if not name.strip():
            return "Escribe un nombre."
        return self._apply(self.svc.rename_gesture, gid, name.strip())

    @Slot(str, result=str)
    def deleteGesture(self, gid):
        return self._apply(self.svc.delete_gesture, gid, ok_text="Gesto eliminado")

    @Slot(str, float)
    def setSensitivity(self, gid, value):
        self._apply(self.svc.set_sensitivity, gid, round(float(value), 2))

    @Slot(str)
    def clearSamples(self, gid):
        self._apply(self.svc.clear_samples, gid)

    # -- images
    @Slot("QVariant", result=str)
    def addImages(self, urls) -> str:
        """Copy files into the library. Returns the id of the last image added."""
        last, errors = "", []
        for u in list(urls or []):
            path = QUrl(u).toLocalFile() if isinstance(u, str) and u.startswith("file:") else (
                u.toLocalFile() if isinstance(u, QUrl) else str(u))
            try:
                last = self.svc.add_image(path).id
            except LibraryError as exc:
                errors.append(_err(exc))
        if last:
            self.ctl.notify_library_changed()
            n = len(list(urls)) - len(errors)
            self.toast.emit(f"{n} imagen(es) añadida(s)", "ok")
        if errors:
            self.toast.emit("\n".join(errors), "error")
        return last

    @Slot(str, str, result=str)
    def renameImage(self, iid, name):
        if not name.strip():
            return "Escribe un nombre."
        return self._apply(self.svc.rename_image, iid, name.strip())

    @Slot(str, result=str)
    def removeImage(self, iid):
        return self._apply(self.svc.remove_image, iid, True, ok_text="Imagen eliminada")

    @Slot()
    def openDataFolder(self):
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.svc.data_dir)))

    # ==== streamer tools (Inicio) ===========================================================
    @Slot()
    def restartEngine(self):
        """Reopen webcam and virtual camera (e.g. if the image froze)."""
        if self.ctl.busy:
            return
        if self.ctl.running:
            self.toast.emit("Reiniciando la cámara y la salida a OBS…", "info")
            self.ctl.restart()
        else:
            self.ctl.start()

    # ==== recording ======================================================================
    @Slot(str, result=str)
    def beginRecording(self, gid) -> str:
        """Record more samples for ``gid`` (or negatives for "default").
        Returns the instructions to show."""
        self._record_target = gid
        if gid == NEUTRAL_GESTURE:
            self.session.begin(gid, None, "any", 20)
            return ("Pon las manos como las tienes normalmente: relajadas, en el teclado, en la cara… "
                    "Son poses que NO deben activar ningún gesto.")
        g = self._lib().gesture(gid)
        self.session.begin(gid, g.detector.hands, g.detector.handedness, 20)
        hands = "las dos manos" if g.detector.hands == 2 else "una mano"
        return f"Haz «{g.name}» con {hands}. Mantén la pose y muévela un poco entre capturas."

    @Slot(result=str)
    def saveRecording(self) -> str:
        self.session.stop()
        samples = self.session.samples
        if not samples or not self._record_target:
            return ""
        return self._apply(self.svc.add_samples, self._record_target, samples,
                           ok_text=f"{len(samples)} ejemplos guardados")

    @Slot()
    def cancelRecording(self):
        self.session.clear()
        self._record_target = None
        self._pending_new = None

    @Slot(str, result=str)
    def checkGestureName(self, name) -> str:
        name = name.strip()
        if not name:
            return "Ponle un nombre a tu gesto."
        gid = slugify(name)
        if not gid or gid == NEUTRAL_GESTURE:
            return "Ese nombre no se puede usar."
        if any(g.id == gid for g in self._lib().gestures):
            return "Ya tienes un gesto con ese nombre."
        return ""

    @Slot(str, int, str, result=str)
    def beginNewGesture(self, name, hands, side) -> str:
        err = self.checkGestureName(name)
        if err:
            return err
        gid = slugify(name.strip())
        side = "any" if hands == 2 else (side or "any")
        self._pending_new = (gid, name.strip(), 2 if hands == 2 else 1, side)
        self.session.begin(gid, self._pending_new[2], side, 20)
        return ""

    @Slot(result=str)
    def saveNewGesture(self) -> str:
        """Create the gesture with the captured samples. Returns its id ("" on error)."""
        self.session.stop()
        if not self._pending_new:
            return ""
        samples = self.session.samples
        gid, name, hands, side = self._pending_new
        if len(samples) < MIN_SAMPLES:
            self.toast.emit(f"Hacen falta al menos {MIN_SAMPLES} ejemplos.", "error")
            return ""
        try:
            self.svc.create_gesture(gid, name, hands=hands, handedness=side)
            self.svc.add_samples(gid, samples)
        except LibraryError as exc:
            self.toast.emit(_err(exc), "error")
            return ""
        self._pending_new = None
        self.ctl.notify_library_changed()
        return gid

    # ==== settings =======================================================================
    def _reload_settings(self):
        try:
            s = self.ctl.load_settings()
        except SettingsError as exc:
            self.toast.emit(f"Ajustes no válidos, se usan los de fábrica: {_err(exc)}", "error")
            s = AppSettings()
        self._loaded = s
        data = s.to_dict()
        data["app"]["launchAtLogin"] = autostart.is_enabled()  # registry is the source of truth
        self._settings = data
        self._setup_needed = not s.app.setupDone
        self._configure_desktop_services()
        self.settingsChanged.emit()

    def _save(self, data: dict) -> str:
        try:
            new = AppSettings.from_dict(data)
            self.ctl.settings_service.save(new)
        except SettingsError as exc:
            msg = _err(exc)
            self.toast.emit(f"Valor no válido: {msg}", "error")
            return msg
        old = self._loaded
        if self.ctl.running and any(getattr(new, s) != getattr(old, s) for s in ENGINE_SECTIONS):
            self._restart_needed = True
        if new.app.launchAtLogin != autostart.is_enabled():
            try:
                autostart.set_enabled(new.app.launchAtLogin)
            except OSError as exc:
                self.toast.emit(f"No se pudo cambiar el inicio con Windows: {exc}", "error")
        self._reload_settings()
        return ""

    @Slot(str, str, "QVariant", result=str)
    def setSetting(self, section, key, value) -> str:
        data = copy.deepcopy(self._loaded.to_dict())
        if section not in data or key not in data[section]:
            return f"Ajuste desconocido {section}.{key}"
        current = data[section][key]
        if isinstance(current, bool):
            value = bool(value)
        elif isinstance(current, int) and isinstance(value, float) and value.is_integer():
            value = int(value)
        data[section][key] = value
        return self._save(data)

    @Slot(str, int, int, result=str)
    def setSize(self, section, width, height) -> str:
        data = copy.deepcopy(self._loaded.to_dict())
        data[section].update(width=int(width), height=int(height))
        return self._save(data)

    @Slot()
    def applyRestart(self):
        self._restart_needed = False
        self.settingsChanged.emit()
        self.ctl.restart()

    @Slot()
    def resetSettings(self):
        data = AppSettings().to_dict()
        keep = self._loaded
        data["input"]["deviceIndex"] = keep.input.deviceIndex
        data["app"] = keep.to_dict()["app"]
        if not self._save(data):
            self.toast.emit("Ajustes avanzados restablecidos", "ok")

    # -- cameras
    @Slot()
    def scanCameras(self):
        if self._scanning:
            return
        self._scanning = True
        self.camerasChanged.emit()
        was_running = self.ctl.running
        cfg = self._loaded.input

        def scan():
            def done(devices, err):
                self._scanning = False
                self._scan_rev += 1
                cams = []
                previews = {}
                for d in devices or []:
                    if not d.opened:
                        continue
                    usable = d.frame_ok and not d.black
                    if not d.frame_ok:
                        note = "No entrega imagen"
                    elif d.black:
                        note = "Imagen negra · puede ser una cámara virtual"
                    else:
                        note = f"{d.width}×{d.height}"
                    if d.preview is not None:
                        previews[d.index] = d.preview
                    cams.append({"index": d.index, "name": f"Cámara {d.index}", "note": note, "usable": usable,
                                 "preview": f"image://probe/{d.index}/{self._scan_rev}" if d.preview is not None else ""})
                self.probe_previews = previews if self._window_handle else {}
                self._cameras = cams if self._window_handle else []
                self.camerasChanged.emit()
                if err is not None:
                    self.toast.emit(f"Error al buscar cámaras: {err}", "error")
                if was_running:
                    self.ctl.start()

            run_async(probe_devices, done, cfg, 6)

        if was_running:
            self.ctl.stop(on_stopped=scan)
        else:
            scan()

    @Property(int, notify=camerasChanged)
    def suggestedCamera(self):
        current = self._loaded.input.deviceIndex
        usable = [c["index"] for c in self._cameras if c["usable"]]
        if current in usable:
            return current
        return usable[0] if usable else -1

    @Slot(int)
    def chooseCamera(self, index):
        if index == self._loaded.input.deviceIndex:
            return
        if not self.setSetting("input", "deviceIndex", int(index)) and self.ctl.running:
            self._restart_needed = False
            self.ctl.restart()
            self.settingsChanged.emit()

    # -- OBS virtual camera
    @Slot()
    def checkObs(self):
        st = self.ctl.status
        if self.ctl.running and st.output_device:
            self._obs = {"state": "ok", "message": f"Conectado: {st.output_device}"}
            self.obsChanged.emit()
            return
        self._obs = {"state": "checking", "message": "Comprobando…"}
        self.obsChanged.emit()
        out = self._loaded.output

        def probe():
            import pyvirtualcam
            cam = pyvirtualcam.Camera(width=640, height=360, fps=30, backend=out.backend, device=out.device)
            name = cam.device
            cam.close()
            return name

        def done(name, err):
            if err is None:
                self._obs = {"state": "ok", "message": f"¡Listo! Gesture Studio puede usar «{name}»."}
            else:
                text = str(err).lower()
                if "in use" in text or "busy" in text or "already" in text:
                    msg = ("OBS está usando su propia cámara virtual. En OBS pulsa «Detener cámara virtual» "
                           "y vuelve a probar.")
                else:
                    msg = ("No encuentro la cámara virtual de OBS. Instala OBS Studio (28 o superior), "
                           "ábrelo una vez y vuelve a probar.")
                self._obs = {"state": "error", "message": msg}
            self.obsChanged.emit()

        run_async(probe, done)

    # -- first-run assistant
    @Slot(int, bool, bool)
    def finishSetup(self, camera, launch_at_login, start_on_launch):
        data = copy.deepcopy(self._loaded.to_dict())
        if camera >= 0:
            data["input"]["deviceIndex"] = int(camera)
        data["app"].update(setupDone=True, launchAtLogin=bool(launch_at_login),
                           startEngineOnLaunch=bool(start_on_launch))
        if not self._save(data):
            self._restart_needed = False
            self.settingsChanged.emit()
            if self.ctl.running:
                self.ctl.restart()
            else:
                self.ctl.start()
            self.showPage.emit(0)

    @Slot()
    def runSetupAgain(self):
        self._setup_needed = True
        self.settingsChanged.emit()

    @Slot()
    def skipSetup(self):
        self.setSetting("app", "setupDone", True)

    # ==== window =========================================================================
    @Slot(result=bool)
    def closeToTray(self) -> bool:
        """Called by the window when it is closed: True = hide to the tray."""
        hide = bool(self._loaded.app.closeToTray) and getattr(self, "tray_available", True)
        if hide:
            self.windowHidden.emit()
        return hide

    @Slot()
    def quit(self):
        QTimer.singleShot(0, self.quitRequested.emit)

    @Slot(str)
    def openUrl(self, url):
        QDesktopServices.openUrl(QUrl(url))
