"""Guided capture of gesture samples (UI independent).

Feed ``SampleRecorder.feed`` with the hand observations of every frame; it
captures a sample automatically when the pose has the right number of
hands, is held still for a moment and differs from the samples already
taken (so the set covers small variations instead of identical copies).
``RecorderState.message`` tells the user what to do next.
"""

from __future__ import annotations

import time
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone

import numpy as np

from .features import FEATURE_VERSION, HandObservation, distance, vector_for
from .library import Sample

HOLD_SECONDS = 0.3        # pose must be still this long before a capture
STILL_DISTANCE = 0.05     # max change between consecutive frames to count as still
MIN_INTERVAL = 0.35       # seconds between captures
NOVELTY_DISTANCE = 0.02   # min distance to previous samples (avoid duplicates)


def make_sample(gesture_id: str, hands: list[HandObservation], count: int) -> Sample:
    vec = vector_for(hands, count)
    used = hands[:count] if count == 1 else list(hands[:2])
    return Sample(
        id=f"{gesture_id}-{uuid.uuid4().hex[:8]}",
        gestureId=gesture_id,
        featureVersion=FEATURE_VERSION,
        hands=count,
        labels=[h.label for h in used],
        vector=[round(float(v), 5) for v in vec],
        capturedAt=datetime.now(timezone.utc).isoformat(timespec="seconds"),
    )


@dataclass
class RecorderState:
    captured: int
    target: int
    message: str
    just_captured: bool = False

    @property
    def done(self) -> bool:
        return self.captured >= self.target


class SampleRecorder:
    """``hands`` = 1 or 2 for a gesture; ``None`` records negative samples
    with whatever 1 or 2 hands are visible. ``handedness`` restricts single
    hand gestures to the Left/Right MediaPipe label."""

    def __init__(self, gesture_id: str, hands: int | None, target: int = 20, handedness: str = "any"):
        self.gesture_id = gesture_id
        self.hands = hands
        self.target = target
        self.handedness = handedness
        self.samples: list[Sample] = []
        self._vectors: list[np.ndarray] = []
        self._prev: np.ndarray | None = None
        self._still_since: float | None = None
        self._last_capture = 0.0

    def feed(self, hands: list[HandObservation], now: float | None = None) -> RecorderState:
        now = time.monotonic() if now is None else now
        if len(self.samples) >= self.target:
            return self.state("Listo")

        count = self.hands if self.hands is not None else min(len(hands), 2)
        problem = None
        if not hands:
            problem = "Muestra la mano" if count != 2 else "Muestra las dos manos"
        elif self.hands == 1 and len(hands) != 1:
            problem = "Deja solo una mano a la vista"
        elif self.hands == 2 and len(hands) < 2:
            problem = "Muestra las dos manos"
        elif self.hands == 1 and self.handedness != "any":
            want = "Left" if self.handedness == "left" else "Right"
            if hands[0].label != want:
                problem = "Usa la otra mano"
        if problem:
            self._prev, self._still_since = None, None
            return self.state(problem)

        vec = vector_for(hands, count)
        if self._prev is None or len(self._prev) != len(vec) or distance(vec, self._prev) > STILL_DISTANCE:
            self._still_since = now
        self._prev = vec
        if now - self._still_since < HOLD_SECONDS:
            return self.state("Mantén la pose")
        if now - self._last_capture < MIN_INTERVAL:
            return self.state("Mantén la pose")
        same_size = [v for v in self._vectors if len(v) == len(vec)]
        if same_size and min(distance(vec, v) for v in same_size) < NOVELTY_DISTANCE:
            return self.state("Mueve un poco la mano (posición, giro o distancia)")

        self.samples.append(make_sample(self.gesture_id, hands, count))
        self._vectors.append(vec)
        self._last_capture = now
        state = self.state("Capturada" if len(self.samples) < self.target else "Listo")
        state.just_captured = True
        return state

    def state(self, message: str) -> RecorderState:
        return RecorderState(len(self.samples), self.target, message)
