"""Example-based gesture classifier (nearest neighbours + rejection).

For every enabled ``examples`` gesture the classifier keeps its samples and
an automatic acceptance threshold derived from how much the samples vary
among themselves (leave-one-out nearest-neighbour distances). A live pose
is accepted as gesture G only if:

  1. its distance to G (mean of the k nearest samples of G) is below G's
     threshold x sensitivity,
  2. it is not closer to the negative samples (neutral poses) than to G,
  3. the next best gesture is clearly farther (``MARGIN``), otherwise the
     pose is ambiguous and nothing is activated.

``similarity`` = 1 - distance / (2 x threshold), clipped to [0, 1]: 0.5 is
the acceptance limit. It is a score, not a calibrated probability.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from .catalog import NEUTRAL_GESTURE
from .features import FEATURE_VERSION, PAIR_DIM, SINGLE_DIM, HandObservation, hand_vector, pair_vector

K_NEAREST = 3
MARGIN = 1.15             # runner-up must be this many times farther
THRESHOLD_FACTOR = 1.75   # x 90th percentile of within-gesture spread (tuned on synthetic hands)
THRESHOLD_FLOOR = 0.06
THRESHOLD_SINGLE_SAMPLE = 0.15
MIN_SAMPLES = 5           # recommended minimum per gesture


@dataclass
class GestureModel:
    id: str
    hands: int
    handedness: str               # any | left | right
    sensitivity: float
    samples: np.ndarray           # (n, dim)
    threshold: float = 0.0

    def distance_to(self, vec: np.ndarray) -> float:
        d = np.sqrt(np.mean((self.samples - vec) ** 2, axis=1))
        k = min(K_NEAREST, len(d))
        return float(np.mean(np.partition(d, k - 1)[:k]))

    @property
    def limit(self) -> float:
        return self.threshold * self.sensitivity


@dataclass
class Match:
    gesture: str | None           # accepted gesture id, or None
    best: str | None = None       # closest gesture even if rejected
    similarity: float = 0.0
    distance: float = float("inf")
    threshold: float = 0.0
    reason: str = "no hands"      # why it was accepted/rejected
    scores: dict[str, float] = field(default_factory=dict)  # gesture -> similarity

    @property
    def accepted(self) -> bool:
        return self.gesture is not None


def auto_threshold(samples: np.ndarray) -> float:
    n = len(samples)
    if n < 2:
        return THRESHOLD_SINGLE_SAMPLE
    d = np.sqrt(np.mean((samples[:, None, :] - samples[None, :, :]) ** 2, axis=2))
    np.fill_diagonal(d, np.inf)
    loo = d.min(axis=1)
    return max(THRESHOLD_FLOOR, float(np.percentile(loo, 90)) * THRESHOLD_FACTOR)


class ExampleClassifier:
    def __init__(self, models: list[GestureModel], negatives: dict[int, np.ndarray]):
        self.models = [m for m in models if len(m.samples)]
        for m in self.models:
            m.threshold = auto_threshold(m.samples)
        self.negatives = negatives  # hands -> (n, dim)
        self.key = (
            tuple((m.id, m.hands, m.handedness, m.sensitivity, m.samples.shape, float(m.samples.sum()))
                  for m in self.models),
            tuple((h, a.shape, float(a.sum())) for h, a in sorted(negatives.items())),
        )

    @classmethod
    def empty(cls) -> "ExampleClassifier":
        return cls([], {})

    @classmethod
    def from_library(cls, lib) -> "ExampleClassifier":
        """Build from a ``library.Library`` (enabled example gestures only;
        samples of another feature version are ignored)."""
        by_gesture: dict[str, list] = {}
        negatives: dict[int, list] = {1: [], 2: []}
        for s in lib.samples:
            if s.featureVersion != FEATURE_VERSION:
                continue
            if s.gestureId == NEUTRAL_GESTURE:
                negatives.setdefault(s.hands, []).append(s.vector)
            else:
                by_gesture.setdefault(s.gestureId, []).append(s.vector)
        models = []
        for g in lib.gestures:
            if not g.enabled or g.detector.type != "examples":
                continue
            vecs = by_gesture.get(g.id)
            if not vecs:
                continue
            models.append(GestureModel(
                g.id, g.detector.hands, g.detector.handedness, g.detector.sensitivity,
                np.asarray(vecs, dtype=np.float64),
            ))
        neg = {h: np.asarray(v, dtype=np.float64) for h, v in negatives.items() if v}
        return cls(models, neg)

    def __bool__(self) -> bool:
        return bool(self.models)

    # ---- matching --------------------------------------------------------------
    def _neg_distance(self, hands: int, vec: np.ndarray) -> float:
        neg = self.negatives.get(hands)
        if neg is None or not len(neg):
            return float("inf")
        d = np.sqrt(np.mean((neg - vec) ** 2, axis=1))
        k = min(K_NEAREST, len(d))
        return float(np.mean(np.partition(d, k - 1)[:k]))

    def match(self, hands: list[HandObservation]) -> Match:
        """Two-hand gestures are tried first when two hands are visible (they
        are more specific); otherwise every visible hand is tried against
        the one-hand gestures and the best accepted result wins."""
        if not self.models:
            return Match(None, reason="no example gestures")
        if not hands:
            return Match(None, reason="no hands")
        results = []
        if len(hands) >= 2:
            vec = pair_vector(hands[:2])
            pairs = [(m, vec) for m in self.models if m.hands == 2]
            if pairs:
                res = self._decide(pairs)
                if res.accepted:
                    return res
                results.append(res)
        for hand in hands[:2]:
            vec = hand_vector(hand)
            pairs = [
                (m, vec) for m in self.models
                if m.hands == 1 and (m.handedness == "any" or hand.label == m.handedness.capitalize())
            ]
            if pairs:
                results.append(self._decide(pairs))
        if not results:
            return Match(None, reason="hand count/side does not fit any gesture")
        accepted = [r for r in results if r.accepted]
        pool = accepted or results
        best = min(pool, key=lambda r: r.distance / r.threshold if r.threshold else float("inf"))
        for r in results:  # merge per-gesture scores for diagnostics
            for gid, sim in r.scores.items():
                best.scores[gid] = max(sim, best.scores.get(gid, 0.0))
        return best

    def match_vector(self, hands: int, vec: np.ndarray) -> Match:
        """Like ``match`` for a precomputed vector (ignores handedness)."""
        pairs = [(m, vec) for m in self.models if m.hands == hands]
        if not pairs:
            return Match(None, reason="no gestures with that hand count")
        return self._decide(pairs)

    def _decide(self, pairs) -> Match:
        cands = []  # (normalized distance, model, distance, vector)
        scores = {}
        for m, vec in pairs:
            d = m.distance_to(vec)
            scores[m.id] = similarity(d, m.limit)
            cands.append((d / m.limit, m, d, vec))
        cands.sort(key=lambda c: c[0])
        norm, best, d, vec = cands[0]
        res = Match(None, best.id, similarity(d, best.limit), d, best.limit, scores=scores)
        if norm > 1.0:
            res.reason = "not similar enough"
        elif self._neg_distance(best.hands, vec) <= d:
            res.reason = "closer to neutral examples"
        elif len(cands) > 1 and cands[1][0] < norm * MARGIN:
            res.reason = f"ambiguous with '{cands[1][1].id}'"
        else:
            res.gesture, res.reason = best.id, "accepted"
        return res

    # ---- diagnostics -------------------------------------------------------------
    def collisions(self) -> list[tuple[str, str, float]]:
        """Pairs of gestures that overlap: fraction of the samples of one
        gesture that would pass the acceptance limit of the other."""
        out = []
        for a in self.models:
            for b in self.models:
                if a is b or a.hands != b.hands:
                    continue
                inside = sum(b.distance_to(v) <= b.limit for v in a.samples) / len(a.samples)
                if inside > 0:
                    out.append((a.id, b.id, float(inside)))
        return out

    def leave_one_out(self) -> dict[str, tuple[int, int, int]]:
        """Classify every sample against a classifier built without it.
        Returns gesture -> (correct, wrong, rejected)."""
        report = {}
        for idx, m in enumerate(self.models):
            ok = wrong = rejected = 0
            if len(m.samples) < 2:
                report[m.id] = (0, 0, len(m.samples))
                continue
            for j in range(len(m.samples)):
                others = [
                    GestureModel(o.id, o.hands, o.handedness, o.sensitivity,
                                 np.delete(o.samples, j, axis=0) if o is m else o.samples)
                    for o in self.models
                ]
                clf = ExampleClassifier(others, self.negatives)
                res = clf.match_vector(m.hands, m.samples[j])
                if res.gesture == m.id:
                    ok += 1
                elif res.gesture is None:
                    rejected += 1
                else:
                    wrong += 1
            report[m.id] = (ok, wrong, rejected)
        return report


def similarity(d: float, limit: float) -> float:
    if limit <= 0:
        return 0.0
    return float(np.clip(1.0 - d / (2.0 * limit), 0.0, 1.0))


def expected_dim(hands: int) -> int:
    return SINGLE_DIM if hands == 1 else PAIR_DIM
