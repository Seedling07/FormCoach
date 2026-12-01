import unittest

from prototype.form_engine.report import _set_summary


class SetSummaryTests(unittest.TestCase):
    def test_groups_and_depth_counts(self):
        reps = [
            {"score": 80, "confidence": 0.9, "set_index": 1, "checks": [{"code": "SQUAT_DEPTH", "status": "pass", "value": 90}]},
            {"score": 60, "confidence": 0.9, "set_index": 1, "checks": [{"code": "SQUAT_DEPTH", "status": "fail", "value": 20}]},
            {"score": 70, "confidence": 0.9, "set_index": 2, "checks": [{"code": "SQUAT_DEPTH", "status": "warning", "value": 70}]},
        ]
        out = _set_summary(reps)
        self.assertEqual(len(out), 2)
        self.assertEqual(out[0]["reps"], 2)
        self.assertEqual(out[0]["valid"], 2)
        self.assertEqual(out[0]["mean_score"], 70.0)
        self.assertEqual(out[0]["depth_fail"], 1)
        self.assertEqual(out[0]["depth_min"], 20.0)
        self.assertEqual(out[1]["depth_warning"], 1)


if __name__ == "__main__":
    unittest.main()

