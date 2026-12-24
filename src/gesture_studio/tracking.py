"""MediaPipe Tasks adapter: hand + face landmarks in VIDEO mode.

The face model is optional: it costs ~30-36 MB and a second inference per
frame, and only some rules (and the webcam overlay layout) use it. The engine
turns it on or off with ``set_face_enabled`` as the active profile changes.
Frames wider than ``max_width`` are downscaled before inference; landmarks
are normalized, so callers see no difference."""

from __future__ import annotations

import threading
import time
from types import SimpleNamespace

import cv2
from mediapipe import Image, ImageFormat
from mediapipe.tasks.python import BaseOptions
from mediapipe.tasks.python.vision import (
    FaceLandmarker,
    FaceLandmarkerOptions,
    HandLandmarker,
    HandLandmarkerOptions,
    RunningMode,
)

from .paths import FACE_MODEL, HAND_MODEL

# The palm detector runs at 192 px and the landmark model on a 224 px crop,
# so 640 px wide keeps enough detail for hands at normal streaming distance.
DEFAULT_MAX_WIDTH = 640

NO_FACE = SimpleNamespace(face_landmarks=[], facial_transformation_matrixes=[])


class TrackingError(Exception):
    pass


class MediaPipeTracker:
    def __init__(self, hand_model=HAND_MODEL, face_model=FACE_MODEL, face: bool = True,
                 max_width: int = DEFAULT_MAX_WIDTH):
        for model in (hand_model,) + ((face_model,) if face else ()):
            if not model.is_file():
                raise TrackingError(f"Missing MediaPipe model: {model}")
        self._face_model = face_model
        self.max_width = max_width  # 0 = full frame
        self._lock = threading.Lock()  # guards the face landmarker swap
        self._hands = HandLandmarker.create_from_options(
            HandLandmarkerOptions(
                base_options=BaseOptions(model_asset_path=str(hand_model)),
                running_mode=RunningMode.VIDEO,
                num_hands=2,
            )
        )
        self._face = None
        try:
            if face:
                self._face = self._create_face()
        except Exception:
            self._hands.close()
            raise
        self._t0 = time.monotonic()
        self._last_ts = -1

    def _create_face(self):
        if not self._face_model.is_file():
            raise TrackingError(f"Missing MediaPipe model: {self._face_model}")
        return FaceLandmarker.create_from_options(
            FaceLandmarkerOptions(
                base_options=BaseOptions(model_asset_path=str(self._face_model)),
                running_mode=RunningMode.VIDEO,
                num_faces=1,
                output_facial_transformation_matrixes=True,
            )
        )

    @property
    def face_enabled(self) -> bool:
        return self._face is not None

    def set_face_enabled(self, enabled: bool) -> None:
        """Load or release the face model. Safe to call from another thread
        while ``process`` runs; loading happens outside the lock."""
        if enabled == self.face_enabled:
            return
        new = self._create_face() if enabled else None
        with self._lock:
            old, self._face = self._face, new
        if old is not None:
            old.close()

    def process(self, frame_bgr):
        """Return ``(hand_result, face_result)`` for a BGR frame. Without the
        face model the face result has no landmarks."""
        h, w = frame_bgr.shape[:2]
        if self.max_width and w > self.max_width:
            size = (self.max_width, max(1, round(h * self.max_width / w)))
            frame_bgr = cv2.resize(frame_bgr, size, interpolation=cv2.INTER_AREA)
        rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
        image = Image(image_format=ImageFormat.SRGB, data=rgb)
        ts = int((time.monotonic() - self._t0) * 1000)
        if ts <= self._last_ts:  # VIDEO mode needs strictly increasing timestamps
            ts = self._last_ts + 1
        self._last_ts = ts
        hands = self._hands.detect_for_video(image, ts)
        with self._lock:
            face = self._face.detect_for_video(image, ts) if self._face is not None else NO_FACE
        return hands, face

    def close(self):
        self._hands.close()
        with self._lock:
            face, self._face = self._face, None
        if face is not None:
            face.close()
