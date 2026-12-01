"""Interpretable squat / push-up / plank scoring rules (v0.1).

All thresholds are initial values and must be calibrated with coaches and real
data before shipping. The code is intentionally dependency-free (numpy only)
so it can be ported to Dart/Kotlin/Swift later.
"""

from __future__ import annotations

import math
from typing import Iterable

import numpy as np

from .geometry import (
    angle,
    distance,
    fppa,
    line_angle_from_vertical,
    midpoint,
    moving_average,
)
from .phase import RepWindow, assign_sets, segment_hold, segment_reps
from .types import KP, Check, PoseFrame, PoseSequence, Rep, Report

# ---------------------------------------------------------------------------
# thresholds & weights (v0.1; coach review required)
# ---------------------------------------------------------------------------

SQUAT_WEIGHTS = {"depth": 35.0, "torso": 25.0, "tempo": 20.0, "balance": 20.0}
SQUAT_THRESHOLDS = {
    "depth_warn_min": 50.0,
    "depth_pass_min": 80.0,
    "depth_pass_max": 105.0,
    "depth_warn_max": 115.0,
    "torso_pass_max": 40.0,
    "torso_warn_max": 50.0,
    "tempo_pass_lo": 1.2,
    "tempo_pass_hi": 3.0,
    "tempo_warn_lo": 0.8,
    "tempo_warn_hi": 4.0,
}
# Independent full-squat profile: deep bottom is the target, not a fault.
# Provisional; must be coached/reviewed separately from the parallel standard.
SQUAT_FULL_THRESHOLDS = {
    **SQUAT_THRESHOLDS,
    "depth_warn_min": 20.0,
    "depth_pass_min": 30.0,
    "depth_pass_max": 80.0,
    "depth_warn_max": 100.0,
    "torso_pass_max": 50.0,
    "torso_warn_max": 60.0,
}
SQUAT_FRONT_WEIGHTS = {"valgus": 60.0, "symmetry": 40.0}
PUSHUP_WEIGHTS = {"depth": 35.0, "body_line": 35.0, "hand": 10.0, "tempo": 20.0}
PLANK_WEIGHTS = {"body_line": 45.0, "shoulder": 20.0, "head": 15.0, "stability": 20.0}
LUNGE_WEIGHTS = {"depth": 30.0, "torso": 20.0, "knee": 25.0, "step": 15.0, "balance": 10.0}

SEVERITY = {"pass": 0.0, "warning": 0.4, "fail": 1.0, "not_assessed": 0.0}

GRADE_BANDS = ((90.0, "优秀"), (75.0, "良好"), (60.0, "合格"), (0.0, "需改进"))


def grade_for(score: float | None) -> str:
    if score is None:
        return "未评估"
    for lo, name in GRADE_BANDS:
        if score >= lo:
            return name
    return "需改进"


def _finite(v: float | None) -> bool:
    return v is not None and np.isfinite(v)


def _status_max(v: float, pass_max: float, warn_max: float) -> str:
    if not _finite(v):
        return "not_assessed"
    if v <= pass_max:
        return "pass"
    if v <= warn_max:
        return "warning"
    return "fail"


def _status_min(v: float, pass_min: float, warn_min: float) -> str:
    if not _finite(v):
        return "not_assessed"
    if v >= pass_min:
        return "pass"
    if v >= warn_min:
        return "warning"
    return "fail"


def _status_range(v: float, pass_lo: float, pass_hi: float, warn_lo: float, warn_hi: float) -> str:
    if not _finite(v):
        return "not_assessed"
    if pass_lo <= v <= pass_hi:
        return "pass"
    if warn_lo <= v <= warn_hi:
        return "warning"
    return "fail"


