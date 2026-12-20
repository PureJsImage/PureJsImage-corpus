"""Read original microanalysis assets with RosettaSciIO and check native offsets."""
import struct
from importlib.metadata import version

import numpy as np


def axis(name, n, step=None, unit=None, origin=0):
    result = dict(id=name, length=n)
    if step is not None:
        result.update(coordinateType="linear", origin=float(origin), step=float(step), unit=unit)
    return result


def region(dataset, axes, display, left, top, values, **fixed):
    raw = np.atleast_2d(values)
    height, width = raw.shape
    return dict(dataset=dataset, axes=axes, sampleType=raw.dtype.name, values=raw.ravel().tolist(),
                selection=dict(displayAxes=display, x=left, y=top, width=width, height=height,
                               fixedIndices=[dict(axisId=a, index=i) for a, i in fixed.items()]))


def edax_map(path, spc, ipr):
    """Return a read-only Y,X,bin view. Never infer companions from file metadata."""
    with path.open("rb") as fp:
        header = fp.read(1068)
    revision, pixels, w, h, n, size, start, frames = struct.unpack_from("<8I", header, 16)
    if (header[:16] != b"MAPSPECTRA_DATA\0" or revision != 1001 or pixels != w*h
            or size not in (1, 2) or start != 1068 or not frames
            or path.stat().st_size != start + w*h*n*size):
        raise ValueError("Unrecognized SPD")
    raw = np.memmap(path, mode="r", offset=start, dtype=f"<u{size}", shape=(h, w, n))
    dx, dy = struct.unpack_from("<ff", ipr.read_bytes(), 64) if ipr else (None, None)
    if spc:
        data = spc.read_bytes()
        step = struct.unpack_from("<I", data, 384)[0] / 1000
        origin, = struct.unpack_from("<f", data, 448)
    else:
        step, origin = None, 0
    return raw, [axis("energy", n, step, "keV", origin), axis("x", w, dx, "µm"), axis("y", h, dy, "µm")]


def edax_reference(path):
    control = path.name == "map.spd"
    if not control:
        from rsciio.edax import file_reader
    regions = []
    if path.suffix == ".spd":
        ipr, = path.parent.glob("*.ipr")
        spc = path.with_suffix(".spc")
        data, axes = edax_map(path, spc, ipr)
        h, w, n = data.shape
        x, y, bin0 = (1, 1, 0) if control else (3, 2, 70)
        if not control:
            result = file_reader(str(path), spc_fname=str(spc), ipr_fname=str(ipr),
                                 lazy=True, chunks=(8, 64, n))[0]
            observed = result["data"]
            if observed.shape != data.shape or observed.dtype != data.dtype:
                raise ValueError("SPD shape or dtype disagreement")
            for a, b in zip(axes[::-1], result["axes"], strict=True):
                if (a["id"] != b["name"].lower() or a["origin"] != b["offset"]
                        or a["step"] != b["scale"] or a["unit"] != b["units"]):
                    raise ValueError(f"SPD calibration disagreement for {a['id']}")
            for u, v in ((x, y), (w-3, h-4)):
                np.testing.assert_array_equal(data[v:v+2, u:u+3], np.asarray(observed[v:v+2, u:u+3]))
        regions.extend([
            region("map", axes, ["energy", "x"], bin0, x, data[y, x:x+3, bin0:bin0+12], y=y),
            region("map", axes, ["x", "y"], w-3, h-4, data[h-4:h-1, w-3:, bin0], energy=bin0),
        ])
    else:
        spc = path
    raw = spc.read_bytes()
    start, length = struct.unpack_from("<IH", raw, 28)
    values = np.frombuffer(raw, dtype="<u4", count=length, offset=start)
    origin, = struct.unpack_from("<f", raw, 448)
    step = struct.unpack_from("<I", raw, 384)[0] / 1000
    if not control:
        current = file_reader(str(spc))[0]
        np.testing.assert_array_equal(values, current["data"])
        spec, = current["axes"]
        if (spec["scale"], spec["offset"]) != (step, origin):
            raise ValueError("SPC calibration disagreement")
    i = 0 if control else 70
    regions.append(region("spectrum", [axis("energy", length, step, "keV", origin)],
                          ["energy"], i, 0, values[i:i+12]))
    return ("numpy" if control else "rosettasciio"), regions


def mla_reference(path):
    from rsciio.mla_xpoints import file_reader
    result, = file_reader(str(path))
    spectra = result["data"]
    headers = result["original_metadata"]["spectrum_headers"]
    links = result["original_metadata"]["jkf"]
    fields = np.column_stack([headers[k] for k in
                              ("x", "y", "width", "height", "bse_mode", "bse_mode_fraction")])
    ids = np.column_stack([links[k] for k in ("frame", "particle", "grain")])
    n, bins = spectra.shape
    regions = []
    for first in (0, 2111, n-2):
        span = slice(first, first+2)
        axes = [axis("field", 12), axis("record", n)]
        regions.append(region("points", axes, ["field", "record"], 0, first,
                              fields[span].astype("float64")))
        regions.append(region("points", axes, ["field", "record"], 9, first,
                              ids[span].astype("float64")))
        regions.append(region("spectra", [axis("energy", bins), axis("record", n)],
                              ["energy", "record"], 48, first, spectra[span, 48:64]))
    return "rosettasciio", regions


def reference(path, family, domain):
    if domain != "scientific":
        raise ValueError("Expected scientific microanalysis input")
    method = {"edax": edax_reference, "mla-xpoints": mla_reference}[family]
    package, regions = method(path)
    return dict(evidence=dict(implementation=package, version=version(package), result="success",
                              operation="microanalysis.py"), regions=regions)
