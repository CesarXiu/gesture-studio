"""Hand features for example-based recognition (versioned).

Feature version 1
-----------------
Per hand (77 values):
  * 20 landmarks relative to the wrist, divided by the palm size
    (wrist -> middle-finger MCP) and rotated so the palm axis points up:
    tilting the hand in the image plane does not change the shape. x/y use
    pixel aspect (x is multiplied by width/height so circles stay circles);
    z is down-weighted because MediaPipe's depth is noisy.
  * the palm orientation (cos, sin of the in-plane angle), with a low
    weight: orientation still counts, but less than the hand shape.
  * 15 joint bend angles (3 per finger), in units of 180 degrees.
  * Left hands are mirrored into right-hand form, so one shape gives the
    same vector with either hand; the real side is kept as a separate label
    for gestures that require a specific hand.

Two hands (157 values): both hand vectors in a canonical order (Left label
first, ties by screen x) + where the second wrist is relative to the first
(in palm units) + the log ratio of the palm sizes.

Nothing absolute (screen position, distance to camera) enters the vector.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

FEATURE_VERSION = 1
SINGLE_DIM = 77
PAIR_DIM = 2 * SINGLE_DIM + 3

Z_WEIGHT = 0.5
ANGLE_WEIGHT = 1.0
ORIENTATION_WEIGHT = 1.0
RELATION_WEIGHT = 0.5

# (a, b, c) triplets: angle at b between a->b and b->c
_ANGLE_TRIPLETS = (
    (0, 1, 2), (1, 2, 3), (2, 3, 4),          # thumb
    (0, 5, 6), (5, 6, 7), (6, 7, 8),          # index
    (0, 9, 10), (9, 10, 11), (10, 11, 12),    # middle
    (0, 13, 14), (13, 14, 15), (14, 15, 16),  # ring
    (0, 17, 18), (17, 18, 19), (18, 19, 20),  # pinky
)


@dataclass
class HandObservation:
    """One detected hand in a frame, in aspect-corrected image units."""

    label: str            # "Left" / "Right" as reported by MediaPipe
    points: np.ndarray    # (21, 3)
    scale: float          # palm size (wrist -> middle MCP)

    @property
    def is_left(self) -> bool:
        return self.label == "Left"

    @property
    def wrist(self) -> np.ndarray:
        return self.points[0]


def observe(hand_result, aspect: float) -> list[HandObservation]:
    """Convert a MediaPipe HandLandmarkerResult into observations.
    ``aspect`` is frame width / height."""
    hands = []
    landmarks = getattr(hand_result, "hand_landmarks", None) or []
    handedness = getattr(hand_result, "handedness", None) or []
    for i, lms in enumerate(landmarks):
        pts = np.array([[lm.x * aspect, lm.y, lm.z * aspect] for lm in lms], dtype=np.float64)
        if pts.shape != (21, 3):
            continue
        scale = float(np.linalg.norm(pts[9, :2] - pts[0, :2]))
        if scale < 1e-4:
            continue
        label = "Right"
        if i < len(handedness) and handedness[i]:
            label = handedness[i][0].category_name or "Right"
        hands.append(HandObservation(label, pts, scale))
    return hands


def _angle(v1: np.ndarray, v2: np.ndarray) -> float:
    n1, n2 = np.linalg.norm(v1), np.linalg.norm(v2)
    if n1 < 1e-9 or n2 < 1e-9:
        return 0.0
    return math.acos(float(np.clip(np.dot(v1, v2) / (n1 * n2), -1.0, 1.0)))


def hand_vector(hand: HandObservation) -> np.ndarray:
    rel = (hand.points - hand.points[0]) / hand.scale
    if hand.is_left:
        rel[:, 0] = -rel[:, 0]  # mirror into right-hand form
    # rotate in the image plane so wrist -> middle MCP points up (0, -1)
    axis = rel[9, :2] / (np.linalg.norm(rel[9, :2]) or 1.0)
    theta = math.atan2(axis[0], -axis[1])  # 0 when the palm points up
    c, s = math.cos(theta), math.sin(theta)
    x, y = rel[:, 0].copy(), rel[:, 1].copy()
    rel[:, 0], rel[:, 1] = c * x + s * y, -s * x + c * y  # rotate by -theta
    rel[:, 2] *= Z_WEIGHT
    coords = rel[1:].reshape(-1)  # wrist is always the origin
    orientation = np.array([math.cos(theta), math.sin(theta)]) * ORIENTATION_WEIGHT
    pts = hand.points
    angles = np.array(
        [_angle(pts[b] - pts[a], pts[c] - pts[b]) / math.pi for a, b, c in _ANGLE_TRIPLETS]
    ) * ANGLE_WEIGHT
    return np.concatenate([coords, orientation, angles])


def ordered_pair(hands: list[HandObservation]) -> tuple[HandObservation, HandObservation]:
    a, b = hands[0], hands[1]
    if a.label == b.label:
        return (a, b) if a.wrist[0] <= b.wrist[0] else (b, a)
    return (a, b) if a.is_left else (b, a)


def pair_vector(hands: list[HandObservation]) -> np.ndarray:
    a, b = ordered_pair(hands)
    mean_scale = (a.scale + b.scale) / 2
    offset = (b.wrist[:2] - a.wrist[:2]) / mean_scale * RELATION_WEIGHT
    ratio = math.log(b.scale / a.scale) * RELATION_WEIGHT
    return np.concatenate([hand_vector(a), hand_vector(b), offset, [ratio]])


def vector_for(hands: list[HandObservation], count: int) -> np.ndarray | None:
    """Feature vector for a 1-hand (first hand) or 2-hand gesture."""
    if count == 1 and len(hands) >= 1:
        return hand_vector(hands[0])
    if count == 2 and len(hands) >= 2:
        return pair_vector(hands[:2])
    return None


def distance(a: np.ndarray, b: np.ndarray) -> float:
    """Root-mean-square difference (comparable across 1 and 2 hands)."""
    return float(np.sqrt(np.mean((a - b) ** 2)))
