"""Core data types for the FormCoach rule engine prototype."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import numpy as np


# COCO-17 keypoint order used by YOLO26-pose.
KP = {
    "nose": 0,
    "left_eye": 1,
    "right_eye": 2,
    "left_ear": 3,
    "right_ear": 4,
    "left_shoulder": 5,
    "right_shoulder": 6,
    "left_elbow": 7,
    "right_elbow": 8,
    "left_wrist": 9,
    "right_wrist": 10,
    "left_hip": 11,
    "right_hip": 12,
    "left_knee": 13,
    "right_knee": 14,
    "left_ankle": 15,
    "right_ankle": 16,
}

NUM_KP = 17


@dataclass
class PoseFrame:
    """One frame of pose output.

    xy: (17, 2) normalized image coordinates (0..1), y down.
    conf: (17,) keypoint confidence in [0, 1].
    """

    t: float
    xy: np.ndarray
    conf: np.ndarray

    def __post_init__(self) -> None:
        self.xy = np.asarray(self.xy, dtype=float)
        self.conf = np.asarray(self.conf, dtype=float)
        if self.xy.shape != (NUM_KP, 2):
            raise ValueError(f"xy must be ({NUM_KP}, 2), got {self.xy.shape}")
        if self.conf.shape != (NUM_KP,):
            raise ValueError(f"conf must be ({NUM_KP},), got {self.conf.shape}")


@dataclass
class PoseSequence:
    """A short clip (one set / one hold)."""

    frames: list[PoseFrame]
    fps: float = 30.0
    view: str = "side"  # side | front | side-front
    exercise: str = "squat"
    meta: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.fps <= 0:
            raise ValueError("fps must be > 0")
        if self.view not in {"side", "front", "side-front"}:
            raise ValueError(f"unknown view: {self.view}")

    @property
    def n(self) -> int:
        return len(self.frames)

    @property
    def times(self) -> np.ndarray:
        return np.array([f.t for f in self.frames], dtype=float)

    def angle_series(self, a: str, b: str, c: str) -> np.ndarray:
        from .geometry import angle

        out = np.full(self.n, np.nan, dtype=float)
        for i, f in enumerate(self.frames):
            out[i] = angle(f.xy[KP[a]], f.xy[KP[b]], f.xy[KP[c]])
        return out


@dataclass
class Check:
    code: str
    label: str
    status: str  # pass | warning | fail | not_assessed
    value: float | None
    unit: str
    target: str
    weight: float
    severity: float
    message: str
    priority: int = 1  # 0 = safety/amplitude, 1 = tempo/stability
    assessed: bool = True

    @property
    def deduction(self) -> float:
        return self.weight * self.severity if self.assessed else 0.0

    def as_dict(self) -> dict[str, Any]:
        return {
            "code": self.code,
            "label": self.label,
            "status": self.status,
            "value": None if self.value is None else round(float(self.value), 3),
            "unit": self.unit,
            "target": self.target,
            "weight": self.weight,
            "severity": self.severity,
            "deduction": round(float(self.deduction), 3),
            "message": self.message,
            "priority": self.priority,
            "assessed": self.assessed,
        }


@dataclass
class Rep:
    index: int
    start_t: float
    end_t: float
    bottom_t: float
    score: float
    confidence: float
    checks: list[Check]
    metrics: dict[str, float]
    set_index: int = 0

    @property
    def issues(self) -> list[Check]:
        return [c for c in self.checks if c.assessed and c.status in {"warning", "fail"}]

    def as_dict(self) -> dict[str, Any]:
        return {
            "index": self.index,
            "set_index": self.set_index,
            "start_t": round(self.start_t, 3),
            "end_t": round(self.end_t, 3),
            "bottom_t": round(self.bottom_t, 3),
            "score": round(self.score, 1),
            "confidence": round(self.confidence, 3),
            "metrics": {k: round(float(v), 3) for k, v in self.metrics.items()},
            "checks": [c.as_dict() for c in self.checks],
            "issues": [c.code for c in self.issues],
        }


@dataclass
class Report:
    exercise: str
    view: str
    reps: list[Rep]
    score: float | None
    grade: str
    coverage: float
    top_issues: list[Check]
    summary: str
    meta: dict[str, Any] = field(default_factory=dict)

    @property
    def valid_reps(self) -> int:
        return sum(1 for r in self.reps if r.confidence >= 0.5 and r.score > 0)

    def as_dict(self) -> dict[str, Any]:
        return {
            "exercise": self.exercise,
            "view": self.view,
            "score": None if self.score is None else round(self.score, 1),
            "grade": self.grade,
            "coverage": round(self.coverage, 3),
            "summary": self.summary,
            "valid_reps": self.valid_reps,
            "reps": [r.as_dict() for r in self.reps],
            "top_issues": [c.as_dict() for c in self.top_issues],
            "meta": self.meta,
        }
