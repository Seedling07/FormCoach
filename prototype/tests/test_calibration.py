import unittest

from prototype.calibrate_dataset import _dataset_status, _read_metadata, _subject_summary
from prototype.make_annotation_sheet import filter_usable
from prototype.score_agreement import binary_metrics, bootstrap_ci, cohen_kappa
from prototype.suggest_thresholds import best_cutoff, issue_from_value


class CalibrationMetricTests(unittest.TestCase):
    def test_kappa_perfect(self):
        self.assertAlmostEqual(cohen_kappa(["pass", "fail", "warning"], ["pass", "fail", "warning"]), 1.0)

    def test_kappa_opposite(self):
        self.assertLess(cohen_kappa(["pass", "fail"], ["fail", "pass"]), 0.0)

    def test_binary_metrics_perfect(self):
        m = binary_metrics(["pass", "fail"], ["pass", "fail"])
        self.assertEqual(m["tp"], 1)
        self.assertEqual(m["fp"], 0)
        self.assertEqual(m["f1"], 1.0)

    def test_binary_metrics_false_positive(self):
        m = binary_metrics(["fail", "fail"], ["fail", "pass"])
        self.assertEqual(m["fp"], 1)
        self.assertEqual(m["precision"], 0.5)

    def test_best_cutoff_higher_worse(self):
        values = [90.0, 100.0, 110.0, 120.0]
        truth = [False, False, True, True]
        cutoff, f1 = best_cutoff(values, truth, "higher_worse")
        self.assertAlmostEqual(cutoff, 105.0)
        self.assertAlmostEqual(f1, 1.0)

    def test_best_cutoff_lower_worse(self):
        values = [150.0, 160.0, 170.0, 180.0]
        truth = [True, True, False, False]
        cutoff, f1 = best_cutoff(values, truth, "lower_worse")
        self.assertAlmostEqual(cutoff, 165.0)
        self.assertAlmostEqual(f1, 1.0)

    def test_issue_direction(self):
        self.assertTrue(issue_from_value(110, 105, "higher_worse"))
        self.assertFalse(issue_from_value(100, 105, "higher_worse"))
        self.assertTrue(issue_from_value(160, 165, "lower_worse"))

    def test_bootstrap_perfect_labels(self):
        engine = ["pass", "fail", "pass", "fail"]
        truth = ["pass", "fail", "pass", "fail"]
        lo, hi = bootstrap_ci(engine, truth, cohen_kappa, n_boot=50, seed=1)
        self.assertAlmostEqual(lo, 1.0)
        self.assertAlmostEqual(hi, 1.0)

    def test_bootstrap_deterministic(self):
        engine = ["pass", "fail", "warning", "pass", "fail"]
        truth = ["pass", "pass", "warning", "fail", "fail"]
        a = bootstrap_ci(engine, truth, cohen_kappa, n_boot=100, seed=7)
        b = bootstrap_ci(engine, truth, cohen_kappa, n_boot=100, seed=7)
        self.assertEqual(a, b)
        self.assertLessEqual(a[0], a[1])


class DatasetReadinessTests(unittest.TestCase):
    def _rows(self, subjects: int, per_subject: int) -> list[dict]:
        rows = []
        for s in range(subjects):
            for i in range(per_subject):
                rows.append(
                    {
                        "subject_id": f"S{s}",
                        "status": "可标注",
                        "reps": 3,
                        "score": 80.0,
                    }
                )
        return rows

    def test_three_subjects_six_clips_is_ready(self):
        rows = self._rows(3, 2)
        subjects = _subject_summary(rows)
        status = _dataset_status(rows, subjects)
        self.assertEqual(status["subjects"], 3)
        self.assertEqual(status["usable_subjects"], 3)
        self.assertTrue(status["ready"])

    def test_two_subjects_is_not_ready(self):
        rows = self._rows(2, 3)
        subjects = _subject_summary(rows)
        status = _dataset_status(rows, subjects)
        self.assertFalse(status["ready"])

    def test_subject_summary_totals(self):
        rows = self._rows(2, 2)
        subjects = _subject_summary(rows)
        self.assertEqual(len(subjects), 2)
        self.assertEqual(subjects[0]["clips"], 2)
        self.assertEqual(subjects[0]["reps"], 6)
        self.assertEqual(subjects[0]["mean_score"], 80.0)

    def test_unfilled_subject_not_counted(self):
        rows = [{"subject_id": "", "status": "可标注", "reps": 3, "score": 80.0}]
        subjects = _subject_summary(rows)
        self.assertEqual(subjects[0]["subject_id"], "未填")
        status = _dataset_status(rows, subjects)
        self.assertEqual(status["subjects"], 0)
        self.assertEqual(status["usable_subjects"], 0)

    def test_duplicate_metadata_detected(self):
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "metadata.csv"
            path.write_text(
                "clip_id,subject_id,view,variant,exercise\n"
                "A,S1,side,bodyweight,squat\n"
                "A,S2,side,bodyweight,squat\n",
                encoding="utf-8",
            )
            meta, duplicates = _read_metadata(path)
            self.assertEqual(duplicates, ["A"])
            self.assertEqual(meta["A"]["subject_id"], "S2")

    def test_annotation_only_uses_usable_clips(self):
        rows = [
            {"clip_id": "good", "clip_status": "可标注"},
            {"clip_id": "bad", "clip_status": "需重拍"},
            {"clip_id": "good2", "clip_status": "可标注"},
        ]
        kept = filter_usable(rows)
        self.assertEqual([r["clip_id"] for r in kept], ["good", "good2"])


if __name__ == "__main__":
    unittest.main()
