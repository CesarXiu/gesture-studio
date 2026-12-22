"""Recognition pipeline: optical flow + landmarks -> rules -> temporal
stabilization. Produces the gesture that should drive the output."""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Callable

from .catalog import NEUTRAL_GESTURE
from .rules import FACE_STALE_MS, GestureState, frame_flow_signal
from .tracking import MediaPipeTracker


class GestureStabilizer:
    """A gesture must win ``stable_frames`` consecutive detections before it
    becomes active; the neutral gesture comes back after ``fallback_ms``
    without any non-neutral detection (same policy as the prototype)."""

    def __init__(self, stable_frames: int, fallback_ms: int):
        self.stable_frames = stable_frames
        self.fallback_ms = fallback_ms
        self.current = NEUTRAL_GESTURE
        self._candidate = NEUTRAL_GESTURE
        self._streak = 0
        self._last_non_neutral = time.time() * 1000

    def update(self, gesture: str) -> bool:
        """Feed a raw detection; return True if the active gesture changed."""
        now = time.time() * 1000
        before = self.current
        if gesture == self._candidate:
            self._streak += 1
        else:
            self._candidate = gesture
            self._streak = 1

        if self._streak >= self.stable_frames and gesture != self.current:
            self.current = gesture

        if gesture != NEUTRAL_GESTURE:
            self._last_non_neutral = now
        elif now - self._last_non_neutral > self.fallback_ms:
            self.current = NEUTRAL_GESTURE
        return self.current != before


@dataclass
class Recognition:
    raw: str          # rule id produced by the rule engine
    gesture: str      # stabilized catalog gesture id (or NEUTRAL_GESTURE)
    changed: bool
    face_x: float | None  # normalized x of the mouth, if the face is fresh


class Recognizer:
    """``resolve`` maps a rule id to a catalog gesture id, or returns None
    when no enabled gesture uses that rule (treated as neutral). It is read
    on every frame, so the engine can swap it when the library changes."""

    def __init__(self, tracker: MediaPipeTracker, stable_frames: int, fallback_ms: int,
                 resolve: Callable[[str], str | None] = lambda rule: rule):
        self.tracker = tracker
        self.resolve = resolve
        self.state = GestureState()
        self.stabilizer = GestureStabilizer(stable_frames, fallback_ms)
        self._prev_gray = None

    def process(self, frame_bgr) -> Recognition:
        magnitude, coherence, self._prev_gray = frame_flow_signal(frame_bgr, self._prev_gray)
        self.state.update_flow(magnitude, coherence)

        hand_result, face_result = self.tracker.process(frame_bgr)
        self.state.update_face(face_result)
        raw = self.state.decide(hand_result)
        gesture = NEUTRAL_GESTURE if raw == NEUTRAL_GESTURE else (self.resolve(raw) or NEUTRAL_GESTURE)
        changed = self.stabilizer.update(gesture)

        face_x = None
        last = self.state.last_face
        if last is not None and time.time() * 1000 - last[4] < FACE_STALE_MS:
            face_x = float(last[0][0])
        return Recognition(raw, self.stabilizer.current, changed, face_x)
