import unittest

import numpy as np

from prototype.form_engine import make_squat_sequence
from prototype.form_engine.guardrails import check_guardrails, estimate_view, overhead_fraction
from prototype.form_engine.types import KP, PoseFrame, PoseSequence


def _copy_seq(seq: PoseSequence) -> PoseSequence:
    return PoseSequence(
        frames=[PoseFrame(t=f.t, xy=f.xy.copy(), conf=f.conf.copy()) for f in seq.frames],
        fps=seq.fps,
        view=seq.view,
        exercise=seq.exercise,
    )


class GuardrailTests(unittest.TestCase):
    def test_side_view_is_accepted(self):
        seq = make_squat_sequence(1, seed=1)
        view, ratio = estimate_view(seq)
        self.assertEqual(view, "side")
        self.assertLess(ratio, 0.35)
        guard = check_guardrails(seq, "side", "bodyweight")
        self.assertTrue(guard.ok, guard.issues)
        self.assertFalse(guard.overhead)

    def test_front_view_is_detected(self):
        seq = _copy_seq(make_squat_sequence(1, seed=2))
        for f in seq.frames:
            for side, sgn in (("left", -1), ("right", 1)):
                for name in ("shoulder", "elbow", "wrist"):
                    f.xy[KP[f"{side}_{name}"]] = f.xy[KP[f"{side}_{name}"]] + np.array([sgn * 0.12, 0.0])
        view, ratio = estimate_view(seq)
        self.assertEqual(view, "front")
        self.assertGreater(ratio, 0.45)
        guard = check_guardrails(seq, "side", "bodyweight")
        self.assertFalse(guard.ok)
        self.assertTrue(any("正面" in issue for issue in guard.issues))

    def test_overhead_variant_is_detected(self):
        seq = _copy_seq(make_squat_sequence(1, seed=3))
        for f in seq.frames:
            for side in ("left", "right"):
                sh = f.xy[KP[f"{side}_shoulder"]]
                f.xy[KP[f"{side}_wrist"]] = np.array([sh[0], sh[1] - 0.12])
        self.assertGreater(overhead_fraction(seq), 0.9)
        guard = check_guardrails(seq, "side", "bodyweight")
        self.assertFalse(guard.ok)
        self.assertTrue(any("过顶" in issue for issue in guard.issues))


if __name__ == "__main__":
    unittest.main()
