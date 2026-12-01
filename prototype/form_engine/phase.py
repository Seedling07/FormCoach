"""Rep segmentation for dynamic exercises (squat, push-up, lunge).

The state machine is deliberately simple and explainable. It uses hysteresis
and a minimum rep duration so that keypoint jitter does not create phantom
reps. It is not a trained temporal model; the trained model can replace it
later without changing the rule layer.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .geometry import interp_nan, moving_average


@dataclass
class RepWindow:
    start_idx: int
    end_idx: int
    bottom_idx: int
    start_t: float
    end_t: float
    bottom_t: float

    @property
    def duration(self) -> float:
        return self.end_t - self.start_t


def smooth_angle_series(angle: np.ndarray, fps: float) -> np.ndarray:
    """Interpolate short gaps and smooth with a ~5 frame window."""
    _ = fps
    x = interp_nan(np.asarray(angle, dtype=float), max_gap=5)
    return moving_average(x, window=5)


def segment_reps(
    angle: np.ndarray,
    fps: float,
    *,
    high: float = 160.0,
    low: float = 110.0,
    down_enter: float | None = None,
    min_duration: float = 0.8,
    min_prominence: float = 8.0,
) -> list[RepWindow]:
    """Segment reps from a joint-angle series.

    high: standing/top threshold (rep completes above this)
    low: bottom threshold (entering this definitely means bottom)
    down_enter: angle below which a descent is considered started (default high-10)
    min_prominence: minimum rise from the local minimum to call it an ascent
    """
    a = smooth_angle_series(angle, fps)
    n = a.size
    if n == 0:
        return []
    if down_enter is None:
        down_enter = high - 10.0

    reps: list[RepWindow] = []
    state = "unknown"  # require a standing/top frame before counting a rep
    start_i = 0
    min_i = 0
    min_a = float("inf")

    def close_rep(end_i: int) -> None:
        nonlocal state, start_i, min_i, min_a
        duration = (end_i - start_i) / fps
        if duration >= min_duration and np.isfinite(min_a):
            reps.append(
                RepWindow(
                    start_idx=start_i,
                    end_idx=end_i,
                    bottom_idx=min_i,
                    start_t=start_i / fps,
                    end_t=end_i / fps,
                    bottom_t=min_i / fps,
                )
            )
        state = "high"
        start_i = end_i
        min_i = end_i
        min_a = float("inf")

    i = 0
    while i < n:
        v = a[i]
        if not np.isfinite(v):
            i += 1
            continue

        if state == "unknown":
            if v >= high:
                state = "high"
                start_i = i
                min_i = i
                min_a = float("inf")
            i += 1
            continue

        if state == "high":
            if v < down_enter:
                state = "down"
                start_i = i
                min_i = i
                min_a = v
            i += 1
            continue

        if state == "down":
            if v < min_a:
                min_a = v
                min_i = i
            # Deep enough: definitely bottom.
            if v <= low:
                state = "bottom"
                i += 1
                continue
            # Shallow rep: local minimum, then a clear rise, still below the
            # standing threshold. This is what lets us score a shallow squat
            # instead of silently not counting it.
            if i > min_i and v > a[i - 1] + 0.25 and (v - min_a) >= min_prominence and v < down_enter:
                state = "bottom"
                i += 1
                continue
            # A rep that never comes back up for too long is abandoned.
            if (i - start_i) / fps > 8.0:
                state = "high"
                start_i = i
                min_i = i
                min_a = float("inf")
            i += 1
            continue

        if state == "bottom":
            if v < min_a:
                min_a = v
                min_i = i
            if v > min_a + min_prominence:
                state = "up"
            i += 1
            continue

        if state == "up":
            if v >= high:
                close_rep(i)
            elif v < min_a:
                # Went back down before standing: treat as a new bottom.
                min_a = v
                min_i = i
                state = "bottom"
            i += 1
            continue

    return reps


def segment_hold(
    angle: np.ndarray,
    fps: float,
    *,
    good: float,
    bad: float,
    min_hold: float = 1.0,
) -> tuple[float, float] | None:
    """Find the longest window where a static hold is within a good range.

    Returns (start_t, end_t) or None. Used for plank-like exercises where the
    score is about holding a position, not counting reps.
    """
    a = smooth_angle_series(angle, fps)
    good_mask = a >= good
    bad_mask = a < bad
    # Start at the first good frame; end at the first sustained bad frame.
    start = None
    for i in range(a.size):
        if good_mask[i]:
            start = i
            break
    if start is None:
        return None
    end = a.size - 1
    for i in range(start, a.size):
        if bad_mask[i]:
            end = max(start, i - 1)
            break
    if (end - start) / fps < min_hold:
        return None
    return start / fps, end / fps


def assign_sets(reps, gap_s: float = 8.0) -> int:
    """Assign 1-based set_index to reps separated by a rest gap.

    Returns the number of sets. A gap is measured from the previous rep's end
    to the next rep's start; 8 s is longer than a normal squat but shorter than
    a typical rest between sets.
    """
    if not reps:
        return 0
    groups: list[list] = []
    current: list = []
    for rep in reps:
        if current and (rep.start_t - current[-1].end_t) > gap_s:
            groups.append(current)
            current = []
        current.append(rep)
    if current:
        groups.append(current)
    for i, group in enumerate(groups, start=1):
        for rep in group:
            rep.set_index = i
    return len(groups)
