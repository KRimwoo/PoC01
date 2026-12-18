"""Synthetic scenes verify direction, abstention and independence from altitude labels."""
import unittest

import cv2
import numpy as np

from evaluate_motion import evaluate
from prepare_motion import scale_step, summarize


class MotionTests(unittest.TestCase):
    def test_scale_is_relative_to_image(self):
        image = np.random.default_rng(18).integers(0, 255, size=(270, 480), dtype=np.uint8)
        for scale, expected in [(1.0, "unknown"), (0.99, "up"), (1.01, "down")]:
            matrix = cv2.getRotationMatrix2D((240, 135), 0.5, scale)
            matrix[:, 2] += [3, 1]
            second = cv2.warpAffine(image, matrix, (480, 270))
            self.assertEqual(summarize([scale_step(image, second)] * 20)["Direction"], expected)

    def test_low_texture_and_unstable_movement(self):
        blank = np.zeros((270, 480), dtype=np.uint8)
        self.assertIsNone(scale_step(blank, blank))
        self.assertEqual(summarize([None] * 3 + [-0.01] * 17)["Direction"], "unknown")
        self.assertEqual(summarize([0.01, -0.02] * 10)["Direction"], "unknown")

    def test_unlabeled_is_not_negative(self):
        row = dict(SourceRef="a.mp4", StartSec=0, EndSec=10, Direction="up")
        flights = [dict(SourceRef="a.mp4", Times=[0, 10], Altitudes=[50, 55])]
        self.assertEqual(evaluate([row], flights, 3)["a.mp4"], {"up/up": 1})
        self.assertEqual(evaluate([row], [], 3)["a.mp4"], {"unlabeled": 1})


if __name__ == "__main__":
    unittest.main()