def _make_check(
    code: str,
    label: str,
    status: str,
    value: float | None,
    unit: str,
    target: str,
    weight: float,
    message: str,
    *,
    priority: int = 1,
    reason: str | None = None,
) -> Check:
    return Check(
        code=code,
        label=label,
        status=status,
        value=None if not _finite(value) else float(value),
        unit=unit,
        target=target,
        weight=weight,
        severity=SEVERITY[status],
        message=message if status != "not_assessed" else (reason or "关键点置信度不足或机位不满足，本次未评估"),
        priority=priority,
        assessed=status != "not_assessed",
    )


def _score(checks: Iterable[Check]) -> tuple[float, float]:
    checks = list(checks)
    assessed = [c for c in checks if c.assessed]
    denom = sum(c.weight for c in assessed)
    if denom <= 0:
        return 0.0, 0.0
    deduction = sum(c.weight * c.severity for c in assessed)
    score = max(0.0, min(100.0, 100.0 - deduction / denom * 100.0))
    coverage = denom / sum(c.weight for c in checks) if checks else 0.0
    return score, coverage


def _mean_conf(frame: PoseFrame, names: Iterable[str]) -> float:
    idx = [KP[n] for n in names]
    vals = frame.conf[idx]
    vals = vals[np.isfinite(vals)]
    return float(np.mean(vals)) if vals.size else 0.0


def _mid(frame: PoseFrame, a: str, b: str) -> np.ndarray:
    return midpoint(frame.xy[KP[a]], frame.xy[KP[b]])


def _knee_angles(seq: PoseSequence) -> np.ndarray:
    out = np.full(seq.n, np.nan, dtype=float)
    for i, f in enumerate(seq.frames):
        vals = []
        for side in ("left", "right"):
            vals.append(angle(f.xy[KP[f"{side}_hip"]], f.xy[KP[f"{side}_knee"]], f.xy[KP[f"{side}_ankle"]]))
        vals = [v for v in vals if np.isfinite(v)]
        if vals:
            out[i] = float(np.mean(vals))
    return out


def _elbow_angles(seq: PoseSequence) -> np.ndarray:
    out = np.full(seq.n, np.nan, dtype=float)
    for i, f in enumerate(seq.frames):
        vals = []
        for side in ("left", "right"):
            vals.append(angle(f.xy[KP[f"{side}_shoulder"]], f.xy[KP[f"{side}_elbow"]], f.xy[KP[f"{side}_wrist"]]))
        vals = [v for v in vals if np.isfinite(v)]
        if vals:
            out[i] = float(np.mean(vals))
    return out


def _leg_height_signal(seq: PoseSequence) -> np.ndarray:
    """Hip-to-ankle vertical distance / torso length.

    Frontal-view squats barely change the 2D knee angle (the knee travels
    mostly in depth), so the frontal check uses leg height for phase
    segmentation instead. Standing ~1.0, bottom ~0.6-0.8.
    """
    out = np.full(seq.n, np.nan, dtype=float)
    for i, f in enumerate(seq.frames):
        shoulder = _mid(f, "left_shoulder", "right_shoulder")
        hip = _mid(f, "left_hip", "right_hip")
        ankle = _mid(f, "left_ankle", "right_ankle")
        torso = distance(shoulder, hip)
        if torso > 1e-6:
            out[i] = (ankle[1] - hip[1]) / torso
    return out


def _body_line_angle(frame: PoseFrame) -> float:
    shoulder = _mid(frame, "left_shoulder", "right_shoulder")
    hip = _mid(frame, "left_hip", "right_hip")
    ankle = _mid(frame, "left_ankle", "right_ankle")
    return angle(shoulder, hip, ankle)


def _shoulder_width(frame: PoseFrame) -> float:
    return distance(frame.xy[KP["left_shoulder"]], frame.xy[KP["right_shoulder"]])


# ---------------------------------------------------------------------------
# squat
# ---------------------------------------------------------------------------


