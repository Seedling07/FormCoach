"""Cheap, explainable pre-checks before scoring.

These are not a substitute for the user's explicit choice; they are a safety
net. A clip that looks like a front view or an overhead squat should not be
silently scored with side-view/bodyweight thresholds.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .geometry import distance, midpoint
from .types import KP, PoseSequence


@dataclass
class GuardrailResult:
    view: str  # side | front | side-front | unknown
    shoulder_ratio: float
    overhead_fraction: float
    overhead: bool
    issues: list[str]

    @property
    def ok(self) -> bool:
        return not self.issues


def estimate_view(seq: PoseSequence) -> tuple[str, float]:
    """Estimate side vs front from shoulder width / torso length.

    Side view compresses shoulder width; front view keeps it wide. This is a
    heuristic, not a measurement: framing, clothing, and arm position matter.
    """
    ratios = []
    for f in seq.frames:
        ls, rs = f.xy[KP["left_shoulder"]], f.xy[KP["right_shoulder"]]
        lh, rh = f.xy[KP["left_hip"]], f.xy[KP["right_hip"]]
        if not (np.isfinite(ls).all() and np.isfinite(rs).all() and np.isfinite(lh).all() and np.isfinite(rh).all()):
            continue
        torso = distance(midpoint(ls, rs), midpoint(lh, rh))
        if torso < 1e-6:
            continue
        ratios.append(distance(ls, rs) / torso)
    if not ratios:
        return "unknown", float("nan")
    ratio = float(np.median(ratios))
    if ratio < 0.35:
        return "side", ratio
    if ratio > 0.45:
        return "front", ratio
    return "side-front", ratio


def overhead_fraction(seq: PoseSequence) -> float:
    """Fraction of frames where both wrists are clearly above both shoulders."""
    flags = []
    for f in seq.frames:
        ls, rs = f.xy[KP["left_shoulder"]], f.xy[KP["right_shoulder"]]
        lw, rw = f.xy[KP["left_wrist"]], f.xy[KP["right_wrist"]]
        lh, rh = f.xy[KP["left_hip"]], f.xy[KP["right_hip"]]
        if not all(np.isfinite(p).all() for p in (ls, rs, lw, rw, lh, rh)):
            continue
        torso = distance(midpoint(ls, rs), midpoint(lh, rh))
        if not np.isfinite(torso) or torso < 1e-6:
            continue
        margin = max(0.01, 0.10 * torso)
        flags.append(bool(lw[1] < ls[1] - margin and rw[1] < rs[1] - margin))
    return float(np.mean(flags)) if flags else 0.0


def check_guardrails(seq: PoseSequence, expected_view: str, expected_variant: str = "bodyweight") -> GuardrailResult:
    view, ratio = estimate_view(seq)
    frac = overhead_fraction(seq)
    overhead = frac >= 0.55
    issues: list[str] = []

    if expected_view == "side" and view == "front":
        issues.append(f"机位看起来是正面（肩宽/躯干长={ratio:.2f}），不是侧面；侧面规则不适用。")
    elif expected_view == "front" and view == "side":
        issues.append(f"机位看起来是侧面（肩宽/躯干长={ratio:.2f}），不是正面；正面规则不适用。")

    if expected_variant == "bodyweight" and overhead:
        issues.append(f"检测到双手过顶（{frac * 100:.0f}% 的帧），疑似过顶深蹲；不适用徒手深蹲阈值。")

    return GuardrailResult(view=view, shoulder_ratio=ratio, overhead_fraction=frac, overhead=overhead, issues=issues)
