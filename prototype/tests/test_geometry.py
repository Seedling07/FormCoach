import math
import unittest

import numpy as np

from prototype.form_engine.geometry import angle, line_angle_from_vertical


class GeometryTests(unittest.TestCase):
    def test_right_angle(self):
        self.assertAlmostEqual(angle(np.array([1.0, 0.0]), np.array([0.0, 0.0]), np.array([0.0, 1.0])), 90.0, places=6)

    def test_straight_line(self):
        self.assertAlmostEqual(angle(np.array([-1.0, 0.0]), np.array([0.0, 0.0]), np.array([1.0, 0.0])), 180.0, places=6)

    def test_vertical(self):
        self.assertAlmostEqual(line_angle_from_vertical(np.array([0.5, 0.2]), np.array([0.5, 0.8])), 0.0, places=6)

    def test_missing_keypoint_returns_nan(self):
        import math as _math

        self.assertTrue(_math.isnan(angle(np.array([0.0, 0.0]), np.array([1.0, 1.0]), np.array([np.nan, 2.0]))))

    def test_lean_is_absolute(self):
        a = line_angle_from_vertical(np.array([0.6, 0.2]), np.array([0.5, 0.8]))
        b = line_angle_from_vertical(np.array([0.4, 0.2]), np.array([0.5, 0.8]))
        self.assertAlmostEqual(a, b, places=6)
        self.assertAlmostEqual(a, math.degrees(math.atan2(0.1, 0.6)), places=6)


if __name__ == "__main__":
    unittest.main()