def assess_squat(
    seq: PoseSequence,
    *,
    min_coverage: float = 0.6,
    thresholds: dict | None = None,
    depth_profile: str = "parallel",
) -> Report:
    if depth_profile not in {"parallel", "full"}:
        raise ValueError(f"unknown depth_profile: {depth_profile}")
    base = SQUAT_FULL_THRESHOLDS if depth_profile == "full" else SQUAT_THRESHOLDS
    cfg = {**base, **(thresholds or {})}
    if seq.view == "front":
        return assess_squat_front(seq)

    knee = _knee_angles(seq)
    windows = segment_reps(knee, seq.fps, high=160.0, low=110.0, down_enter=150.0, min_duration=0.8)
    reps: list[Rep] = []
    for idx, w in enumerate(windows, start=1):
        f = seq.frames[w.bottom_idx]
        depth = float(knee[w.bottom_idx])
        shoulder = _mid(f, "left_shoulder", "right_shoulder")
        hip = _mid(f, "left_hip", "right_hip")
        lean = line_angle_from_vertical(shoulder, hip)

        # hip horizontal range across the rep / shoulder width
        hip_xs = []
        ankle_xs = []
        for k in range(w.start_idx, w.end_idx + 1):
            h = _mid(seq.frames[k], "left_hip", "right_hip")
            a = _mid(seq.frames[k], "left_ankle", "right_ankle")
            hip_xs.append(float(h[0]))
            ankle_xs.append(float(a[0]))
        # Measure hip sway relative to the feet, not the image. This cancels
        # camera pan/translation; absolute image-x range would flag every
        # handheld clip as "unstable".
        rel_x = np.array(hip_xs, dtype=float) - np.array(ankle_xs, dtype=float)
        rel_smooth = moving_average(rel_x, 5)
        sw = max(1e-6, np.nanmedian([_shoulder_width(seq.frames[k]) for k in range(w.start_idx, w.end_idx + 1)]))
        balance = float(np.nanmax(rel_smooth) - np.nanmin(rel_smooth)) / sw if hip_xs else float("nan")
        tempo = w.bottom_t - w.start_t

        if not _finite(depth):
            depth_status = "not_assessed"
        elif depth < cfg["depth_warn_min"]:
            depth_status = "fail"
        elif depth < cfg["depth_pass_min"]:
            depth_status = "warning"
        else:
            depth_status = _status_range(
                depth,
                cfg["depth_pass_min"],
                cfg["depth_pass_max"],
                cfg["depth_pass_max"],
                cfg["depth_warn_max"],
            )
        depth_msg = (
            "蹲得过深，按标准回到大腿平行"
            if _finite(depth) and depth < cfg["depth_pass_min"]
            else "再蹲深一点，让大腿接近平行"
        )
        checks = [
            _make_check(
                "SQUAT_DEPTH",
                "下蹲深度",
                depth_status,
                depth,
                "°",
                f"膝角 {cfg['depth_pass_min']:.0f}–{cfg['depth_pass_max']:.0f}°（大腿约平行）",
                SQUAT_WEIGHTS["depth"],
                depth_msg,
                priority=0,
            ),
            _make_check(
                "SQUAT_TORSO",
                "躯干前倾",
                _status_max(lean, cfg["torso_pass_max"], cfg["torso_warn_max"]),
                lean,
                "°",
                f"≤{cfg['torso_pass_max']:.0f}°",
                SQUAT_WEIGHTS["torso"],
                "胸口抬起来，减少躯干前倾",
                priority=0,
            ),
            _make_check(
                "SQUAT_TEMPO",
                "下蹲节奏",
                _status_range(
                    tempo,
                    cfg["tempo_pass_lo"],
                    cfg["tempo_pass_hi"],
                    cfg["tempo_warn_lo"],
                    cfg["tempo_warn_hi"],
                ),
                tempo,
                "s",
                f"{cfg['tempo_pass_lo']:.1f}–{cfg['tempo_pass_hi']:.1f} s",
                SQUAT_WEIGHTS["tempo"],
                "慢一点下，控制住",
                priority=1,
            ),
            _make_check(
                "SQUAT_BALANCE",
                "前后平衡",
                "not_assessed",
                balance,
                "ratio",
                "≤0.08 肩宽",
                SQUAT_WEIGHTS["balance"],
                "踩稳，别前后晃",
                priority=1,
                reason="2D 侧面无法区分正常髋后移与失衡；暂不评估，改用正面/足部接触检查",
            ),
        ]
        conf = _mean_conf(
            f,
            [
                "left_shoulder",
                "right_shoulder",
                "left_hip",
                "right_hip",
                "left_knee",
                "right_knee",
                "left_ankle",
                "right_ankle",
            ],
        )
        score, cov = _score(checks)
        if cov < min_coverage:
            score = 0.0
        reps.append(
            Rep(
                index=idx,
                start_t=w.start_t,
                end_t=w.end_t,
                bottom_t=w.bottom_t,
                score=score,
                confidence=conf,
                checks=checks,
                metrics={"knee_angle": depth, "torso_lean": lean, "tempo": tempo, "balance": balance, "coverage": cov},
            )
        )

    assign_sets(reps)
    report = _build_report("squat", seq.view, reps, seq, min_coverage)
    report.meta["depth_profile"] = depth_profile
    return report


