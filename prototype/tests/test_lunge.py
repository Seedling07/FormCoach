import unittest

from prototype.form_engine import assess_lunge, make_lunge_sequence


class LungeRuleTests(unittest.TestCase):
    def test_good_lunges_score_high(self):
        report = assess_lunge(make_lunge_sequence(3, seed=31))
        self.assertEqual(len(report.reps), 3)
        self.assertIsNotNone(report.score)
        self.assertGreaterEqual(report.score, 90.0)
        self.assertAlmostEqual(report.coverage, 0.65)  # no frontal knee tracking or side-front balance

    def test_shallow_and_leaning_lunge_is_penalized(self):
        report = assess_lunge(
            make_lunge_sequence([{"depth": 115, "torso_lean": 32, "descent": 0.8}], seed=32)
        )
        codes = {c.code: c for c in report.reps[0].checks}
        self.assertIn(codes["LUNGE_DEPTH"].status, {"warning", "fail"})
        self.assertEqual(codes["LUNGE_TORSO"].status, "fail")
        self.assertLess(report.score, 80.0)

    def test_right_front_leg_is_supported(self):
        report = assess_lunge(make_lunge_sequence(2, front_leg="right", seed=33))
        self.assertEqual(len(report.reps), 2)
        self.assertIsNotNone(report.score)


if __name__ == "__main__":
    unittest.main()
