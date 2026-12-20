"""Second acquisition checks. Use explicit offsets to resolve ambiguous conventions."""
from importlib.metadata import version
import struct

import numpy as np

from microanalysis import axis, region
from selection import samples


def tia(path):
    from rsciio.tia import file_reader
    signal, = file_reader(str(path))
    data = signal["data"]
    binary = path if path.suffix == ".ser" else path.with_name(path.stem+"_1.ser")
    raw = binary.read_bytes()
    count, table, rank = struct.unpack_from("<IQI", raw, 18)
    offsets = np.frombuffer(raw, dtype="<u8", count=count*2, offset=table).astype(int)
    if rank == 2:
        # Position tags give the sampled pixel centers. Header dimension
        # offsets describe the raster edges and may have a nonzero element.
        if data.shape != (5, 5, 4000) or count != 25:
            raise ValueError("Unexpected SER grid")
        xy = np.array([struct.unpack_from("<dd", raw, p+8) for p in offsets[count:]]).reshape(5, 5, 2)
        x, y = xy[0, :, 0], xy[:, 0, 1]
        dx, dy = x[1]-x[0], y[1]-y[0]
        np.testing.assert_allclose(xy, np.stack(np.meshgrid(x, y), axis=-1), rtol=0, atol=1e-20)
        for i, p in enumerate(offsets[:count]):
            np.testing.assert_array_equal(data[i//5, i%5],
                                          np.frombuffer(raw, "<u4", count=4000, offset=p+26))
        origin, step, element = struct.unpack_from("<ddI", raw, offsets[0])
        axes = [axis("x", 5, dx, "m", x[0]), axis("y", 5, dy, "m", y[0]),
                axis("energy", 4000, step, "eV", origin-element*step)]
        return [region("spectra", axes, ["energy", "x"], 120, 1, data[3, 1:4, 120:136], y=3),
                region("spectra", axes, ["x", "y"], 0, 1, data[1:4, :, 22], energy=22)]
    if data.shape != (5, 128, 128) or count != 5:
        raise ValueError("Unexpected diffraction preview")
    for i, p in enumerate(offsets[:count]):
        stored = np.frombuffer(raw, "<i4", count=128*128, offset=p+50).reshape(128, 128)
        np.testing.assert_array_equal(stored[::-1], data[i])
    axes = [axis("element", count)]
    for i, key in enumerate(("x", "y")):
        origin, step, anchor = struct.unpack_from("<ddI", raw, offsets[0]+20*i)
        item = signal["axes"][2-i]
        if item["units"] != "1 / nm" or not np.isclose(item["scale"]*1e9, step, rtol=1e-12):
            raise ValueError("Diffraction axis must be reciprocal length")
        axes.append(axis(key, 128, step, "1/m", origin-step*anchor))
    return [region("ser-1/images", axes, ["x", "y"], 60, 67, data[i, 67:70, 60:65], element=i)
            for i in (0, 4)]


def merlin(path):
    from rsciio.quantumdetector import file_reader
    if path.name.startswith("Quad"):
        frame = file_reader(str(path))[0]["data"]
        raw = np.fromfile(path, dtype=">u4", offset=768).reshape(512, 512)
        np.testing.assert_array_equal(frame, raw[::-1])
        return [samples(frame[None], ["frame", "ky", "kx"], dataset="diffraction")]
    # Eight trigger groups. An inferred 4 by 2 trajectory is not stipulated.
    header = path.with_suffix(".hdr").read_text()
    if "Frames per Trigger (Number):\t1\n" not in header:
        raise ValueError("Unexpected trigger grouping")
    frames = file_reader(str(path), navigation_shape=(8,))[0]["data"]
    raw = np.fromfile(path, dtype="u1").reshape(8, -1)[:, 384:].reshape(8, 256, 256)
    np.testing.assert_array_equal(frames, raw[:, ::-1, :])
    axes = [axis(k, n) for k, n in zip(["kx", "ky", "scanX", "scanY"], (256, 256, 1, 8))]
    return [region("diffraction", axes, ["kx", "ky"], 71, 107,
                   frames[i, 107:110, 71:76], scanX=0, scanY=i) for i in (1, 4, 7)]


def oxford(path):
    import h5py
    regions = []
    with h5py.File(path) as file:
        group = file["1/EBSD"]
        header, data = group["Header"], group["Data"]
        w, h = (int(header[k+" Cells"][0]) for k in "XY")
        axes = [axis(k.lower(), n, float(header[k+" Step"][0]), "µm") for k, n in zip("XY", (w, h))]
        order = np.lexsort((data["X"][:].ravel(), data["Y"][:].ravel()))
        for coord, expected in zip("XY", np.indices((h, w))[::-1]):
            step = float(header[coord+" Step"][0])
            np.testing.assert_array_equal(data[coord][:].ravel()[order].reshape(h, w), expected*step)
        phase = data["Phase"][:].ravel()[order].reshape(h, w)
        # Include a boundary between indexed and unindexed locations.
        y, x = np.where(np.diff(phase.astype(int), axis=1) != 0)
        j = len(y)//2
        left, top = int(np.clip(x[j]-1, 0, w-5)), int(np.clip(y[j]-1, 0, h-3))
        for field in ("Phase", "Error", "Euler", "Band Contrast"):
            is_angle = field == "Euler"
            values = data[field][:][order].reshape(h, w, -1)[:, :, 2 if is_angle else 0]
            extra = [axis("euler", 3)] if is_angle else []
            regions.append(region("/1/EBSD/Data/"+field, axes+extra, ["x", "y"], left, top,
                                  values[top:top+3, left:left+5], **({"euler": 2} if is_angle else {})))
    return regions


def channel_text(path):
    text = path.read_text(encoding="cp1252").splitlines()
    start = next(i for i, line in enumerate(text) if line.startswith("Phase\tX\tY\tBands"))
    cells = {l.split()[0]: float(l.split()[1]) for l in text[:start]
             if l.startswith(("XCells", "YCells", "XStep", "YStep"))}
    w, h = int(cells["XCells"]), int(cells["YCells"])
    rows = np.loadtxt(text[start+1:]).reshape(h, w, 11)
    yy, xx = np.indices((h, w))
    np.testing.assert_array_equal(rows[:, :, 1], xx*cells["XStep"])
    np.testing.assert_array_equal(rows[:, :, 2], yy*cells["YStep"])
    result = samples(rows, ["y", "x"], components=True, dataset="orientation-map")
    result["axes"] = [axis(k.lower(), n, cells[k+"Step"], "µm") for k, n in zip("XY", (w, h))]
    return [result]


def reference(path, family, domain):
    if domain != "scientific":
        raise ValueError("Expected a scientific acquisition")
    if family == "fit2d-mask":
        import fabio
        with fabio.open(str(path)) as image:
            regions = [samples(image.data, ["y", "x"], origin=(485, 192), dataset="mask")]
        package = "fabio"
    else:
        package, method = {"tia-emi": ("rosettasciio", tia), "tia-ser": ("rosettasciio", tia),
                           "ebsd-text": ("numpy", channel_text), "h5oina": ("h5py", oxford),
                           "mib": ("rosettasciio", merlin)}[family]
        regions = method(path)
    return dict(evidence=dict(implementation=package, version=version(package), result="success",
                              operation="acquisition_variants.py"), regions=regions)


def compare_oxford(folder):
    """Compare the two original 187-11_121 exports without a shared error-code assumption."""
    import h5py
    base = "kam-187-11-121/187-11_121"
    text = (folder/"ebsd-text"/(base+".ctf")).read_text(encoding="cp1252").splitlines()
    first = next(i for i, line in enumerate(text) if line.startswith("Phase\tX\tY\tBands")) + 1
    ctf = np.loadtxt(text[first:])
    with h5py.File(folder/"h5oina"/(base+".h5oina")) as file:
        data = file["1/EBSD/Data"]
        order = np.lexsort((data["X"][:], data["Y"][:]))
        for col, key in [(0, "Phase"), (1, "X"), (2, "Y"), (3, "Bands"),
                         (9, "Band Contrast"), (10, "Band Slope")]:
            np.testing.assert_array_equal(data[key][:][order], ctf[:, col])
        # CTF stores degrees to four decimals. H5OINA stores float32 radians.
        for key, cols in [("Euler", slice(5, 8)), ("Mean Angular Deviation", 8)]:
            np.testing.assert_allclose(np.degrees(data[key][:][order]), ctf[:, cols], rtol=0, atol=1e-4)
        codes, counts = np.unique(np.column_stack([ctf[:, 4], data["Error"][:][order]]),
                                  return_counts=True, axis=0)
        np.testing.assert_array_equal(codes, [[0, 1], [3, 2], [5, 0]])
        np.testing.assert_array_equal(counts, [13068, 3155, 9481])
        print(f"Compared {len(order)} Oxford observations")


if __name__ == "__main__":
    from pathlib import Path
    compare_oxford(Path(".cache/materialized/scientific"))
