"""Synthetic 2D squat sequences for testing the rule engine.

These are not meant to look photorealistic. They produce a plausible side-view
skeleton whose knee angle follows a prescribed curve, so we can test phase
segmentation, angle measurement, scoring, and reporting without a camera or a
trained model.
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np

from .types import KP, NUM_KP, PoseFrame, PoseSequence


def _smoothstep(x: float) -> float:
    x = max(0.0, min(1.0, x))
    return x * x * (3.0 - 2.0 * x)


def _knee_curve(
    reps: list[dict[str, Any]],
    fps: float,
    stand_angle: float,
) -> tuple[np.ndarray, list[dict[str, Any]]]:
    """Build the target knee-angle curve and a frame->rep-parameter map."""
    frames: list[float] = []
    frame_params: list[dict[str, Any]] = []

    def hold(seconds: float, angle: float, params: dict[str, Any] | None = None) -> None:
        n = max(1, int(round(seconds * fps)))
        for _ in range(n):
            frames.append(angle)
            frame_params.append(params or {})

    hold(0.6, stand_angle)
    for rep in reps:
        depth = float(rep.get("depth", 95.0))
        descent = float(rep.get("descent", 1.8))
        ascent = float(rep.get("ascent", 1.4))
        bottom_hold = float(rep.get("bottom_hold", 0.35))
        n_down = max(2, int(round(descent * fps)))
        for i in range(n_down):
            frac = _smoothstep(i / (n_down - 1))
            frames.append(stand_angle + (depth - stand_angle) * frac)
            frame_params.append(rep)
        hold(bottom_hold, depth, rep)
        n_up = max(2, int(round(ascent * fps)))
        for i in range(n_up):
            frac = _smoothstep(i / (n_up - 1))
            frames.append(depth + (stand_angle - depth) * frac)
            frame_params.append(rep)
        hold(float(rep.get("stand_hold", 1.0)), stand_angle, rep)

    return np.array(frames, dtype=float), frame_params


def make_squat_sequence(
    reps: list[dict[str, Any]] | int = 3,
    *,
    fps: float = 30.0,
    stand_angle: float = 170.0,
    torso_lean: float = 30.0,
    balance: float = 0.0,
    noise: float = 0.0015,
    seed: int = 7,
    conf: float = 0.95,
) -> PoseSequence:
    """Create a side-view synthetic squat sequence.

    Each rep dict can override:
      depth (knee angle at bottom), descent, ascent, bottom_hold,
      stand_hold, torso_lean, balance.
    """
    if isinstance(reps, int):
        reps = [{} for _ in range(reps)]

    rng = np.random.default_rng(seed)
    angles, params = _knee_curve(reps, fps, stand_angle)
    n = angles.size

    # Limb lengths and anchor. Coordinates are normalized image units.
    l_thigh = 0.23
    l_shank = 0.23
    ankle = np.array([0.50, 0.10])
    torso_len = 0.25

    out_frames: list[PoseFrame] = []
    for i, theta in enumerate(angles):
        p = params[i]
        lean_bottom = float(p.get("torso_lean", torso_lean))
        sway = float(p.get("balance", balance))
        depth = float(p.get("depth", 95.0))
        bend = 0.0
        if stand_angle > depth:
            bend = max(0.0, min(1.0, (stand_angle - theta) / (stand_angle - depth)))
        lean = 5.0 + (lean_bottom - 5.0) * bend
        lean_rad = math.radians(lean)

        # IK: hip above ankle at distance d, knee forward (+x).
        theta_rad = math.radians(max(1.0, min(179.0, theta)))
        d = math.sqrt(max(1e-9, 2 * l_thigh**2 * (1.0 - math.cos(theta_rad))))
        # `balance` is the desired hip-x range / shoulder width (~0.07).
        amp = sway * 0.07 / 2.0
        dx = amp * math.sin(2 * math.pi * (i / max(1, n - 1)) * 2.0)
        if abs(dx) >= d * 0.95:
            dx = 0.0
        hip_y = ankle[1] + math.sqrt(max(1e-9, d * d - dx * dx))
        hip = np.array([ankle[0] + dx, hip_y])

        mid = (hip + ankle) / 2.0
        dvec = ankle - hip
        dnorm = float(np.linalg.norm(dvec))
        perp = np.array([-dvec[1], dvec[0]]) / max(1e-9, dnorm)
        h = math.sqrt(max(0.0, l_thigh**2 - (dnorm / 2.0) ** 2))
        knee_a = mid + h * perp
        knee_b = mid - h * perp
        knee = knee_a if knee_a[0] >= knee_b[0] else knee_b

        shoulder = hip + np.array([math.sin(lean_rad) * torso_len, -math.cos(lean_rad) * torso_len])
        shoulder_mid = shoulder
        hip_mid = hip

        xy = np.zeros((NUM_KP, 2), dtype=float)
        # Head (above the shoulders; image y grows downward)
        xy[KP["nose"]] = shoulder_mid + np.array([0.025, -0.085])
        xy[KP["left_eye"]] = shoulder_mid + np.array([0.015, -0.095])
        xy[KP["right_eye"]] = shoulder_mid + np.array([0.035, -0.095])
        xy[KP["left_ear"]] = shoulder_mid + np.array([0.005, -0.080])
        xy[KP["right_ear"]] = shoulder_mid + np.array([0.045, -0.080])

        # Shoulders / hips: small lateral offset so left/right are distinct.
        for side, sgn in (("left", -1), ("right", 1)):
            xy[KP[f"{side}_shoulder"]] = shoulder_mid + np.array([sgn * 0.035, 0.0])
            xy[KP[f"{side}_hip"]] = hip_mid + np.array([sgn * 0.030, 0.0])
            xy[KP[f"{side}_knee"]] = knee + np.array([sgn * 0.010, 0.0])
            xy[KP[f"{side}_ankle"]] = ankle + np.array([sgn * 0.012, 0.0])
            # Arms relaxed at the sides, slightly forward when squatting.
            xy[KP[f"{side}_elbow"]] = xy[KP[f"{side}_shoulder"]] + np.array([0.02 - 0.03 * bend, 0.11])
            xy[KP[f"{side}_wrist"]] = xy[KP[f"{side}_elbow"]] + np.array([0.01 - 0.02 * bend, 0.10])

        if noise > 0:
            xy = xy + rng.normal(0.0, noise, size=xy.shape)
        confs = np.clip(rng.normal(conf, 0.01, size=NUM_KP), 0.0, 1.0)

        out_frames.append(PoseFrame(t=i / fps, xy=xy, conf=confs))

    return PoseSequence(
        frames=out_frames,
        fps=fps,
        view="side",
        exercise="squat",
        meta={"synthetic": True, "target_angles": angles.tolist()},
    )


def make_pushup_sequence(
    reps: list[dict[str, Any]] | int = 3,
    *,
    fps: float = 30.0,
    top_angle: float = 170.0,
    noise: float = 0.0012,
    seed: int = 11,
    conf: float = 0.95,
) -> PoseSequence:
    """Side-view synthetic push-up.

    Rep keys: depth (elbow angle), descent, ascent, bottom_hold, stand_hold,
    body_sag (positive = hips toward the floor), hand_offset.
    """
    if isinstance(reps, int):
        reps = [{} for _ in range(reps)]
    rng = np.random.default_rng(seed)
    angles, params = _knee_curve(reps, fps, top_angle)
    n = angles.size

    elbow = np.array([0.40, 0.55])
    base_wrist = np.array([0.390, 0.65])
    out: list[PoseFrame] = []

    for i, theta in enumerate(angles):
        p = params[i]
        sag = float(p.get("body_sag", 0.0))
        hand = float(p.get("hand_offset", 0.0))
        wrist = base_wrist + np.array([hand, 0.0])
        theta_rad = math.radians(max(1.0, min(179.0, theta)))
        vec = wrist - elbow
        # Rotate the forearm vector by the elbow angle to place the shoulder.
        rot = np.array(
            [
                [math.cos(theta_rad), -math.sin(theta_rad)],
                [math.sin(theta_rad), math.cos(theta_rad)],
            ]
        )
        shoulder = elbow + rot @ vec

        torso = 0.20
        hip = shoulder + np.array([torso, 0.0 + sag])
        knee = shoulder + np.array([torso + 0.16, 0.01 + sag * 0.5])
        ankle = shoulder + np.array([torso + 0.34, 0.02])

        xy = np.zeros((NUM_KP, 2), dtype=float)
        xy[KP["nose"]] = shoulder + np.array([-0.10, -0.02])
        xy[KP["left_eye"]] = shoulder + np.array([-0.09, -0.03])
        xy[KP["right_eye"]] = shoulder + np.array([-0.09, -0.01])
        xy[KP["left_ear"]] = shoulder + np.array([-0.06, -0.02])
        xy[KP["right_ear"]] = shoulder + np.array([-0.06, 0.0])

        for side, sgn in (("left", -1), ("right", 1)):
            off = np.array([0.0, sgn * 0.02])
            xy[KP[f"{side}_shoulder"]] = shoulder + off
            xy[KP[f"{side}_elbow"]] = elbow + off
            xy[KP[f"{side}_wrist"]] = wrist + off
            xy[KP[f"{side}_hip"]] = hip + np.array([0.0, sgn * 0.02])
            xy[KP[f"{side}_knee"]] = knee + np.array([0.0, sgn * 0.015])
            xy[KP[f"{side}_ankle"]] = ankle + np.array([0.0, sgn * 0.012])

        if noise > 0:
            xy = xy + rng.normal(0.0, noise, size=xy.shape)
        confs = np.clip(rng.normal(conf, 0.01, size=NUM_KP), 0.0, 1.0)
        out.append(PoseFrame(t=i / fps, xy=xy, conf=confs))

    return PoseSequence(
        frames=out,
        fps=fps,
        view="side",
        exercise="pushup",
        meta={"synthetic": True, "target_angles": angles.tolist()},
    )


def _two_link_knee(
    hip: np.ndarray,
    ankle: np.ndarray,
    l1: float,
    l2: float,
    prefer: str = "forward",
) -> np.ndarray:
    """Solve a 2-link IK; pick the forward or downward knee solution."""
    dvec = ankle - hip
    d = float(np.linalg.norm(dvec))
    d = min(d, l1 + l2 - 1e-6)
    if d < 1e-6:
        return hip.copy()
    mid = (hip + ankle) / 2.0
    h = math.sqrt(max(0.0, l1 * l1 - (d / 2.0) ** 2))
    perp = np.array([-dvec[1], dvec[0]]) / d
    a = mid + h * perp
    b = mid - h * perp
    if prefer == "down":
        return a if a[1] >= b[1] else b
    return a if a[0] >= b[0] else b


def make_lunge_sequence(
    reps: list[dict[str, Any]] | int = 3,
    *,
    fps: float = 30.0,
    front_leg: str = "left",
    step: float = 0.21,
    torso_lean: float = 10.0,
    noise: float = 0.0015,
    seed: int = 31,
    conf: float = 0.95,
) -> PoseSequence:
    """Synthetic side-front lunge.

    Rep keys: depth (front knee angle at bottom), descent, ascent, bottom_hold,
    stand_hold, step, torso_lean.
    """
    if isinstance(reps, int):
        reps = [{} for _ in range(reps)]
    rng = np.random.default_rng(seed)
    angles, params = _knee_curve(reps, fps, 170.0)
    n = angles.size
    front_ankle = np.array([0.40, 0.90])
    rear_ankle = front_ankle + np.array([step, 0.0])
    l_leg = 0.24

    out: list[PoseFrame] = []
    for i, theta in enumerate(angles):
        p = params[i]
        lean_bottom = float(p.get("torso_lean", torso_lean))
        step_i = float(p.get("step", step))
        rear_ankle_i = front_ankle + np.array([step_i, 0.0])
        depth = float(p.get("depth", 95.0))
        bend = max(0.0, min(1.0, (170.0 - theta) / max(1.0, 170.0 - depth)))
        lean = 4.0 + (lean_bottom - 4.0) * bend
        lean_rad = math.radians(lean)

        theta_rad = math.radians(max(1.0, min(179.0, theta)))
        d = math.sqrt(max(1e-9, 2 * l_leg**2 * (1.0 - math.cos(theta_rad))))
        hip_back = 0.10
        hip_y = front_ankle[1] - math.sqrt(max(1e-9, d * d - hip_back**2))
        hip = np.array([front_ankle[0] + hip_back, hip_y])
        front_knee = _two_link_knee(hip, front_ankle, l_leg, l_leg, prefer="forward")
        rear_knee = _two_link_knee(hip, rear_ankle_i, l_leg, l_leg, prefer="down")

        shoulder = hip + np.array([math.sin(lean_rad) * 0.25, -math.cos(lean_rad) * 0.25])
        xy = np.zeros((NUM_KP, 2), dtype=float)
        xy[KP["nose"]] = shoulder + np.array([0.025, -0.085])
        xy[KP["left_eye"]] = shoulder + np.array([0.015, -0.095])
        xy[KP["right_eye"]] = shoulder + np.array([0.035, -0.095])
        xy[KP["left_ear"]] = shoulder + np.array([0.005, -0.080])
        xy[KP["right_ear"]] = shoulder + np.array([0.045, -0.080])

        for side, sgn in (("left", -1), ("right", 1)):
            xy[KP[f"{side}_shoulder"]] = shoulder + np.array([sgn * 0.035, 0.0])
            xy[KP[f"{side}_hip"]] = hip + np.array([sgn * 0.025, 0.0])
            xy[KP[f"{side}_elbow"]] = xy[KP[f"{side}_shoulder"]] + np.array([0.02, 0.11])
            xy[KP[f"{side}_wrist"]] = xy[KP[f"{side}_elbow"]] + np.array([0.01, 0.10])

        front = front_leg if front_leg in {"left", "right"} else "left"
        rear = "right" if front == "left" else "left"
        xy[KP[f"{front}_knee"]] = front_knee + np.array([0.0, 0.01 if front == "left" else -0.01])
        xy[KP[f"{front}_ankle"]] = front_ankle
        xy[KP[f"{rear}_knee"]] = rear_knee + np.array([0.0, 0.01 if rear == "left" else -0.01])
        xy[KP[f"{rear}_ankle"]] = rear_ankle_i

        if noise > 0:
            xy = xy + rng.normal(0.0, noise, size=xy.shape)
        confs = np.clip(rng.normal(conf, 0.01, size=NUM_KP), 0.0, 1.0)
        out.append(PoseFrame(t=i / fps, xy=xy, conf=confs))

    return PoseSequence(
        frames=out,
        fps=fps,
        view="side-front",
        exercise="lunge",
        meta={"synthetic": True, "front_leg": front_leg, "target_angles": angles.tolist()},
    )


def make_plank_sequence(
    seconds: float = 8.0,
    *,
    fps: float = 30.0,
    body_sag: float = 0.0,
    shoulder_offset: float = 0.0,
    sway: float = 0.0,
    noise: float = 0.0010,
    seed: int = 21,
    conf: float = 0.95,
) -> PoseSequence:
    """Side-view synthetic plank hold.

    body_sag: positive moves hips toward the floor (lumbar sag).
    shoulder_offset: elbow x offset from shoulder, normalized by shoulder width.
    sway: vertical hip oscillation amplitude.
    """
    rng = np.random.default_rng(seed)
    n = max(2, int(round(seconds * fps)))
    shoulder = np.array([0.35, 0.45])
    ankle = np.array([0.80, 0.46])
    hip = (shoulder + ankle) / 2.0 + np.array([0.0, body_sag])
    elbow = np.array([shoulder[0] + shoulder_offset, shoulder[1] + 0.10])
    wrist = elbow + np.array([0.0, 0.10])
    out: list[PoseFrame] = []

    for i in range(n):
        bob = sway * math.sin(2 * math.pi * i / max(1, n - 1) * 3.0)
        hip_i = hip + np.array([0.0, bob])
        xy = np.zeros((NUM_KP, 2), dtype=float)
        xy[KP["nose"]] = shoulder + np.array([-0.07, -0.06])
        xy[KP["left_eye"]] = shoulder + np.array([-0.02, -0.05])
        xy[KP["right_eye"]] = shoulder + np.array([-0.02, -0.03])
        xy[KP["left_ear"]] = shoulder + np.array([0.0, -0.06])
        xy[KP["right_ear"]] = shoulder + np.array([0.0, -0.04])

        for side, sgn in (("left", -1), ("right", 1)):
            off = np.array([0.0, sgn * 0.02])
            xy[KP[f"{side}_shoulder"]] = shoulder + off
            xy[KP[f"{side}_elbow"]] = elbow + off
            xy[KP[f"{side}_wrist"]] = wrist + off
            xy[KP[f"{side}_hip"]] = hip_i + np.array([0.0, sgn * 0.02])
            xy[KP[f"{side}_knee"]] = (hip_i + ankle) / 2.0 + np.array([0.0, sgn * 0.015])
            xy[KP[f"{side}_ankle"]] = ankle + np.array([0.0, sgn * 0.012])

        if noise > 0:
            xy = xy + rng.normal(0.0, noise, size=xy.shape)
        confs = np.clip(rng.normal(conf, 0.01, size=NUM_KP), 0.0, 1.0)
        out.append(PoseFrame(t=i / fps, xy=xy, conf=confs))

    return PoseSequence(
        frames=out,
        fps=fps,
        view="side",
        exercise="plank",
        meta={"synthetic": True, "seconds": seconds},
    )
