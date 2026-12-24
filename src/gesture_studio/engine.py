"""Headless engine: one session owns the webcam, the trackers and the
virtual camera.

Threads per session:
  capture   reads the webcam, keeps only the latest frame (CameraWorker)
  detect    runs MediaPipe + rules + stabilization at ``detection.fps``
  publish   renders and sends frames at ``output.fps``, repeating the last
            content when detection is slower or the webcam is lost
  profile   watches ``library.json`` and hot-swaps the active profile
            (gesture -> image bindings) without restarting the outputs

``Engine`` is the contract the console tool uses today and the desktop UI /
tray will use later: ``start(settings, library)``, ``switch_profile(id)``,
``stop()``, ``status()``.
"""

from __future__ import annotations

import logging
import threading
import time
from dataclasses import dataclass, field

from .capture import CameraWorker, CaptureError, open_camera
from .catalog import FACE_RULES, NEUTRAL_GESTURE
from .output import OutputError, PreviewWindowOutput, VideoOutput, create_output
from .recognition import Recognizer
from .examples import ExampleClassifier
from .library import LibraryError, LibraryService, ResolvedProfile
from .rendering import ContentCache, ContentError, Renderer
from .settings import AppSettings
from .tracking import MediaPipeTracker, TrackingError

log = logging.getLogger(__name__)

STOPPED, STARTING, RUNNING, RECONNECTING, STOPPING, ERROR = (
    "stopped", "starting", "running", "reconnecting", "stopping", "error",
)

# errors raised by ``start`` that have a user-facing explanation
StartError = (CaptureError, TrackingError, ContentError, OutputError, LibraryError)

PROFILE_POLL_S = 1.0


def _media_size(settings: "AppSettings | None") -> tuple[int, int] | None:
    """Largest size media is ever drawn at: the output frame."""
    return None if settings is None else (settings.output.width, settings.output.height)


def _needs_face(settings: AppSettings, profile: ResolvedProfile) -> bool:
    """The face model is needed by the webcam overlay layout (the meme goes
    on the side opposite to the head) and by face rules whose gesture has an
    image in this profile; an unbound gesture would show the neutral image
    anyway, so detecting it is not worth a second model."""
    if settings.detection.face == "on" or settings.output.mode == "webcam_overlay":
        return True
    return any(gid in profile.bindings
               for rule, gid in profile.rule_to_gesture.items() if rule in FACE_RULES)


@dataclass
class EngineStatus:
    state: str = STOPPED
    gesture: str = NEUTRAL_GESTURE
    raw_gesture: str = NEUTRAL_GESTURE
    profile_id: str | None = None
    profile_name: str | None = None
    image_id: str | None = None
    match_gesture: str | None = None     # closest example gesture
    match_similarity: float = 0.0
    match_reason: str | None = None
    example_gestures: int = 0
    camera_index: int | None = None
    camera_size: tuple[int, int] | None = None
    camera_connected: bool = False
    camera_error: str | None = None
    output_backend: str | None = None
    output_device: str | None = None
    output_mode: str | None = None
    capture_fps: float = 0.0
    detection_fps: float = 0.0
    output_fps: float = 0.0
    error: str | None = None
    library_error: str | None = None
    face_tracking: bool = False          # face model loaded (only when needed)
    warnings: list[str] = field(default_factory=list)


class _Rate:
    """Frames-per-second over a sliding interval."""

    def __init__(self):
        self.count = 0
        self._last_count = 0
        self._last_t = time.monotonic()
        self.value = 0.0

    def sample(self) -> float:
        now = time.monotonic()
        dt = now - self._last_t
        if dt >= 1.0:
            self.value = (self.count - self._last_count) / dt
            self._last_count, self._last_t = self.count, now
        return self.value


