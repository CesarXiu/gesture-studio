"""Guided sample capture and live test, exposed to QML.

Frames come from the running engine (``Engine.last_recognition``), so the
webcam is opened only once; the engine is started automatically if needed."""

from __future__ import annotations

import time

from PySide6.QtCore import Property, QObject, QTimer, Signal, Slot

from ..registration import SampleRecorder

COUNTDOWN_S = 3.0


class CaptureSession(QObject):
    changed = Signal()
    finished = Signal()     # target reached (or "Terminar" pressed)
    captured_one = Signal()  # flash feedback in the UI

    def __init__(self, ctl, names=lambda gid: gid):
        super().__init__()
        self.ctl = ctl
        self._names = names
        self.recorder: SampleRecorder | None = None
        self._args = None
        self._phase = "idle"   # idle | starting | countdown | capturing | paused | done | error
        self._message = ""
        self._countdown = 0
        self._last_rec = None
        self._start_at = 0.0
        self._test_gid: str | None = None
        self._test_text = ""
        self._test_ok = False
        self._test_sim = 0.0
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)

    # ---- properties --------------------------------------------------------------
    def _get(name):  # noqa: N805 - tiny property factory
        return lambda self: getattr(self, name)

    phase = Property(str, _get("_phase"), notify=changed)
    message = Property(str, _get("_message"), notify=changed)
    countdown = Property(int, _get("_countdown"), notify=changed)
    testText = Property(str, _get("_test_text"), notify=changed)
    testOk = Property(bool, _get("_test_ok"), notify=changed)
    testSimilarity = Property(float, _get("_test_sim"), notify=changed)

    @Property(int, notify=changed)
    def captured(self):
        return len(self.recorder.samples) if self.recorder else 0

    @Property(int, notify=changed)
    def target(self):
        return self.recorder.target if self.recorder else 0

    @property
    def samples(self):
        return self.recorder.samples if self.recorder else []

    def _set(self, phase=None, message=None):
        if phase is not None:
            self._phase = phase
        if message is not None:
            self._message = message
        self.changed.emit()

    # ---- capture -----------------------------------------------------------------
    def begin(self, gesture_id: str, hands: int | None, handedness: str, target: int):
        self.stop_test()
        self._args = (gesture_id, hands, handedness, target)
        self.recorder = SampleRecorder(gesture_id, hands, target, handedness)
        self._last_rec = None
        self._start_at = time.monotonic() + 0.5
        if self.ctl.running:
            self._set("countdown", "Prepárate…")
        else:
            self._set("starting", "Encendiendo la cámara…")
            self.ctl.start(on_started=self._engine_started)
        self._timer.start(33)

    def _engine_started(self, ok: bool):
        if self._phase != "starting":
            return
        if ok:
            self._start_at = time.monotonic()
            self._set("countdown", "Prepárate…")
        else:
            self._timer.stop()
            self._set("error", "No se pudo encender la cámara. Revisa Ajustes → Cámara.")

    @Slot()
    def restart(self):
        if self._args:
            self.begin(*self._args)

    @Slot()
    def togglePause(self):
        if self._phase == "capturing":
            self._set("paused", "En pausa")
        elif self._phase == "paused":
            self._set("capturing", "Mantén la pose")

    @Slot()
    def finish(self):
        self._timer.stop()
        self._set("done", "Listo")
        self.finished.emit()

    @Slot()
    def stop(self):
        self._timer.stop()
        self.stop_test()
        if self._phase not in ("done", "idle"):
            self._set("idle", "")

    def clear(self):
        self.stop()
        self.recorder = None
        self._args = None
        self._last_rec = None
        self._countdown = 0
        self._test_text = ""
        self._test_ok = False
        self._test_sim = 0.0
        self._set("idle", "")

    def _tick(self):
        if self._test_gid:
            self._test_tick()
            return
        if self._phase in ("starting", "error", "done", "idle"):
            return
        now = time.monotonic()
        if self._phase == "countdown":
            remaining = COUNTDOWN_S - (now - self._start_at)
            if remaining > 0:
                n = int(remaining) + 1
                if n != self._countdown:
                    self._countdown = n
                    self.changed.emit()
                return
            self._countdown = 0
            self._set("capturing", "Muestra la mano")
        if self._phase != "capturing":
            return
        rec = self.ctl.engine.last_recognition()
        if rec is None or rec is self._last_rec:
            return
        self._last_rec = rec
        st = self.recorder.feed(rec.hands or [], now)
        if st.just_captured:
            self.captured_one.emit()
        if st.message != self._message or st.just_captured:
            self._set(message=st.message)
        if st.done:
            self.finish()

    # ---- live test -------------------------------------------------------------------
    @Slot(str)
    def startTest(self, gesture_id: str):
        self._test_gid = gesture_id
        self._test_text = "Cargando el gesto…"
        self._test_ok = False
        self._test_sim = 0.0
        self.changed.emit()
        if not self.ctl.running:
            self.ctl.start()
        self._timer.start(100)

    @Slot()
    def stopTest(self):
        self.stop_test()

    def stop_test(self):
        if self._test_gid:
            self._test_gid = None
            self._timer.stop()

    def _test_tick(self):
        rec = self.ctl.engine.last_recognition()
        m = rec.match if rec else None
        gid = self._test_gid
        if self.ctl.status.example_gestures == 0 or m is None:
            text, ok, sim = ("Haz el gesto frente a la cámara" if rec else "Cargando el gesto…"), False, 0.0
        else:
            sim = float(m.scores.get(gid, 0.0))
            ok = m.gesture == gid
            if ok:
                text = f"¡Reconocido! ({sim:.0%})"
            elif m.best and m.best != gid:
                text = f"Se parece más a «{self._names(m.best)}» ({sim:.0%})"
            else:
                text = f"Aún no lo reconozco ({sim:.0%})"
        if (text, ok) != (self._test_text, self._test_ok) or abs(sim - self._test_sim) > 0.01:
            self._test_text, self._test_ok, self._test_sim = text, ok, sim
            self.changed.emit()
