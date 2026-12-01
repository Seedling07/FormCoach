import unittest

from prototype.form_engine import (
    assess_plank,
    assess_pushup,
    assess_squat,
    load_thresholds,
    make_plank_sequence,
    make_pushup_sequence,
    make_squat_sequence,
)
from prototype.form_engine.rules import SQUAT_THRESHOLDS


class SquatRuleTests(unittest.TestCase):
    def test_good_reps_score_high(self):
        seq = make_squat_sequence(
            [
                {"depth": 92, "torso_lean": 28, "descent": 1.8},
                {"depth": 96, "torso_lean": 32, "descent": 1.7},
                {"depth": 99, "torso_lean": 35, "descent": 1.9},
            ],
            seed=3,
        )
        report = assess_squat(seq)
        self.assertEqual(len(report.reps), 3)
        self.assertIsNotNone(report.score)
        self.assertGreaterEqual(report.score, 90.0)
        self.assertEqual(report.grade, "优秀")
        self.assertTrue(all(r.score >= 85 for r in report.reps))

    def test_shallow_rep_is_penalized(self):
        seq = make_squat_sequence(
            [{"depth": 118, "torso_lean": 50, "descent": 0.7, "balance": 0.09}],
            seed=4,
        )
        report = assess_squat(seq)
        self.assertEqual(len(report.reps), 1)
        rep = report.reps[0]
        codes = {c.code: c for c in rep.checks}
        self.assertIn(codes["SQUAT_DEPTH"].status, {"warning", "fail"})
        self.assertIn(codes["SQUAT_TORSO"].status, {"warning", "fail"})
        self.assertIn(codes["SQUAT_TEMPO"].status, {"warning", "fail"})
        self.assertLess(report.score, 60.0)

    def test_too_fast_tempo_flagged(self):
        seq = make_squat_sequence([{"depth": 95, "torso_lean": 25, "descent": 0.4}], seed=5)
        report = assess_squat(seq)
        codes = {c.code: c for c in report.reps[0].checks}
        self.assertEqual(codes["SQUAT_TEMPO"].status, "fail")

    def test_low_confidence_gives_no_total(self):
        seq = make_squat_sequence(2, seed=6)
        for f in seq.frames:
            f.conf[:] = 0.1
        report = assess_squat(seq)
        self.assertIsNone(report.score)
        self.assertEqual(report.grade, "未评估")

    def test_balance_not_assessed_on_side_view(self):
        report = assess_squat(make_squat_sequence(1, seed=31))
        codes = {c.code: c for c in report.reps[0].checks}
        self.assertEqual(codes["SQUAT_BALANCE"].status, "not_assessed")
        self.assertFalse(codes["SQUAT_BALANCE"].assessed)
        self.assertLess(report.coverage, 1.0)

    def test_threshold_override_changes_depth(self):
        seq = make_squat_sequence([{"depth": 112, "torso_lean": 30, "descent": 1.8}], seed=41)
        default = assess_squat(seq)
        custom = assess_squat(seq, thresholds={"depth_pass_max": 115.0})
        default_depth = {c.code: c for c in default.reps[0].checks}["SQUAT_DEPTH"]
        custom_depth = {c.code: c for c in custom.reps[0].checks}["SQUAT_DEPTH"]
        self.assertEqual(default_depth.status, "warning")
        self.assertEqual(custom_depth.status, "pass")

    def test_extreme_deep_squat_is_flagged(self):
        seq = make_squat_sequence([{"depth": 40, "torso_lean": 30, "descent": 1.5}], seed=42)
        report = assess_squat(seq)
        depth = {c.code: c for c in report.reps[0].checks}["SQUAT_DEPTH"]
        self.assertEqual(depth.status, "fail")
        self.assertLess(report.score, 80.0)

    def test_full_profile_accepts_deep_squat(self):
        seq = make_squat_sequence([{"depth": 60, "torso_lean": 30, "descent": 1.5}], seed=43)
        parallel = assess_squat(seq)
        full = assess_squat(seq, depth_profile="full")
        p_depth = {c.code: c for c in parallel.reps[0].checks}["SQUAT_DEPTH"]
        f_depth = {c.code: c for c in full.reps[0].checks}["SQUAT_DEPTH"]
        self.assertEqual(p_depth.status, "warning")
        self.assertEqual(f_depth.status, "pass")

    def test_deterministic(self):
        a = assess_squat(make_squat_sequence(2, seed=8))
        b = assess_squat(make_squat_sequence(2, seed=8))
        self.assertEqual(round(a.score, 6), round(b.score, 6))


class PushupRuleTests(unittest.TestCase):
    def test_good_pushups_score_high(self):
        report = assess_pushup(make_pushup_sequence(3, seed=12))
        self.assertEqual(len(report.reps), 3)
        self.assertGreaterEqual(report.score, 90.0)
        self.assertTrue(all(not r.issues for r in report.reps))

    def test_sagging_pushup_is_penalized(self):
        report = assess_pushup(
            make_pushup_sequence([{"depth": 120, "body_sag": 0.08, "descent": 0.8}], seed=13)
        )
        codes = {c.code: c for c in report.reps[0].checks}
        self.assertIn(codes["PUSHUP_BODY_LINE"].status, {"warning", "fail"})
        self.assertIn(codes["PUSHUP_DEPTH"].status, {"warning", "fail"})
        self.assertLess(report.score, 70.0)


class PlankRuleTests(unittest.TestCase):
    def test_good_plank_scores_high(self):
        report = assess_plank(make_plank_sequence(6, seed=22))
        self.assertIsNotNone(report.score)
        self.assertGreaterEqual(report.score, 90.0)
        self.assertGreater(report.reps[0].metrics["hold_seconds"], 5.0)

    def test_sagging_plank_is_penalized(self):
        report = assess_plank(make_plank_sequence(6, body_sag=0.08, shoulder_offset=0.05, sway=0.02, seed=23))
        self.assertIsNotNone(report.score)
        codes = {c.code: c for c in report.reps[0].checks}
        self.assertEqual(codes["PLANK_BODY_LINE"].status, "fail")
        self.assertLess(report.score, 60.0)


class ThresholdConfigTests(unittest.TestCase):
    def test_defaults(self):
        cfg = load_thresholds()
        self.assertEqual(cfg, SQUAT_THRESHOLDS)

    def test_full_profile(self):
        cfg = load_thresholds(profile="full")
        self.assertEqual(cfg["depth_pass_max"], 80.0)
        self.assertEqual(cfg["depth_pass_min"], 30.0)

    def test_json_override(self):
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "squat.json"
            path.write_text('{"depth_pass_max": 115.0}', encoding="utf-8")
            cfg = load_thresholds(path)
        self.assertEqual(cfg["depth_pass_max"], 115.0)
        self.assertEqual(cfg["torso_pass_max"], SQUAT_THRESHOLDS["torso_pass_max"])

    def test_unknown_key_is_rejected(self):
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "squat.json"
            path.write_text('{"nope": 1}', encoding="utf-8")
            with self.assertRaises(ValueError):
                load_thresholds(path)

    def test_bad_order_is_rejected(self):
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "squat.json"
            path.write_text('{"depth_pass_min": 120.0}', encoding="utf-8")
            with self.assertRaises(ValueError):
                load_thresholds(path)


if __name__ == "__main__":
    unittest.main()
