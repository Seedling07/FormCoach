"""Keypoint evaluation metrics for the FormCoach pose model.

Coordinates are normalized to [0, 1]; visibility is 0/1/2 (COCO convention).
These metrics are for offline model validation, not for the real-time scorer.
"""

from __future__ import annotations

import math

import numpy as np

# COCO-17 keypoint sigmas (OKS).
COCO_SIGMAS = np.array(
    [0.026, 0.025, 0.025, 0.035, 0.035, 0.079, 0.079, 0.072, 0.072, 0.062, 0.062, 0.107, 0.107, 0.087, 0.087, 0.089, 0.089],
    dtype=float,
)

# Joint-angle triplets: name -> (a, b, c) with angle at b.
ANGLE_TRIPLETS = {
    "left_knee": (11, 13, 15),
    "right_knee": (12, 14, 16),
    "left_elbow": (5, 7, 9),
    "right_elbow": (6, 8, 10),
    "left_hip": (5, 11, 13),
    "right_hip": (6, 12, 14),
}


def _visible(vis: np.ndarray) -> np.ndarray:
    return np.asarray(vis) > 0


def pck(pred: np.ndarray, gt: np.ndarray, vis: np.ndarray, bbox: np.ndarray | None = None, thr: float = 0.2) -> dict:
    """Percentage of Correct Keypoints normalized by bbox diagonal.

    pred/gt: (N, 17, 2); vis: (N, 17); bbox: (N, 4) as x1,y1,x2,y2.
    Returns overall and per-joint PCK at threshold `thr`.
    """
    pred = np.asarray(pred, dtype=float)
    gt = np.asarray(gt, dtype=float)
    vis = np.asarray(vis)
    n, k, _ = gt.shape
    if bbox is None:
        diag = np.full(n, math.sqrt(2.0))
    else:
        bbox = np.asarray(bbox, dtype=float)
        diag = np.hypot(bbox[:, 2] - bbox[:, 0], bbox[:, 3] - bbox[:, 1])
        diag = np.where(diag > 1e-9, diag, math.sqrt(2.0))
    dist = np.linalg.norm(pred - gt, axis=2) / diag[:, None]
    correct = (dist <= thr) & _visible(vis)
    overall = float(correct.sum() / max(1, _visible(vis).sum()))
    per_joint = (correct.sum(axis=0) / np.maximum(1, _visible(vis).sum(axis=0))).tolist()
    return {"pck": overall, "per_joint": per_joint, "thr": thr}


def oks(pred: np.ndarray, gt: np.ndarray, vis: np.ndarray, bbox: np.ndarray | None = None) -> float:
    """COCO OKS averaged over frames (visible joints only)."""
    pred = np.asarray(pred, dtype=float)
    gt = np.asarray(gt, dtype=float)
    vis = np.asarray(vis)
    n = gt.shape[0]
    if bbox is None:
        area = np.full(n, 0.25)
    else:
        bbox = np.asarray(bbox, dtype=float)
        area = np.maximum(1e-9, (bbox[:, 2] - bbox[:, 0]) * (bbox[:, 3] - bbox[:, 1]))
    d2 = ((pred - gt) ** 2).sum(axis=2)
    vars_ = (2 * COCO_SIGMAS[None, :]) ** 2 * area[:, None]
    e = np.exp(-d2 / np.maximum(1e-9, vars_))
    mask = _visible(vis)
    vals = [float(e[i][mask[i]].mean()) for i in range(n) if mask[i].any()]
    return float(np.mean(vals)) if vals else 0.0


def _angle(a: np.ndarray, b: np.ndarray, c: np.ndarray) -> float:
    ba = a - b
    bc = c - b
    n = float(np.linalg.norm(ba) * np.linalg.norm(bc))
    if n < 1e-9:
        return float("nan")
    cosv = float(np.dot(ba, bc) / n)
    return math.degrees(math.acos(max(-1.0, min(1.0, cosv))))


def angle_mae(pred: np.ndarray, gt: np.ndarray, vis: np.ndarray) -> dict:
    """Mean absolute error (degrees) for selected joint angles."""
    pred = np.asarray(pred, dtype=float)
    gt = np.asarray(gt, dtype=float)
    vis = np.asarray(vis)
    out = {}
    for name, (a, b, c) in ANGLE_TRIPLETS.items():
        diffs = []
        for i in range(gt.shape[0]):
            if vis[i, [a, b, c]].min() <= 0:
                continue
            pa, pb, pc = pred[i, a], pred[i, b], pred[i, c]
            ga, gb, gc = gt[i, a], gt[i, b], gt[i, c]
            da = _angle(pa, pb, pc)
            dg = _angle(ga, gb, gc)
            if np.isfinite(da) and np.isfinite(dg):
                diffs.append(abs(da - dg))
        out[name] = float(np.mean(diffs)) if diffs else float("nan")
    return out
