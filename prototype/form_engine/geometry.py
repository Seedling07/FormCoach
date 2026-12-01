"""Small 2D geometry helpers used by the rule engine.

No scipy dependency: angles are computed from dot products, and smoothing is
implemented with numpy only.
"""

from __future__ import annotations

import math

import numpy as np


def _v(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    return np.asarray(b, dtype=float) - np.asarray(a, dtype=float)


def angle(a: np.ndarray, b: np.ndarray, c: np.ndarray) -> float:
    """Interior angle ABC in degrees (0..180), robust to zero-length limbs."""
    ba = _v(b, a)
    bc = _v(b, c)
    if not (np.isfinite(ba).all() and np.isfinite(bc).all()):
        return float("nan")
    nba = float(np.linalg.norm(ba))
    nbc = float(np.linalg.norm(bc))
    if nba < 1e-9 or nbc < 1e-9:
        return float("nan")
    cosv = float(np.dot(ba, bc) / (nba * nbc))
    cosv = max(-1.0, min(1.0, cosv))
    return math.degrees(math.acos(cosv))


def midpoint(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    return (np.asarray(a, dtype=float) + np.asarray(b, dtype=float)) / 2.0


def distance(a: np.ndarray, b: np.ndarray) -> float:
    return float(np.linalg.norm(_v(a, b)))


def line_angle_from_vertical(top: np.ndarray, bottom: np.ndarray) -> float:
    """Angle of the line bottom->top from the image vertical, in degrees.

    0 = perfectly vertical (top directly above bottom), positive = top leans
    to the viewer's right. We return the absolute value because the side of
    the lean is not meaningful for form scoring.
    """
    d = _v(bottom, top)
    if abs(d[1]) < 1e-9 and abs(d[0]) < 1e-9:
        return float("nan")
    return abs(math.degrees(math.atan2(d[0], -d[1])))


def signed_point_line_distance(p: np.ndarray, a: np.ndarray, b: np.ndarray) -> float:
    """Signed perpendicular distance from p to the infinite line a->b.

    Positive/negative side depends on the a->b direction; callers should
    interpret it relative to a known body orientation.
    """
    ab = _v(a, b)
    ap = _v(a, p)
    n = float(np.linalg.norm(ab))
    if n < 1e-9:
        return float("nan")
    return float((ab[0] * ap[1] - ab[1] * ap[0]) / n)


def fppa(hip: np.ndarray, knee: np.ndarray, ankle: np.ndarray) -> float:
    """Frontal-plane projection angle at the knee.

    Neutral is ~180 degrees; a smaller angle means the knee is medial to the
    hip-ankle line (valgus). Only valid from a frontal camera view.
    """
    return angle(hip, knee, ankle)


def moving_average(x: np.ndarray, window: int = 5) -> np.ndarray:
    """Centered moving average that preserves length and handles NaNs."""
    x = np.asarray(x, dtype=float)
    if window <= 1 or x.size == 0:
        return x.copy()
    window = int(window)
    if window % 2 == 0:
        window += 1
    half = window // 2
    out = np.full_like(x, np.nan, dtype=float)
    for i in range(x.size):
        lo = max(0, i - half)
        hi = min(x.size, i + half + 1)
        chunk = x[lo:hi]
        if np.isfinite(chunk).any():
            out[i] = float(np.nanmean(chunk))
    return out


def interp_nan(x: np.ndarray, max_gap: int = 5) -> np.ndarray:
    """Linearly fill short NaN gaps; leave long gaps as NaN."""
    x = np.asarray(x, dtype=float).copy()
    n = x.size
    if n == 0:
        return x
    i = 0
    while i < n:
        if np.isfinite(x[i]):
            i += 1
            continue
        j = i
        while j < n and not np.isfinite(x[j]):
            j += 1
        gap = j - i
        if gap <= max_gap:
            left = i - 1 if i - 1 >= 0 else None
            right = j if j < n else None
            if left is not None and right is not None:
                for k in range(i, j):
                    frac = (k - left) / (right - left)
                    x[k] = x[left] + frac * (x[right] - x[left])
            elif left is not None:
                x[i:j] = x[left]
            elif right is not None:
                x[i:j] = x[right]
        i = j
    return x


def mean_angle(frames_xy: np.ndarray, a: str, b: str, c: str) -> float:
    """Mean left/right angle for symmetric joints; ignores NaNs."""
    from .types import KP

    vals = []
    for side in ("left", "right"):
        vals.append(angle(frames_xy[KP[f"{side}_{a}"]], frames_xy[KP[f"{side}_{b}"]], frames_xy[KP[f"{side}_{c}"]]))
    vals = [v for v in vals if np.isfinite(v)]
    return float(np.mean(vals)) if vals else float("nan")
