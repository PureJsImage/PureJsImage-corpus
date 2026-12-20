"""Acquisition and experiment choices. No library output is used as numerical truth."""
from dataclasses import dataclass
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import struct

import numpy as np

from microanalysis import axis, edax_map

ROOT = Path(__file__).resolve().parents[1]
CONTROL = ("A", "B", "C", "swap", "uncalibrated", "mean")
BCF = {
    "16": "16x16-12bit-packed-8bit-bcf",
    "30": "30x30-instructively-packed-16bit-compressed-bcf",
    "50": "bcf-v2-50x50px-bcf",
    "P45": "p45-the-default-job-bcf",
    "over": "over16bit-bcf",
    "TEM": "test-tem-bcf",
    "Hitachi": "hitachi-tm3030plus-bcf",
    "invalid": "bcf-edx-ebsd-bcf",
}
REAL = (*BCF, "69-G")


def point(x, y):
    return dict(x=x, y=y)


def landmarks(points, model, reflected, checkpoints):
    return dict(kind="landmarks", model=model, reflected=reflected,
                pairs=[{"from": point(x, y), "to": point(u, v),
                        "role": "fit" if i < len(points)-checkpoints else "checkpoint"}
                       for i, (x, y, u, v) in enumerate(points)])


def supplied(matrix, reference):
    return dict(kind="supplied", matrix=matrix, reference=reference)


def window(name, unit, lo, hi):
    return {"name": name, "unit": unit, "from": lo, "to": hi}


def polygon(*points):
    return dict(kind="polygon", points=[point(x, y) for x, y in points])


def experiment(name, width):
    roi = dict(schemaVersion=1, id="particle", axisIds=["x", "y"], fixedIndices=[],
               coordinateSpace="pixel", geometry=dict(kind="rectangle", x=2, y=2, width=4, height=4))
    recipe = dict(roi=roi, windows=[window("A", "keV", 1, 1), window("B", "keV", 1.5, 1.5)])
    req = dict(schemaVersion=1, operation="registered-spectrum", imageDataset="surface",
               detectorDataset="map", recipe=recipe)
    if name in BCF:
        req.update(imageDataset="image/0", detectorDataset="map/0",
                   alignment=supplied([-1, 0, width, 0, 1, 0], "Test reflection only"))
        req["alignment"]["direction"] = "image-to-detector"
        recipe["windows"] = [window("low", "keV", .42, .69), window("overlap", "keV", .56, .84),
                             window("first", "bin", 0, 1)]
        return req
    grid = dict(size=[6, 6], overlap=[2, 2], halo=1, spacing=dict(x=1, y=1, unit="pixel"),
                layout="HWC", sampling="nearest", padding=dict(mode="edge"), channel=0, policy="core")
    req["patches"] = grid
    if name == "69-G":
        features = [(122, 539, 124, 579), (146, 644, 149, 681), (456, 538, 452, 577),
                    (905, 253, 906, 291), (282, 543, 283, 583), (541, 432, 537, 474),
                    (168, 433, 168, 466)]
        req.update(imageDataset="image",
                   alignment=landmarks([[v+.5 for v in p] for p in features], "similarity", False, 3))
        roi.update(id="crack", geometry=polygon((514, 272), (536, 263), (547, 275), (524, 281)))
        recipe["windows"] = [window("low", "keV", 1.595, 1.895), window("high", "keV", 6.195, 6.595)]
        grid.update(size=[24, 24], halo=2, overlap=[5, 5], extent=dict(x=510, y=259, width=41, height=27))
    else:
        if name != "swap":
            roi.update(coordinateSpace="physical", units=["m", "m"],
                       geometry=dict(kind="rectangle", x=2.5e-6, y=2.5e-6, width=4e-6, height=4e-6))
        if name == "B":
            req["alignment"] = supplied([-.5, 0, 4.5, 0, .5, 0], "Generated B, origin shifted by 1 um")
        elif name == "swap":
            roi.update(geometry=polygon((1, 1), (9, 1), (7, 5), (1, 7)))
            req["alignment"] = supplied([0, -.5, 4, .5, 0, 0], "Quarter turn about the field")
        elif name != "C":
            req["alignment"] = landmarks([(0, 0, 5, 0), (10, 0, 0, 0), (0, 8, 5, 4),
                                           (10, 8, 0, 4), (2, 2, 4, 1)], "affine", True, 1)
        if name == "mean":
            grid.update(overlap=[1, 1], sampling="bilinear", layout="CHW", policy="mean",
                        spacing=dict(x=1.3e-6, y=1.25e-6, unit="m"))
        else:
            grid.update(threshold=128)
        if name == "uncalibrated":
            recipe["windows"] = [window("bins", "bin", 0, 1)]
    if "alignment" in req:
        req["alignment"]["direction"] = "image-to-detector"
    return req


