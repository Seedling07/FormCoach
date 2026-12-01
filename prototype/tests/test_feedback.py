import unittest

from prototype.form_engine import assess_squat, make_squat_sequence
from prototype.form_engine.feedback import recommend, plan_text


class FeedbackTests(unittest.TestCase):
    def test_shallow_squat_recommends_box_squat(self):
        seq = make_squat_sequence(
            [{"depth": 118, "torso_lean": 50, "descent": 0.7, "balance": 0.09}],
            seed=4,
        )
        report = assess_squat(seq)
        drills = recommend(report)
        self.assertTrue(drills)
        self.assertIn("SQUAT_DEPTH", [d.code for d in drills])
        self.assertIn("箱式深蹲", plan_text(report))

    def test_good_squat_recommends_maintenance(self):
        seq = make_squat_sequence(3, seed=3)
        report = assess_squat(seq)
        drills = recommend(report)
        self.assertEqual(drills[0].code, "MAINTENANCE")

    def test_safety_code_comes_first(self):
        # A synthetic report is enough to test ordering: safety must outrank depth.
        from prototype.form_engine.types import Check, Rep, Report

        safety = Check(
            "SAFE_KNEE_VALGUS",
            "膝外翻（安全项）",
            "fail",
            150.0,
            "°",
            "FPPA ≥170°",
            20.0,
            1.0,
            "膝盖别内扣",
            priority=0,
        )
        depth = Check(
            "SQUAT_DEPTH",
            "下蹲深度",
            "warning",
            112.0,
            "°",
            "80–105°",
            35.0,
            0.4,
            "再蹲深一点",
            priority=0,
        )
        report = Report("squat", "side", [], 60.0, "合格", 1.0, [depth, safety], "test")
        report.reps = [
            Rep(
                index=1,
                start_t=0.0,
                end_t=1.0,
                bottom_t=0.5,
                score=60.0,
                confidence=1.0,
                checks=[depth, safety],
                metrics={},
            )
        ]
        self.assertEqual(recommend(report)[0].code, "SAFE_KNEE_VALGUS")


if __name__ == "__main__":
    unittest.main()
