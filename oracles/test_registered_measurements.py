import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import numpy as np

from microanalysis import axis
from registered_inputs import Input, ROOT, acquisition, experiment, polygon
from score_registered_outcome import (IncorrectRefusal, IncorrectValues, InputChanged, InvalidFormat,
                                      reference, score)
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

class RegisteredOutcomes(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.work = Path(temp.name)
        self.folder = self.work/"input"
        self.folder.mkdir()
        answer = self.work/"answer"
        answer.mkdir()
        self.out, self.err = answer/"stdout.json", answer/"stderr.json"
        self.err.write_bytes(b"")
        catalog = ROOT / "catalog/cases/scientific/scientific-edax-control-a.json"
        for asset in json.loads(catalog.read_text())["assets"]:
            digest = asset["sha256"]
            original = ROOT/"assets/vendored/sha256"/digest[:2]/digest
            (self.folder/asset["path"]).write_bytes(original.read_bytes())
        self.expected = reference(acquisition("A", self.folder))
        self.out.write_text(json.dumps(self.expected))

    def test_independent_intermediate_values(self):
        self.assertEqual(self.expected["indices"], [7, 8, 12, 13])
        self.assertEqual(self.expected["totals"], [704, 44])
        self.assertEqual(self.expected["seamOwner"], 5)
        self.assertEqual(score("pair-a", self.work)["patches"], 12)
        # A wrong location with exactly the right sums and a plausible mask must fail.
        wrong = dict(self.expected, indices=[6, 7, 11, 12], mask=self.expected["mask"][::-1])
        for changed in [wrong, dict(self.expected, forward=[.5, 0, 0, 0, .5, 0]),
                        dict(self.expected, seamOwner=0), dict(self.expected, valid=[1]*36),
                        dict(self.expected, checkpoint=True), dict(self.expected, spectrum=[704., 44.]),
                        dict(self.expected, imageCenters=self.expected["imageCenters"][::-1]),
                        dict(self.expected, samples=self.expected["samples"][::-1])]:
            self.out.write_text(json.dumps(changed))
            with self.assertRaises(IncorrectValues):
                score("pair-a", self.work)

    def test_require_empty_stream_and_exact_inputs(self):
        self.err.write_bytes(b"\n")
        with self.assertRaises(InvalidFormat):
            score("pair-a", self.work)
        self.err.write_bytes(b"")
        (self.out.parent/"extra").mkdir()
        with self.assertRaises(InvalidFormat):
            score("pair-a", self.work)
        (self.folder/"image.gsf").write_bytes(b"")
        with self.assertRaises(InputChanged):
            score("pair-a", self.work)

    def test_energy_diagnostic_must_be_alone_on_stderr(self):
        (self.folder/"map.spc").unlink()
        message = '{"code":"MISSING_ENERGY_CALIBRATION"}'
        self.out.write_text(message)
        with self.assertRaises(IncorrectRefusal):
            score("pair-energy", self.work)
        self.out.write_bytes(b"")
        self.err.write_text('{"code":"MISSING_ALIGNMENT"}')
        with self.assertRaises(IncorrectRefusal):
            score("pair-energy", self.work)
        self.err.write_text(message)
        self.assertEqual(score("pair-energy", self.work)["outcome"], "declined")
        with self.assertRaises(IncorrectRefusal):
            score("pair-bins", self.work)
