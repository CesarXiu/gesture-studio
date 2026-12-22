"""MediaPipe Tasks adapter: hand + face landmarks in VIDEO mode."""

from __future__ import annotations

import time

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


class TrackingError(Exception):
    pass


class MediaPipeTracker:
    def __init__(self, hand_model=HAND_MODEL, face_model=FACE_MODEL):
        for model in (hand_model, face_model):
            if not model.is_file():
                raise TrackingError(f"Missing MediaPipe model: {model}")
        self._hands = HandLandmarker.create_from_options(
            HandLandmarkerOptions(
                base_options=BaseOptions(model_asset_path=str(hand_model)),
                running_mode=RunningMode.VIDEO,
                num_hands=2,
            )
        )
        try:
            self._face = FaceLandmarker.create_from_options(
                FaceLandmarkerOptions(
                    base_options=BaseOptions(model_asset_path=str(face_model)),
                    running_mode=RunningMode.VIDEO,
                    num_faces=1,
                    output_facial_transformation_matrixes=True,
                )
            )
        except Exception:
            self._hands.close()
            raise
        self._t0 = time.monotonic()
        self._last_ts = -1

    def process(self, frame_bgr):
        """Return ``(hand_result, face_result)`` for a BGR frame."""
        rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
        image = Image(image_format=ImageFormat.SRGB, data=rgb)
        ts = int((time.monotonic() - self._t0) * 1000)
        if ts <= self._last_ts:  # VIDEO mode needs strictly increasing timestamps
            ts = self._last_ts + 1
        self._last_ts = ts
        return self._hands.detect_for_video(image, ts), self._face.detect_for_video(image, ts)

    def close(self):
        self._hands.close()
        self._face.close()