@dataclass
class Input:
    name: str
    files: dict
    resources: dict
    detector: np.ndarray | None
    axes: list
    image: np.ndarray
    image_axes: list
    refusal: str | None = None

    @property
    def request(self):
        return experiment(self.name, self.image.shape[1])


def gsf(path):
    raw = path.read_bytes()
    header, _, _ = raw.partition(b"\0")
    fields = {}
    for line in header.decode("ascii").splitlines()[1:]:
        key, value = line.split("=", 1)
        fields[key.strip()] = value.strip()
    w, h = int(fields["XRes"]), int(fields["YRes"])
    image = np.frombuffer(raw, offset=(len(header)//4+1)*4, dtype="<f4").reshape(h, w)
    # Gwyddion 2.67 gsffile.c imports edge offsets. xyzexport.c writes each
    # sample at offset + (index + 0.5) * pitch. Keep the header decimals exact
    # until the conversion to the descriptor's first sample center.
    axes = []
    for key, n in (("X", w), ("Y", h)):
        pitch = Decimal(fields.get(key+"Real", "1")) / n
        edge = Decimal(fields.get(key+"Offset", "0"))
        axes.append(axis(key.lower(), n, pitch, fields.get("XYUnits"), edge + pitch/2))
    return image, axes


def bmp(path):
    raw = path.read_bytes()
    w, h, planes, bits, compression = struct.unpack_from("<iiHHI", raw, 18)
    start, = struct.unpack_from("<I", raw, 10)
    if (raw[:2] != b"BM" or (w, h, planes, bits, compression, start) != (1024, 800, 1, 8, 0, 1078)):
        raise ValueError("Expected the original backscatter BMP")
    palette = np.frombuffer(raw, dtype="u1", offset=54, count=1024).reshape(256, 4)[:, :3]
    np.testing.assert_array_equal(palette, np.repeat(np.arange(256)[:, None], 3, axis=1))
    image = np.frombuffer(raw, dtype="u1", offset=start).reshape(h, w)[::-1]
    return image, [axis("x", w), axis("y", h)]


def acquisition(name, folder=None):
    if name not in (*REAL, *CONTROL):
        raise ValueError("Unknown experiment")
    if name in BCF:
        case = "bcf/bruker-" + BCF[name]
    elif name == "69-G":
        case = "edax/allende-69-g"
    else:
        case = "edax/control-" + (name.lower() if name in ("B", "C") else "a")
    if folder is None:
        folder = ROOT / ".cache/materialized/scientific" / case
    record = json.loads((ROOT / "catalog/cases/scientific" /
                         ("scientific-"+case.replace("/", "-")+".json")).read_text())
    files, resources = {}, {}
    for item in record["assets"]:
        path = folder/item["path"]
        key = {".gsf": "image", ".bmp": "image", ".spd": "detector", ".bcf": "detector",
               ".spc": "spectrum", ".ipr": "parameters"}[path.suffix]
        if name == "uncalibrated" and key == "spectrum":
            continue
        with path.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        if digest != item["sha256"] or path.stat().st_size != item["bytes"]:
            raise ValueError("Re-sync original "+item["path"])
        files[key] = path
        resources[key] = (digest, item["bytes"])
    if name in BCF:
        from bcf_measurements import occupancy
        from rsciio.bruker._api import BCF_reader
        reader = BCF_reader(str(files["detector"]))
        header = reader.header
        spec = header.spectra_data[0]
        image = np.asarray(header.image.images[0]["data"])
        h, w = image.shape
        payload = reader.get_file("EDSDatabase/SpectrumData0").get_as_BytesIO_string()
        short = occupancy(payload.getbuffer(), (h, w))
        known = {"TEM": (10, 13), "Hitachi": (240, 60630), "invalid": (87, 8680)}
        if short != known.get(name, (0, 0)):
            raise ValueError("BCF coverage changed")
        axes = [axis("x", w, header.x_res, "µm"), axis("y", h, header.y_res, "µm"),
                axis("energy", len(spec.data), spec.scale, "keV", spec.offset)]
        return Input(name, files, resources, None if short[1] else reader.parse_hypermap(index=0),
                     axes, image, [axis("x", w), axis("y", h)],
                     "MISSING_SPATIAL_COUNTS" if short[1] else None)
    data, axes = edax_map(files["detector"], files.get("spectrum"), files["parameters"])
    image, image_axes = (bmp if name == "69-G" else gsf)(files["image"])
    return Input(name, files, resources, data, axes, image, image_axes,
                 "MISSING_ALIGNMENT" if name == "C" else None)