class Engine:
    def __init__(self):
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._threads: list[threading.Thread] = []
        self._status = EngineStatus()
        self._settings: AppSettings | None = None
        self._camera: CameraWorker | None = None
        self._tracker: MediaPipeTracker | None = None
        self._library_service: LibraryService | None = None
        self._profile: ResolvedProfile | None = None
        self._content: ContentCache | None = None          # owned by the publisher
        self._pending_content: ContentCache | None = None  # handed over by the watcher
        self._swap_lock = threading.Lock()
        self._reload_lock = threading.Lock()
        self._library_mtime = None
        self._classifier = ExampleClassifier.empty()
        self._output: VideoOutput | None = None
        self._recognition = None  # latest Recognition, read by the publisher
        self._last_output = None  # latest frame sent to the output (previews)
        self._detect_rate = _Rate()
        self._output_rate = _Rate()
        self._capture_rate = _Rate()

    # ---- public contract ---------------------------------------------------
    def start(self, settings: AppSettings, library: LibraryService | None = None) -> EngineStatus:
        """Open every device and start the session threads. Raises one of
        ``StartError`` (with a readable message) if something is missing;
        in that case everything opened so far is released."""
        settings.validate()
        with self._lock:
            if self._status.state not in (STOPPED, ERROR):
                raise RuntimeError(f"Engine already {self._status.state}")
            self._status = EngineStatus(state=STARTING, output_mode=settings.output.mode)
        self._settings = settings
        self._library_service = library or LibraryService()
        self._stop.clear()
        self._recognition = None
        self._pending_content = None
        try:
            log.info("Loading library %s...", self._library_service.path)
            self._library_mtime = self._library_service.mtime()
            lib = self._library_service.load()
            self._library_mtime = self._library_service.mtime()
            self._profile = self._library_service.resolve(lib)
            self._classifier = ExampleClassifier.from_library(lib)
            self._content = ContentCache(self._profile, _media_size(settings))
            if self._profile.id:
                log.info("Active profile: %s (%s)", self._profile.id, self._profile.name)
            else:
                log.info("No profile yet: publishing the background only")
            log.info("Loading MediaPipe models...")
            face = _needs_face(settings, self._profile)
            self._tracker = MediaPipeTracker(face=face, max_width=settings.detection.maxWidth)
            self._status.face_tracking = face
            log.info("Face model %s", "loaded" if face else "not needed by this profile")
            log.info("Opening webcam index %d (%s)...", settings.input.deviceIndex, settings.input.backend)
            cap = open_camera(settings.input)
            self._camera = CameraWorker(settings.input, cap)
            log.info("Starting output '%s'...", settings.output.backend)
            self._output = create_output(settings.output)
            self._output.open()
        except BaseException as exc:
            self._release()
            with self._lock:
                self._status.state = ERROR
                self._status.error = str(exc)
            raise

        with self._lock:
            s = self._status
            s.camera_index = settings.input.deviceIndex
            s.camera_size = self._camera.size
            s.camera_connected = True
            s.output_backend = self._output.name
            s.output_device = self._output.device
            s.profile_id, s.profile_name = self._profile.id, self._profile.name
            s.example_gestures = len(self._classifier.models)
            if s.camera_size != (settings.input.width, settings.input.height):
                s.warnings.append(
                    f"Webcam delivers {s.camera_size[0]}x{s.camera_size[1]} instead of the requested "
                    f"{settings.input.width}x{settings.input.height}"
                )
            s.state = RUNNING

        self._camera.start()
        self._threads = [
            threading.Thread(target=self._guard(self._detect_loop), name="detect", daemon=True),
            threading.Thread(target=self._guard(self._publish_loop), name="publish", daemon=True),
            threading.Thread(target=self._guard(self._profile_loop), name="profile", daemon=True),
        ]
        for t in self._threads:
            t.start()
        return self.status()

    def stop(self, timeout: float = 5.0) -> None:
        """Stop the session and release webcam, trackers and output. Safe to
        call more than once and from any thread except the session's own."""
        with self._lock:
            if self._status.state in (STOPPED,):
                return
            failed = self._status.state == ERROR
            self._status.state = STOPPING
        self._stop.set()
        for t in self._threads:
            if t is not threading.current_thread():
                t.join(timeout)
        self._threads = []
        self._release()
        with self._lock:
            self._status.state = ERROR if failed else STOPPED
            self._status.camera_connected = False
        log.info("Engine stopped; webcam and output released")

    def status(self) -> EngineStatus:
        with self._lock:
            s = self._status
            if self._camera is not None:
                self._capture_rate.count = self._camera.frames_read
                s.capture_fps = self._capture_rate.sample()
                s.camera_connected = self._camera.connected
                s.camera_error = None if self._camera.connected else self._camera.last_error
                if s.state in (RUNNING, RECONNECTING):
                    s.state = RUNNING if self._camera.connected else RECONNECTING
            s.detection_fps = self._detect_rate.sample()
            s.output_fps = self._output_rate.sample()
            return EngineStatus(**{**s.__dict__, "warnings": list(s.warnings)})

    def switch_profile(self, profile_id: str) -> None:
        """Make ``profile_id`` the active profile (persisted) and apply it to
        the running session without restarting webcam or virtual camera.
        Raises ``LibraryError``/``ContentError``; the old profile stays
        active on failure."""
        service = self._library_service or LibraryService()
        lib = service.load()
        resolved = service.resolve(lib, profile_id)  # validate before persisting
        ContentCache(resolved, _media_size(self._settings), budget=0).close()  # check the media, keep nothing
        service.set_active_profile(profile_id)
        if self.running:
            self._reload_profile(force=True)

    def latest_camera_frame(self):
        """Most recent (mirrored) webcam frame, or None. For previews; do
        not modify the returned array."""
        cam = self._camera
        return cam.latest()[0] if cam is not None else None

    def latest_output_frame(self):
        """Most recent frame published to the virtual camera, or None."""
        return self._last_output if self.running else None

    def last_recognition(self):
        """Latest ``Recognition`` (gesture, match diagnostic and hand
        observations), e.g. for live previews or recording samples from a
        running session without opening the webcam twice."""
        return self._recognition

    def request_stop(self) -> None:
        """Ask the session to stop without blocking (signal handlers, tray).
        Call ``stop()`` afterwards to wait for the release of the devices."""
        self._stop.set()

    def wait(self, timeout: float | None = None) -> bool:
        """Block until the session is asked to stop. True if stopping."""
        return self._stop.wait(timeout)

    @property
    def running(self) -> bool:
        return self._status.state in (STARTING, RUNNING, RECONNECTING)

    # ---- session threads ---------------------------------------------------
    def _guard(self, fn):
        def run():
            try:
                fn()
            except Exception as exc:  # keep the process alive, surface the error
                log.exception("Thread %s failed", threading.current_thread().name)
                with self._lock:
                    self._status.state = ERROR
                    self._status.error = f"{threading.current_thread().name}: {exc}"
                self._stop.set()
        return run

    def _detect_loop(self):
        cfg = self._settings.detection
        recognizer = Recognizer(
            self._tracker, cfg.stableFrames, cfg.neutralFallbackMs,
            resolve=lambda rule: self._profile.rule_to_gesture.get(rule),
            classifier=lambda: self._classifier,
        )
        interval = 1.0 / cfg.fps
        seq = 0
        next_at = time.monotonic()
        while not self._stop.is_set():
            delay = next_at - time.monotonic()
            if delay > 0 and self._stop.wait(delay):
                break
            frame, new_seq = self._camera.wait_newer(seq, timeout=0.5)
            if frame is None or new_seq == seq:
                continue
            seq = new_seq
            next_at = max(next_at + interval, time.monotonic())
            result = recognizer.process(frame)
            self._recognition = result
            self._detect_rate.count += 1
            if result.changed:
                log.info("Gesture: %s", result.gesture)
            with self._lock:
                self._status.gesture = result.gesture
                self._status.raw_gesture = result.raw
                m = result.match
                self._status.match_gesture = m.best if m else None
                self._status.match_similarity = m.similarity if m else 0.0
                self._status.match_reason = m.reason if m else None

    def _publish_loop(self):
        out_cfg = self._settings.output
        renderer = Renderer(out_cfg, self._content)
        renderer.set_gesture(NEUTRAL_GESTURE)
        interval = 1.0 / out_cfg.fps
        overlay = out_cfg.mode == "webcam_overlay"
        next_at = time.monotonic()
        try:
            self._publish_frames(renderer, interval, overlay, next_at)
        finally:
            renderer.close()
            # window outputs must be closed on the thread that created them
            self._output.close()

    def _publish_frames(self, renderer, interval, overlay, next_at):
        while not self._stop.is_set():
            rec = self._recognition
            pending = self._take_pending_content()
            if pending is not None:
                old = renderer.set_content(pending)
                self._content = pending
                if old is not None and old is not pending:
                    old.close()
            if rec is not None:
                renderer.set_gesture(rec.gesture)
            if renderer.image_id != self._status.image_id:
                with self._lock:
                    self._status.image_id = renderer.image_id
            webcam = self._camera.latest()[0] if overlay else None
            frame = renderer.render(webcam, rec.face_x if rec else None)
            self._output.send(frame)
            self._last_output = frame
            self._output_rate.count += 1
            if isinstance(self._output, PreviewWindowOutput) and self._output.closed_by_user:
                log.info("Preview window closed; stopping")
                self._stop.set()
                break
            next_at += interval
            delay = next_at - time.monotonic()
            if delay > 0:
                self._stop.wait(delay)
            else:
                next_at = time.monotonic()  # fell behind: don't try to catch up

    def _take_pending_content(self) -> ContentCache | None:
        with self._swap_lock:
            pending, self._pending_content = self._pending_content, None
            return pending

    def _profile_loop(self):
        while not self._stop.wait(PROFILE_POLL_S):
            self._reload_profile()

    def _reload_profile(self, force: bool = False):
        """Reload ``library.json`` if it changed and hand the new profile to
        the publisher. Content is decoded here, off the publishing thread."""
        with self._reload_lock:
            self._reload_profile_locked(force)

    def _reload_profile_locked(self, force: bool):
        service = self._library_service
        mtime = service.mtime()
        if not force and mtime == self._library_mtime:
            return
        self._library_mtime = mtime
        try:
            lib = service.load(create=False)
            resolved = service.resolve(lib)
            classifier = ExampleClassifier.from_library(lib)
            with self._lock:
                self._status.library_error = None
            if classifier.key != self._classifier.key:
                self._classifier = classifier  # detection picks it up on the next frame
                with self._lock:
                    self._status.example_gestures = len(classifier.models)
                log.info("Example gestures reloaded: %d", len(classifier.models))
            if not force and resolved == self._profile:
                return
            content = ContentCache(resolved, _media_size(self._settings))
        except (LibraryError, ContentError) as exc:
            log.error("Library change ignored, keeping profile '%s': %s", self._profile.id, exc)
            with self._lock:
                self._status.library_error = f"Library change ignored: {exc}"
            return
        with self._swap_lock:
            stale, self._pending_content = self._pending_content, content
        if stale is not None:
            stale.close()
        self._apply_face_need(resolved)
        self._profile = resolved  # detection picks up the new rule mapping
        with self._lock:
            self._status.profile_id, self._status.profile_name = resolved.id, resolved.name
            self._status.library_error = None
        log.info("Profile '%s' (%s) applied", resolved.id, resolved.name)

    def _apply_face_need(self, profile: ResolvedProfile):
        """Load or release the face model for ``profile`` (watcher thread;
        detection keeps running meanwhile)."""
        tracker = self._tracker
        need = _needs_face(self._settings, profile)
        if tracker is None or tracker.face_enabled == need:
            return
        try:
            tracker.set_face_enabled(need)
        except Exception as exc:  # keep going with hands only
            log.error("Could not load the face model: %s", exc)
            return
        with self._lock:
            self._status.face_tracking = need
        log.info("Face model %s for profile '%s'", "loaded" if need else "released", profile.id)

    # ---- cleanup -----------------------------------------------------------
    def _release(self):
        for name, closer in (
            ("camera", lambda: self._camera and self._camera.stop()),
            ("output", lambda: self._output and self._output.close()),
            ("tracker", lambda: self._tracker and self._tracker.close()),
            ("content", lambda: self._content and self._content.close()),
            ("pending content", lambda: (c := self._take_pending_content()) and c.close()),
        ):
            try:
                closer()
            except Exception:
                log.exception("Error releasing %s", name)
        self._camera = self._output = self._tracker = self._content = None
        # nothing reads these once the session is over; drop the frame buffers
        self._last_output = self._recognition = None
        with self._lock:
            self._status.face_tracking = False
