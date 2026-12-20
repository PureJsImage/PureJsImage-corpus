import unittest

import numpy as np

from microanalysis import axis
from registered_inputs import Input, experiment, polygon
from registered_measurements import coefficients, contains, native_region, slices


class RegisteredMeasurements(unittest.TestCase):
    def setUp(self):
        y, x = np.indices((4, 5))
        self.case = Input("A", {}, {}, np.dstack((100*y+10*x+1, 1+x+5*y)), [],
                          np.zeros((8, 10)), [axis("x", 10, 1, "um", .5), axis("y", 8, 1, "um", .5)])
        self.request = self.case.request
        self.roi = self.request["recipe"]["roi"]
        self.matrix = coefficients(self.request["alignment"])

    def test_hand_calculation_and_withheld_fiducial(self):
        _, indices, mask, counts = native_region(self.case, self.roi, self.matrix)
        np.testing.assert_array_equal(indices, [7, 8, 12, 13])
        np.testing.assert_array_equal(mask, np.ones((2, 2)))
        np.testing.assert_array_equal(counts.sum(axis=0), [704, 44])
        self.request["alignment"]["pairs"][-1]["to"]["x"] += 1
        np.testing.assert_array_equal(coefficients(self.request["alignment"]), self.matrix)

    def test_reflection_can_preserve_a_ratio(self):
        b = self.case.detector[:, :, 1]
        self.case.detector = np.dstack((2*b, b))
        _, right, _, first = native_region(self.case, self.roi, self.matrix)
        wrong = self.matrix.copy()
        wrong[0] = [.5, 0, 0]
        _, left, _, second = native_region(self.case, self.roi, wrong)
        np.testing.assert_array_equal(first.sum(axis=0), [88, 44])
        np.testing.assert_array_equal(second.sum(axis=0), [80, 40])
        self.assertFalse(np.array_equal(right, left))

    def test_descending_origin_and_partial_overlap(self):
        self.case.image_axes[1] = axis("y", 8, -2, "um", 15)
        self.roi["geometry"].update(y=4, height=8)
        _, indices, _, _ = native_region(self.case, self.roi, self.matrix)
        np.testing.assert_array_equal(indices, [7, 8, 12, 13])
        self.roi["geometry"].update(y=12, height=8)
        region, indices, _, _ = native_region(self.case, self.roi, self.matrix)
        self.assertTrue(region["clipped"])
        np.testing.assert_array_equal(indices, [2, 3])

    def test_swapped_axes_boundary_and_odd_overlap(self):
        req = experiment("swap", 10)
        region, _, _, counts = native_region(self.case, req["recipe"]["roi"], coefficients(req["alignment"]))
        self.assertTrue(region["clipped"])
        np.testing.assert_array_equal(counts.sum(axis=0), [2053, 127])
        shape = polygon((1, 1), (5, 1), (1, 5))
        np.testing.assert_array_equal(contains(shape, np.array([1, 3, 4]), np.array([1, 3, 3])),
                                      [True, True, False])
        parts = slices(17, 9, 4, 1)
        self.assertEqual([i for x, left, n in parts for i in range(x+left, x+left+n)], list(range(17)))
