import unittest

import numpy as np

from prototype.form_engine.phase import assign_sets, segment_reps, smooth_angle_series


def _rep_curve(cycles: int = 3, fps: int = 30, top: float = 170.0, bottom: float = 90.0) -> np.ndarray:
    vals: list[float] = []
    vals += [top] * 6
    for _ in range(cycles):
        for i in range(24):
            frac = i / 23
            vals.append(top + (bottom - top) * (frac * frac * (3 - 2 * frac)))
        vals += [bottom] * 6
        for i in range(24):
            frac = i / 23
            vals.append(bottom + (top - bottom) * (frac * frac * (3 - 2 * frac)))
        vals += [top] * 9
    return np.array(vals, dtype=float)


class PhaseTests(unittest.TestCase):
    def test_counts_three_reps(self):
        reps = segment_reps(_rep_curve(3), 30.0)
        self.assertEqual(len(reps), 3)
        for r in reps:
            self.assertGreater(r.duration, 0.8)
            self.assertLess(r.bottom_t, r.end_t)

    def test_no_phantom_reps_from_noise(self):
        rng = np.random.default_rng(1)
        flat = 170.0 + rng.normal(0.0, 0.4, size=180)
        self.assertEqual(segment_reps(flat, 30.0), [])

    def test_short_rep_is_ignored(self):
        vals = np.array([170.0] * 5 + [150.0, 130.0, 110.0, 130.0, 150.0, 170.0] * 1 + [170.0] * 5)
        reps = segment_reps(vals, 30.0, min_duration=0.8)
        self.assertEqual(len(reps), 0)

    def test_smoothing_preserves_length(self):
        x = np.array([170.0, np.nan, np.nan, 100.0, 90.0, 100.0, 170.0])
        y = smooth_angle_series(x, 30.0)
        self.assertEqual(y.size, x.size)
        self.assertTrue(np.isfinite(y).all())


class SetGroupingTests(unittest.TestCase):
    def test_rest_gap_starts_new_set(self):
        class R:
            def __init__(self, start, end):
                self.start_t = start
                self.end_t = end
                self.set_index = 0

        reps = [R(1, 3), R(4, 6), R(20, 22), R(23, 25)]
        n = assign_sets(reps, gap_s=8.0)
        self.assertEqual(n, 2)
        self.assertEqual([r.set_index for r in reps], [1, 1, 2, 2])


if __name__ == "__main__":
    unittest.main()