def assess_squat_front(seq: PoseSequence) -> Report:
    """Frontal quick check: valgus + left/right symmetry (separate score)."""
    # Frontal rep segmentation uses leg height, not knee angle: in a frontal
    # view the 2D knee angle is heavily foreshortened.
    leg_height = _leg_height_signal(seq)
    valid = leg_height[np.isfinite(leg_height)]
    if valid.size < 5:
        return _build_report("squat-front", seq.view, [], seq, 0.6)
    hi = float(np.percentile(valid, 85))
    lo = float(np.percentile(valid, 10))
    if hi - lo < 0.15:
        return _build_report("squat-front", seq.view, [], seq, 0.6)
    windows = segment_reps(
        leg_height,
        seq.fps,
        high=hi * 0.95,
        low=lo + 0.10 * (hi - lo),
        down_enter=hi * 0.85,
        min_duration=0.8,
        min_prominence=0.12,
    )
    reps: list[Rep] = []
    for idx, w in enumerate(windows, start=1):
        f = seq.frames[w.bottom_idx]
        l_angle = angle(f.xy[KP["left_hip"]], f.xy[KP["left_knee"]], f.xy[KP["left_ankle"]])
        r_angle = angle(f.xy[KP["right_hip"]], f.xy[KP["right_knee"]], f.xy[KP["right_ankle"]])
        l_fppa = fppa(f.xy[KP["left_hip"]], f.xy[KP["left_knee"]], f.xy[KP["left_ankle"]])
        r_fppa = fppa(f.xy[KP["right_hip"]], f.xy[KP["right_knee"]], f.xy[KP["right_ankle"]])
        valgus = float(np.nanmin([l_fppa, r_fppa]))
        sym = abs(l_angle - r_angle)

        checks = [
            _make_check(
                "SQUAT_VALGUS",
                "膝外翻（正面）",
                _status_min(valgus, 170.0, 160.0),
                valgus,
                "°",
                "FPPA ≥170°",
                SQUAT_FRONT_WEIGHTS["valgus"],
                "起身时膝盖往外推，对准小脚趾方向",
                priority=0,
            ),
            _make_check(
                "SQUAT_SYMMETRY",
                "左右对称",
                _status_max(sym, 8.0, 12.0),
                sym,
                "°",
                "≤8°",
                SQUAT_FRONT_WEIGHTS["symmetry"],
                "两侧发力不均，注意弱侧",
                priority=1,
            ),
        ]
        conf = _mean_conf(f, ["left_hip", "right_hip", "left_knee", "right_knee", "left_ankle", "right_ankle"])
        score, cov = _score(checks)
        reps.append(
            Rep(
                index=idx,
                start_t=w.start_t,
                end_t=w.end_t,
                bottom_t=w.bottom_t,
                score=score,
                confidence=conf,
                checks=checks,
                metrics={"fppa_left": l_fppa, "fppa_right": r_fppa, "symmetry": sym, "coverage": cov},
            )
        )
    return _build_front_report(reps, seq)


