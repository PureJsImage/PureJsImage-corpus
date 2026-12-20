import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import numpy as np

from microanalysis import axis
from registered_inputs import Input, ROOT, acquisition, experiment, gsf, polygon
from score_registered_outcome import (IncorrectRefusal, IncorrectValues, InputChanged, InvalidFormat,
                                      reference, score)
from registered_measurements import (check_axis, check_footprint, check_patches, check_sources, coefficients,
                                     contains, inventory, native_region, read_json, same, slices)


class RegisteredMeasurements(unittest.TestCase):
    def setUp(self):
        y, x = np.indices((4, 5))
        self.case = Input("A", {}, {}, np.dstack((100*y+10*x+1, 1+x+5*y)), [],
                          np.zeros((8, 10)), [axis("x", 10, 1e-6, "m", 1e-6), axis("y", 8, 1e-6, "m", 1e-6)])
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
        self.case.image_axes[1] = axis("y", 8, -2e-6, "m", 15e-6)
        self.roi["geometry"].update(y=4e-6, height=8e-6)
        _, indices, _, _ = native_region(self.case, self.roi, self.matrix)
        np.testing.assert_array_equal(indices, [7, 8, 12, 13])
        self.roi["geometry"].update(y=12e-6, height=8e-6)
        region, indices, _, _ = native_region(self.case, self.roi, self.matrix)
        self.assertTrue(region["clipped"])
        np.testing.assert_array_equal(indices, [2, 3])

    def test_image_clipping_can_occur_entirely_inside_the_detector(self):
        roi = dict(coordinateSpace="pixel", geometry=dict(kind="rectangle", x=-2, y=0, width=10, height=4))
        matrix = np.array([[.5, 0, 1], [0, .5, 0], [0, 0, 1]])
        region, indices, mask, _ = native_region(self.case, roi, matrix)
        # Detector column zero maps to image x = -1, inside the ROI but outside the image.
        self.assertTrue(region["clipped"])
        self.assertEqual((region["outsideOverlap"], region["outsideRoi"]), (2, 0))
        np.testing.assert_array_equal(indices, [1, 2, 3, 4, 6, 7, 8, 9])
        np.testing.assert_array_equal(mask, [[0, 1, 1, 1, 1]]*2)

    def test_gsf_compact_header_keeps_axis_offsets_and_sample_order(self):
        with TemporaryDirectory() as root:
            path = Path(root)/"surface.gsf"
            header = (b"Gwyddion Simple Field 1.0\nXRes=     2\nYRes=2\nXReal=5e-6\nYReal=1e-6\n"
                      b"XOffset=3e-6\nYOffset=2e-6\nXYUnits=m\nZUnits=m\n")
            values = np.array([[1, 2], [4, 8]], dtype="<f4")
            path.write_bytes(header + bytes(4-len(header)%4) + values.tobytes())
            image, (x, y) = gsf(path)
        np.testing.assert_array_equal(image, values)
        self.assertEqual(x, axis("x", 2, 2.5e-6, "m", 4.25e-6))
        self.assertEqual(y, axis("y", 2, .5e-6, "m", 2.25e-6))

    def test_gsf_negative_and_default_offsets_on_a_nanometre_grid(self):
        with TemporaryDirectory() as root:
            path = Path(root)/"small.gsf"
            header = (b"Gwyddion Simple Field 1.0\nXRes = 3\nYRes = 2\nXReal = 3e-9\nYReal = 4e-9\n"
                      b"XOffset = -2e-9\nXYUnits = m\n")
            path.write_bytes(header + bytes(4-len(header)%4) + bytes(6*4))
            _, (x, y) = gsf(path)
            header = b"Gwyddion Simple Field 1.0\nXRes = 3\nYRes = 2\nYOffset = -1\n"
            path.write_bytes(header + bytes(4-len(header)%4) + bytes(6*4))
            _, (_, unitless) = gsf(path)
        self.assertEqual(unitless, axis("y", 2, .5, None, -.75))
        self.assertEqual(x, axis("x", 3, 1e-9, "m", -1.5e-9))
        self.assertEqual(y, axis("y", 2, 2e-9, "m", 1e-9))
        saved = dict(id="x", length=3, kind="space", unit="m",
                     coordinates=dict(type="linear", origin=-1.5e-9, step=1e-9),
                     calibration=dict(kind="derived", resourceId="image",
                                      locator="gsf:header:XReal,XRes,XOffset,XYUnits"))
        check_axis(saved, x, "gsf")
        saved["coordinates"]["origin"] = -2e-9
        with self.assertRaisesRegex(AssertionError, "origin/step"):
            check_axis(saved, x, "gsf")

    def test_swapped_axes_boundary_and_odd_overlap(self):
        req = experiment("swap", 10)
        self.assertEqual(req["recipe"]["roi"]["coordinateSpace"], "pixel")
        region, _, _, counts = native_region(self.case, req["recipe"]["roi"], coefficients(req["alignment"]))
        self.assertTrue(region["clipped"])
        np.testing.assert_array_equal(counts.sum(axis=0), [2053, 127])
        # A second polygon in metres has center 11 exactly on the sloping edge.
        self.roi["geometry"] = polygon((1e-6, 1e-6), (9e-6, 1e-6), (7e-6, 5e-6), (1e-6, 7e-6))
        _, ids, _, counts = native_region(self.case, self.roi, coefficients(req["alignment"]))
        np.testing.assert_array_equal(ids, [1, 2, 3, 6, 7, 8, 11, 12, 13, 17, 18])
        np.testing.assert_array_equal(counts.sum(axis=0), [1741, 109])
        shape = polygon((1, 1), (5, 1), (1, 5))
        np.testing.assert_array_equal(contains(shape, np.array([1, 3, 4]), np.array([1, 3, 3])),
                                      [True, True, False])
        parts = slices(17, 9, 4, 1)
        self.assertEqual([i for x, left, n in parts for i in range(x+left, x+left+n)], list(range(17)))

    def test_overlap_stops_at_the_detector_boundary(self):
        matrix = coefficients(experiment("swap", 10)["alignment"])
        footprint = polygon((4, 0), (4, 4), (0, 4), (0, 0))["points"]
        check_footprint(self.case, matrix, footprint)
        footprint[1]["y"] = 5
        with self.assertRaisesRegex(AssertionError, "overlap footprint"):
            check_footprint(self.case, matrix, footprint)

    def test_partial_grid_cell_repeats_the_last_valid_sample(self):
        self.case.image = np.array([[1], [7], [9]], dtype="<f4")
        grid = self.request["patches"]
        grid.update(size=[1, 2], overlap=[0, 0], halo=0, spacing=dict(x=1, y=2, unit="pixel"))
        grid.pop("threshold")
        forward = [1, 0, 0, 0, 2, 0]
        tile = dict(index=0, id="a/0", x=0, y=0, halo=0, shape=[2, 1, 1],
                    core=dict(x=0, y=0, width=1, height=2),
                    toBase=forward, toLevel=forward, fromBase=[1, 0, 0, 0, .5, 0])
        saved = dict(id="a", count=1, width=1, height=2, level=0, stride=[1, 2],
                     gridToBase=forward, gridToLevel=forward, levelToBase=[1, 0, 0, 0, 1, 0],
                     dtype="float32", geometry=[tile])
        with TemporaryDirectory() as root:
            folder = Path(root)
            # Centers y = 1 and 3. The second is exactly on the excluded upper boundary.
            np.save(folder/"stitch.npy", np.array([7, 0, 1, 0], ">f8").reshape(2, 2, 1))
            patches = np.array([7, 7, 1, 0], ">f8").reshape(1, 2, 2, 1)
            np.save(folder/"patches.npy", patches)
            self.assertEqual(check_patches(folder, self.case, grid, saved)["covered"], 1)
            patches[0, 0, 1, 0] = 9
            np.save(folder/"patches.npy", patches)
            with self.assertRaisesRegex(AssertionError, "patch 0 input"):
                check_patches(folder, self.case, grid, saved)

    def test_require_exact_bundle_inventory_and_unique_json_fields(self):
        with TemporaryDirectory() as root:
            folder = Path(root)
            for name in ("values.npy", "mask.npy", "samples.npy", "preview.bmp", "project.json",
                         "summary.json", "complete.json", "measurement.json"):
                (folder/name).touch()
            self.assertEqual(len(inventory(folder, False)), 6)
            with self.assertRaisesRegex(ValueError, "Missing artifacts"):
                inventory(folder, True)
            (folder/"extra").mkdir()
            with self.assertRaisesRegex(ValueError, "Unexpected artifact"):
                inventory(folder, False)
            manifest = folder/"measurement.json"
            manifest.write_text('{"pairId":"a","pairId":"b"}')
            with self.assertRaisesRegex(ValueError, "duplicate key"):
                read_json(manifest)
            manifest.write_text('{"x":NaN}')
            with self.assertRaisesRegex(ValueError, "Invalid JSON number"):
                read_json(manifest)
            with self.assertRaisesRegex(ValueError, "reflected"):
                same([{"reflected": 1}], [{"reflected": True}], "alignment")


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

    def test_fractional_rectangle_uses_gsf_edges(self):
        case = acquisition("A", self.folder)
        req = case.request
        roi = req["recipe"]["roi"]
        roi["geometry"].update(x=2e-6, y=2e-6, width=3.25e-6, height=4e-6)
        _, indices, _, counts = native_region(case, roi, coefficients(req["alignment"]))
        # Reflected detector columns 3 and 2 map to 3.5 and 5.5 µm. Only 3.5 is below 5.25.
        np.testing.assert_array_equal(indices, [8, 13])
        np.testing.assert_array_equal(counts, [[131, 9], [231, 14]])
        np.testing.assert_array_equal(counts.sum(axis=0), [362, 23])

    def test_source_assignments_axis_order_and_sample_type(self):
        case = acquisition("A", self.folder)

        def plane(dataset, reader, dtype, resources, axes):
            def content(name):
                digest, size = case.resources[name]
                return dict(id=name, identity=dict(kind="content", digest=digest, size=size,
                            strength="strong", algorithm="sha256", stability="content-addressed"))
            identity = dict(kind="scientific-dataset", reader=dict(id="purejsimage/"+reader, version="1.0.0"),
                            datasetId=dataset, resources=[content(key) for key in resources])
            component = (dict(id="value", kind="scalar") if reader == "gsf" else
                         dict(id="counts", kind="intensity", unit="counts"))
            lengths = [dict(axisId=a["id"], length=a["length"]) for a in axes]
            descriptor = dict(schemaVersion=1, axes=axes, sampleType=dtype, components=[component],
                              levels=[dict(level=0, axisLengths=lengths)])
            return dict(identity=identity, descriptor=descriptor)

        def linear(key, n, unit, start, step, source, locator):
            calibration = dict(kind="derived" if source == "image" else "sidecar", resourceId=source,
                               locator=locator)
            return dict(id=key, kind="spectral" if key == "energy" else "space", length=n, unit=unit,
                        calibration=calibration, coordinates=dict(type="linear", origin=start, step=step))

        image = [linear("x", 10, "m", 1e-6, 1e-6, "image", "gsf:header:XReal,XRes,XOffset,XYUnits"),
                 linear("y", 8, "m", 1e-6, 1e-6, "image", "gsf:header:YReal,YRes,YOffset,XYUnits")]
        detector = [linear("energy", 2, "keV", 1, .5, "spectrum", "SPC/startEnergy,evPerChan"),
                    linear("x", 5, "µm", 0, 2, "parameters", "IPR/mppX"),
                    linear("y", 4, "µm", 0, 2, "parameters", "IPR/mppY")]
        pair = "11302024e6fca1c3e0e61a2b48fb896f1187dcc1f086b3158afe77a96b286e6a"
        job = dict(image=plane("surface", "gsf", "float32", ["image"], image),
                   detector=plane("map", "edax", "uint16", ["detector", "parameters", "spectrum"], detector),
                   request=dict(alignment=dict(pairId=pair)))
        check_sources(job, case, case.request)
        refs = job["detector"]["identity"]["resources"]
        for obj, key, bad in (
                (job["image"]["descriptor"], "axes", image[::-1]),
                (job["detector"]["descriptor"], "axes", detector+detector[:1]),
                (job["detector"]["descriptor"], "sampleType", "uint8"),
                (job["detector"]["descriptor"], "levels", []),
                (job["detector"]["descriptor"]["components"][0], "unit", "keV"),
                (job["detector"]["identity"], "resources", refs+refs[:1]),
                (detector[0]["calibration"], "resourceId", "image"),
                (detector[1]["calibration"], "locator", "IPR/mppY"),
                (job["request"]["alignment"], "pairId", "0"*64)):
            with self.subTest(key=key):
                original = obj[key]
                obj[key] = bad
                with self.assertRaises(ValueError):
                    check_sources(job, case, case.request)
                obj[key] = original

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
