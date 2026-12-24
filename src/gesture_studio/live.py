"""Interactive OpenCV windows for the console: record samples and test the
example classifier live. They open the webcam themselves, so the engine
(``studio.py run``) must not be running at the same time.

The desktop UI will use ``registration.SampleRecorder`` and
``Engine.last_recognition`` directly instead of these windows."""

from __future__ import annotations

import time

import cv2

from .capture import open_camera
from .catalog import NEUTRAL_GESTURE
from .examples import ExampleClassifier
from .features import observe
from .library import LibraryService
from .registration import SampleRecorder
from .rules import HAND_CONNECTIONS
from .settings import AppSettings
from .tracking import MediaPipeTracker

WINDOW = "Gesture Studio"
COUNTDOWN_S = 3.0


def _text(frame, lines, y0=30, color=(0, 255, 120), scale=0.7):
    for i, line in enumerate(lines):
        y = y0 + i * int(32 * scale / 0.7)
        cv2.putText(frame, line, (14, y), cv2.FONT_HERSHEY_SIMPLEX, scale, (0, 0, 0), 4, cv2.LINE_AA)
        cv2.putText(frame, line, (14, y), cv2.FONT_HERSHEY_SIMPLEX, scale, color, 2, cv2.LINE_AA)


def _draw_hands(frame, hand_result):
    h, w = frame.shape[:2]
    for hand in hand_result.hand_landmarks or []:
        pts = [(int(lm.x * w), int(lm.y * h)) for lm in hand]
        for a, b in HAND_CONNECTIONS:
            cv2.line(frame, pts[a], pts[b], (80, 220, 120), 2)
        for x, y in pts:
            cv2.circle(frame, (x, y), 4, (60, 140, 255), -1)


def _frames(settings: AppSettings):
    """Yield (frame, hand_result, observations) until the window closes."""
    cap = open_camera(settings.input)
    tracker = MediaPipeTracker(face=False)  # samples only use the hands
    cv2.namedWindow(WINDOW)
    try:
        while True:
            ok, frame = cap.read()
            if not ok or frame is None:
                time.sleep(0.01)
                continue
            if settings.input.mirror:
                frame = cv2.flip(frame, 1)
            hand_result, _ = tracker.process(frame)
            h, w = frame.shape[:2]
            key = yield frame, hand_result, observe(hand_result, w / h)
            if key == "quit":
                return
    finally:
        cap.release()
        tracker.close()
        cv2.destroyWindow(WINDOW)
        cv2.waitKey(1)


def _show(frame) -> int:
    disp = frame
    if frame.shape[1] > 1280:
        disp = cv2.resize(frame, (1280, int(frame.shape[0] * 1280 / frame.shape[1])))
    cv2.imshow(WINDOW, disp)
    key = cv2.waitKey(1) & 0xFF
    if cv2.getWindowProperty(WINDOW, cv2.WND_PROP_VISIBLE) < 1:
        return 27
    return key


def record(settings: AppSettings, service: LibraryService, gesture_id: str, count: int) -> int:
    """Record ``count`` samples for an examples gesture (or negatives when
    ``gesture_id`` is ``default``). Returns the number saved."""
    lib = service.load()
    if gesture_id == NEUTRAL_GESTURE:
        recorder = SampleRecorder(gesture_id, None, count)
        title = "Ejemplos NEGATIVOS: manos relajadas o poses que NO deben activar nada"
    else:
        g = lib.gesture(gesture_id)
        if g.detector.type != "examples":
            raise SystemExit(f"'{gesture_id}' is a rule gesture; create an examples gesture first")
        recorder = SampleRecorder(gesture_id, g.detector.hands, count, g.detector.handedness)
        hands_txt = "las dos manos" if g.detector.hands == 2 else "una mano"
        title = f"Gesto '{g.name}' ({hands_txt})"

    start = time.monotonic()
    paused = False
    flash_until = 0.0
    gen = _frames(settings)
    cancelled = False
    try:
        frame, hand_result, hands = next(gen)
        while True:
            now = time.monotonic()
            remaining = COUNTDOWN_S - (now - start)
            if remaining > 0:
                state_msg, color = f"Prepárate... {remaining:.0f}", (0, 220, 255)
                st = recorder.state("")
            elif paused:
                st = recorder.state("")
                state_msg, color = "En pausa (ESPACIO para seguir)", (0, 220, 255)
            else:
                st = recorder.feed(hands, now)
                if st.just_captured:
                    flash_until = now + 0.15
                state_msg, color = st.message, (0, 255, 120)
            _draw_hands(frame, hand_result)
            if now < flash_until:
                cv2.rectangle(frame, (0, 0), (frame.shape[1] - 1, frame.shape[0] - 1), (255, 255, 255), 12)
            _text(frame, [title, f"Muestras: {st.captured}/{st.target}", state_msg], color=color)
            _text(frame, ["ESPACIO pausa  |  ENTER guardar ya  |  ESC cancelar"], y0=frame.shape[0] - 20,
                  color=(220, 220, 220), scale=0.55)
            key = _show(frame)
            if key == 27:
                cancelled = True
                break
            if key == 32:
                paused = not paused
            if key == 13 or st.done:
                break
            frame, hand_result, hands = gen.send(None)
    finally:
        gen.close()

    if cancelled:
        print("Cancelled; nothing saved.")
        return 0
    if not recorder.samples:
        print("No samples captured.")
        return 0
    total = service.add_samples(gesture_id, recorder.samples)
    print(f"Saved {len(recorder.samples)} samples for '{gesture_id}' ({total} in total).")
    return len(recorder.samples)


def test(settings: AppSettings, service: LibraryService) -> None:
    """Live window showing the closest example gesture and its similarity.
    Reloads the library when it changes."""
    mtime = None
    clf = ExampleClassifier.empty()
    names = {}
    gen = _frames(settings)
    try:
        frame, hand_result, hands = next(gen)
        while True:
            if service.mtime() != mtime:
                mtime = service.mtime()
                lib = service.load()
                clf = ExampleClassifier.from_library(lib)
                names = {g.id: g.name for g in lib.gestures}
            _draw_hands(frame, hand_result)
            m = clf.match(hands)
            if m.accepted:
                head, color = f"RECONOCIDO: {names.get(m.gesture, m.gesture)}  ({m.similarity:.0%})", (0, 255, 120)
            elif m.best:
                head, color = f"Sin gesto - más cercano: {m.best} ({m.similarity:.0%})", (0, 200, 255)
            else:
                head, color = "Sin gesto", (0, 200, 255)
            lines = [head, f"motivo: {m.reason}"]
            lines += [f"  {gid:<18} {sim:.0%}" for gid, sim in sorted(m.scores.items(), key=lambda kv: -kv[1])[:6]]
            _text(frame, lines, color=color, scale=0.6)
            _text(frame, ["50% = límite de aceptación  |  ESC salir"], y0=frame.shape[0] - 20,
                  color=(220, 220, 220), scale=0.55)
            if _show(frame) == 27:
                break
            frame, hand_result, hands = gen.send(None)
    finally:
        gen.close()