def _build_front_report(reps: list[Rep], seq: PoseSequence) -> Report:
    """Frontal checks are experimental: keep the checks, suppress the score."""
    report = _build_report("squat-front", seq.view, reps, seq, 0.6)
    report.score = None
    report.grade = "实验功能"
    report.summary = "正面检查为实验功能，不给出总分；FPPA 仅供参考，不随 MVP 上线。"
    report.meta["experimental"] = True
    return report


# ---------------------------------------------------------------------------
# push-up
# ---------------------------------------------------------------------------


def assess_pushup(seq: PoseSequence) -> Report:
    elbow = _elbow_angles(seq)
    windows = segment_reps(elbow, seq.fps, high=160.0, low=100.0, down_enter=140.0, min_duration=0.7)
    reps: list[Rep] = []
    for idx, w in enumerate(windows, start=1):
        f = seq.frames[w.bottom_idx]
        # Hand placement is judged at the top of the rep, where the shoulder
        # should stack over the wrist. At the bottom the shoulder legitimately
        # travels behind the hands.
        top_idx = max(range(max(0, w.start_idx - 30), w.start_idx + 1), key=lambda k: elbow[k] if np.isfinite(elbow[k]) else -1)
        top = seq.frames[top_idx]
        depth = float(elbow[w.bottom_idx])
        body = _body_line_angle(f)
        sw = max(1e-6, _shoulder_width(top))
        hand_offsets = []
        for side in ("left", "right"):
            hand_offsets.append(abs(float(top.xy[KP[f"{side}_wrist"]][0] - top.xy[KP[f"{side}_shoulder"]][0])) / sw)
        hand = float(np.mean(hand_offsets))
        tempo = w.bottom_t - w.start_t

        checks = [
            _make_check(
                "PUSHUP_DEPTH",
                "下放深度",
                _status_range(depth, 80.0, 100.0, 70.0, 110.0),
                depth,
                "°",
                "肘角 80–100°",
                PUSHUP_WEIGHTS["depth"],
                "胸口再低一点",
                priority=0,
            ),
            _make_check(
                "PUSHUP_BODY_LINE",
                "身体成直线",
                _status_min(body, 165.0, 155.0),
                body,
                "°",
                "≥165°",
                PUSHUP_WEIGHTS["body_line"],
                "收紧核心，别塌腰/撅臀",
                priority=0,
            ),
            _make_check(
                "PUSHUP_HAND",
                "手位",
                _status_max(hand, 0.15, 0.30),
                hand,
                "ratio",
                "≤0.15 肩宽",
                PUSHUP_WEIGHTS["hand"],
                "手放到肩膀下面",
                priority=1,
            ),
            _make_check(
                "PUSHUP_TEMPO",
                "下放节奏",
                _status_range(tempo, 1.0, 3.0, 0.7, 4.0),
                tempo,
                "s",
                "1.0–3.0 s",
                PUSHUP_WEIGHTS["tempo"],
                "慢一点下",
                priority=1,
            ),
        ]
        conf = _mean_conf(
            f,
            [
                "left_shoulder",
                "right_shoulder",
                "left_elbow",
                "right_elbow",
                "left_wrist",
                "right_wrist",
                "left_hip",
                "right_hip",
                "left_ankle",
                "right_ankle",
            ],
        )
        score, cov = _score(checks)
        reps.append(
            Rep(
                index=idx,
                start_t=w.start_t,
                end_t=w.end_t,
                bottom_t=w.bottom_t,
                score=score,
                confidence=conf,
                checks=checks,
                metrics={"elbow_angle": depth, "body_line": body, "hand_offset": hand, "tempo": tempo, "coverage": cov},
            )
        )
    return _build_report("pushup", seq.view, reps, seq, 0.6)


