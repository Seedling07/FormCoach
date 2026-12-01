import math
import unittest

import numpy as np

from prototype.training.convert import derive_bbox, frame_to_label
from prototype.training.metrics import angle_mae, oks, pck


def _kps() -> np.ndarray:
    # 17 points spread in a 100x100 image, all visible.
    xs = np.linspace(10, 90, 17)
    ys = np.linspace(20, 80, 17)
    return np.stack([xs, ys, np.full(17, 2.0)], axis=1)


class ConvertTests(unittest.TestCase):
    def test_label_shape_and_normalization(self):
        kps = _kps()
        label = frame_to_label({"keypoints": kps, "bbox": [10, 20, 90, 80]}, 100, 100)
        parts = label.split()
        self.assertEqual(len(parts), 5 + 17 * 3)
        self.assertEqual(parts[0], "0")
        self.assertAlmostEqual(float(parts[1]), 0.5)  # cx
        self.assertAlmostEqual(float(parts[2]), 0.5)  # cy
        self.assertAlmostEqual(float(parts[3]), 0.8)  # w
        self.assertAlmostEqual(float(parts[4]), 0.6)  # h
        self.assertAlmostEqual(float(parts[5]), 0.1)  # x0
        self.assertAlmostEqual(float(parts[6]), 0.2)  # y0

    def test_derive_bbox_adds_margin_and_clamps(self):
        kps = _kps()
        bbox = derive_bbox(kps, 100, 100, margin=0.1)
        self.assertGreaterEqual(bbox[0], 0.0)
        self.assertLessEqual(bbox[2], 100.0)
        self.assertLess(bbox[0], 10.0)
        self.assertGreater(bbox[2], 90.0)


class MetricTests(unittest.TestCase):
    def test_exact_predictions(self):
        gt = _kps()[:, :2][None, ...]
        vis = _kps()[:, 2][None, ...]
        bbox = np.array([[0.1, 0.2, 0.9, 0.8]], dtype=float)
        self.assertAlmostEqual(pck(gt, gt, vis, bbox)["pck"], 1.0)
        self.assertAlmostEqual(oks(gt, gt, vis, bbox), 1.0)
        self.assertAlmostEqual(angle_mae(gt, gt, vis)["left_knee"], 0.0)

    def test_shifted_predictions_lower_pck(self):
        gt = _kps()[:, :2][None, ...]
        pred = gt + 30.0 / 100.0
        vis = _kps()[:, 2][None, ...]
        bbox = np.array([[0.1, 0.2, 0.9, 0.8]], dtype=float)
        self.assertLess(pck(pred, gt, vis, bbox)["pck"], 0.5)
        self.assertLess(oks(pred, gt, vis, bbox), 0.5)


if __name__ == "__main__":
    unittest.main()