# ---------------------------------------------------------------------------
# plank
# ---------------------------------------------------------------------------


def assess_plank(seq: PoseSequence) -> Report:
    body = np.array([_body_line_angle(f) for f in seq.frames], dtype=float)
    body_s = moving_average(body, 9)
    # Detect "is the person in a plank position at all" with a loose gate;
    # the strict body-line check below is what scores the quality. Using the
    # strict gate here would turn every sagging plank into "no valid hold".
    hold = segment_hold(body_s, seq.fps, good=130.0, bad=110.0, min_hold=1.0)
    if hold is None:
        return Report(
            exercise="plank",
            view=seq.view,
            reps=[],
            score=None,
            grade="未评估",
            coverage=0.0,
            top_issues=[],
            summary="没有检测到有效保持；请让肩-髋-踝成直线并保持 1 秒以上。",
        )

    start_t, end_t = hold
    s = int(round(start_t * seq.fps))
    e = int(round(end_t * seq.fps))
    mid = seq.frames[(s + e) // 2]

    body_med = float(np.nanmedian(body[s : e + 1]))
    shoulder_offsets = []
    head_angles = []
    hip_ys = []
    torso_lens = []
    for f in seq.frames[s : e + 1]:
        sw = max(1e-6, _shoulder_width(f))
        shoulder_offsets.append(abs(float(f.xy[KP["left_shoulder"]][0] - f.xy[KP["left_elbow"]][0])) / sw)
        head = angle(f.xy[KP["left_ear"]], f.xy[KP["left_shoulder"]], f.xy[KP["left_hip"]])
        head_angles.append(head)
        h = _mid(f, "left_hip", "right_hip")
        hip_ys.append(float(h[1]))
        torso_lens.append(distance(_mid(f, "left_shoulder", "right_shoulder"), h))
    shoulder = float(np.nanmedian(shoulder_offsets))
    head = float(np.nanmedian(head_angles))
    stability = (max(hip_ys) - min(hip_ys)) / max(1e-6, float(np.nanmedian(torso_lens)))

    checks = [
        _make_check(
            "PLANK_BODY_LINE",
            "身体成直线",
            _status_min(body_med, 170.0, 160.0),
            body_med,
            "°",
            "≥170°",
            PLANK_WEIGHTS["body_line"],
            "收紧核心，臀部放平",
            priority=0,
        ),
        _make_check(
            "PLANK_SHOULDER",
            "肩肘位置",
            _status_max(shoulder, 0.15, 0.30),
            shoulder,
            "ratio",
            "≤0.15 肩宽",
            PLANK_WEIGHTS["shoulder"],
            "肩膀放到肘上方",
            priority=0,
        ),
        _make_check(
            "PLANK_HEAD",
            "头颈中立",
            _status_range(head, 75.0, 105.0, 60.0, 120.0),
            head,
            "°",
            "75–105°（耳-肩-髋）",
            PLANK_WEIGHTS["head"],
            "眼睛看地面，别抬头/低头",
            priority=1,
        ),
        _make_check(
            "PLANK_STABILITY",
            "稳定性",
            _status_max(stability, 0.03, 0.06),
            stability,
            "ratio",
            "≤0.03 躯干长",
            PLANK_WEIGHTS["stability"],
            "踩稳，别晃",
            priority=1,
        ),
    ]
    score, cov = _score(checks)
    conf = _mean_conf(
        mid,
        ["left_shoulder", "right_shoulder", "left_elbow", "right_elbow", "left_hip", "right_hip", "left_ankle", "right_ankle"],
    )
    rep = Rep(
        index=1,
        start_t=start_t,
        end_t=end_t,
        bottom_t=start_t,
        score=score,
        confidence=conf,
        checks=checks,
        metrics={"body_line": body_med, "shoulder_offset": shoulder, "head_angle": head, "stability": stability, "coverage": cov},
    )
    rep.metrics["hold_seconds"] = end_t - start_t
    return _build_report("plank", seq.view, [rep], seq, 0.6)


# ---------------------------------------------------------------------------
# lunge
# ---------------------------------------------------------------------------


def _lunge_knee_angle(frame: PoseFrame, side: str) -> float:
    return angle(frame.xy[KP[f"{side}_hip"]], frame.xy[KP[f"{side}_knee"]], frame.xy[KP[f"{side}_ankle"]])


def assess_lunge(seq: PoseSequence) -> Report:
    front = str(seq.meta.get("front_leg", "left"))
    if front not in {"left", "right"}:
        front = "left"
    rear = "right" if front == "left" else "left"

    knee = np.array([_lunge_knee_angle(f, front) for f in seq.frames], dtype=float)
    windows = segment_reps(knee, seq.fps, high=160.0, low=110.0, down_enter=150.0, min_duration=0.8)
    reps: list[Rep] = []
    for idx, w in enumerate(windows, start=1):
        f = seq.frames[w.bottom_idx]
        depth = float(knee[w.bottom_idx])
        shoulder = _mid(f, "left_shoulder", "right_shoulder")
        hip = _mid(f, "left_hip", "right_hip")
        lean = line_angle_from_vertical(shoulder, hip)

        front_ankle = f.xy[KP[f"{front}_ankle"]]
        rear_ankle = f.xy[KP[f"{rear}_ankle"]]
        front_hip = f.xy[KP[f"{front}_hip"]]
        leg_len = max(1e-6, distance(front_hip, front_ankle))
        step = distance(front_ankle, rear_ankle) / leg_len

        sw = max(1e-6, _shoulder_width(f))
        ankle_xs = []
        hip_xs = []
        for k in range(w.start_idx, w.end_idx + 1):
            h = _mid(seq.frames[k], "left_hip", "right_hip")
            a = seq.frames[k].xy[KP[f"{front}_ankle"]]
            hip_xs.append(float(h[0]))
            ankle_xs.append(float(a[0]))
        rel = np.array(hip_xs) - np.array(ankle_xs)
        rel_smooth = moving_average(rel, 5)
        balance = float(np.nanmax(rel_smooth) - np.nanmin(rel_smooth)) / sw

        # Knee tracking is only meaningful from a true frontal view. A
        # side-front camera cannot measure frontal-plane knee position
        # reliably, so it is reported as not_assessed instead of guessed.
        if seq.view == "front":
            hx = float(f.xy[KP[f"{front}_hip"]][0])
            kx = float(f.xy[KP[f"{front}_knee"]][0])
            ax = float(front_ankle[0])
            denom = abs(ax - hx)
            track = (kx - min(hx, ax)) / denom if denom > 1e-6 else float("nan")
            knee_status = _status_range(track, 0.15, 0.85, 0.0, 1.0)
        else:
            track = float("nan")
            knee_status = "not_assessed"

        checks = [
            _make_check(
                "LUNGE_DEPTH",
                "前腿深度",
                _status_range(depth, 85.0, 100.0, 80.0, 110.0),
                depth,
                "°",
                "前膝 85–100°",
                LUNGE_WEIGHTS["depth"],
                "再往下沉一点，前腿到约 90°",
                priority=0,
            ),
            _make_check(
                "LUNGE_TORSO",
                "躯干前倾",
                _status_max(lean, 15.0, 25.0),
                lean,
                "°",
                "≤15°",
                LUNGE_WEIGHTS["torso"],
                "上身立起来，别往前趴",
                priority=0,
            ),
            _make_check(
                "LUNGE_KNEE",
                "前膝轨迹",
                knee_status,
                track,
                "ratio",
                "膝在髋-踝之间",
                LUNGE_WEIGHTS["knee"],
                "前膝对准脚尖，别向内夹",
                priority=0,
            ),
            _make_check(
                "LUNGE_STEP",
                "步长",
                _status_range(step, 0.55, 0.85, 0.45, 1.0),
                step,
                "ratio",
                "0.55–0.85 腿长",
                LUNGE_WEIGHTS["step"],
                "往前/往后迈一点，让前膝在脚踝附近",
                priority=1,
            ),
            _make_check(
                "LUNGE_BALANCE",
                "前后平衡",
                "not_assessed",
                balance,
                "ratio",
                "≤0.10 肩宽",
                LUNGE_WEIGHTS["balance"],
                "踩稳前脚，别前后晃",
                priority=1,
                reason="2D 侧前无法区分正常重心转移与失衡；暂不评估",
            ),
        ]
        conf = _mean_conf(
            f,
            [
                f"{front}_hip",
                f"{front}_knee",
                f"{front}_ankle",
                f"{rear}_hip",
                f"{rear}_knee",
                f"{rear}_ankle",
                "left_shoulder",
                "right_shoulder",
            ],
        )
        score, cov = _score(checks)
        reps.append(
            Rep(
                index=idx,
                start_t=w.start_t,
                end_t=w.end_t,
                bottom_t=w.bottom_t,
                score=score,
                confidence=conf,
                checks=checks,
                metrics={
                    "front_knee": depth,
                    "torso_lean": lean,
                    "knee_track": track,
                    "step": step,
                    "balance": balance,
                    "coverage": cov,
                },
            )
        )
    return _build_report("lunge", seq.view, reps, seq, 0.6)


# ---------------------------------------------------------------------------
# report aggregation
# ---------------------------------------------------------------------------


def _build_report(exercise: str, view: str, reps: list[Rep], seq: PoseSequence, min_coverage: float) -> Report:
    if not reps:
        return Report(
            exercise=exercise,
            view=view,
            reps=[],
            score=None,
            grade="未评估",
            coverage=0.0,
            top_issues=[],
            summary="没有检测到完整动作。请确认全身入镜、光线充足，并按引导完成一次完整动作。",
            meta={"synthetic": bool(seq.meta.get("synthetic")), "fps": seq.fps, "frames": seq.n},
        )

    valid = [r for r in reps if r.confidence >= 0.5 and r.metrics.get("coverage", 0.0) >= min_coverage]
    if valid:
        wsum = sum(r.confidence for r in valid)
        score = sum(r.score * r.confidence for r in valid) / max(1e-9, wsum)
    else:
        score = None

    coverage = float(np.mean([r.metrics.get("coverage", 0.0) for r in reps]))
    issues: dict[str, Check] = {}
    for r in reps:
        for c in r.issues:
            prev = issues.get(c.code)
            if prev is None or c.weight * c.severity > prev.weight * prev.severity:
                issues[c.code] = c
    top = sorted(issues.values(), key=lambda c: (c.priority, -(c.weight * c.severity), -c.weight))[:2]

    if score is None:
        summary = "本次拍摄质量不足，未给出总分。请按机位引导调整后重试。"
    elif top:
        summary = f"{score:.0f} 分 · 先改：{top[0].message}"
    else:
        summary = f"{score:.0f} 分 · 动作整体到位，保持。"

    return Report(
        exercise=exercise,
        view=view,
        reps=reps,
        score=score,
        grade=grade_for(score),
        coverage=coverage,
        top_issues=top,
        summary=summary,
        meta={"synthetic": bool(seq.meta.get("synthetic")), "fps": seq.fps, "frames": seq.n, "front_leg": seq.meta.get("front_leg", "left")},
    )

