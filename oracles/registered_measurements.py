"""Independently calculate registered detector selections and prediction tiles."""
from math import ceil
import json
import hashlib
import numpy as np


def same(actual, expected, field):
    if actual != expected:
        raise ValueError(f"{field} differs")


def close(actual, expected, field):
    np.testing.assert_allclose(actual, expected, rtol=0, atol=1e-9, err_msg=field)


def points(sequence):
    return np.array([(p["x"], p["y"]) for p in sequence], dtype=np.float64)


def coefficients(evidence):
    if evidence["kind"] == "supplied":
        return np.vstack([np.reshape(evidence["matrix"], (2, 3)), [0, 0, 1]])
    train = [p for p in evidence["pairs"] if p["role"] == "fit"]
    x = points(p["from"] for p in train)
    y = points(p["to"] for p in train)
    if evidence["model"] == "similarity":
        z = x[:, 0] + 1j*x[:, 1]
        if evidence["reflected"]:
            z = z.conj()
        (a, b), _, rank, _ = np.linalg.lstsq(np.column_stack((z, np.ones(len(z)))),
                                            y[:, 0] + 1j*y[:, 1], rcond=None)
        same(rank, 2, "similarity rank")
        result = np.array([[a.real, -a.imag, b.real], [a.imag, a.real, b.imag], [0, 0, 1]])
        if evidence["reflected"]:
            result[:, 1] *= -1
    else:
        matrix, _, rank, _ = np.linalg.lstsq(np.column_stack((x, np.ones(len(x)))), y, rcond=None)
        same(rank, 3, "affine rank")
        result = np.vstack([matrix.T, [0, 0, 1]])
        # The rational control has exact half-integer coefficients.
        nearest = np.round(2*result)/2
        result = np.where(np.abs(nearest-result) < 1e-12, nearest, result)
    same(bool(np.linalg.det(result) < 0), evidence["reflected"], "reflection")
    return result


def check_fit(alignment, evidence, matrix):
    close(alignment["forward"], matrix[:2].ravel(), "forward transform")
    close(alignment["inverse"], np.linalg.inv(matrix)[:2].ravel(), "inverse transform")
    same(alignment["physicalAlignment"], "unverified", "physical alignment claim")
    if evidence["kind"] != "landmarks":
        return
    report = alignment["diagnostics"]
    for key in ("model", "reflected"):
        same(report[key], evidence[key], key)
    for label, role in (("training", "fit"), ("checkpoints", "checkpoint")):
        indices = [i for i, p in enumerate(evidence["pairs"]) if p["role"] == role]
        group = report[label]
        same(group["count"], len(indices), label)
        same(group["unit"], "destination pixels", label+" unit")
        distances = []
        for i, residual in zip(indices, group["errors"], strict=True):
            same(residual["index"], i, label+" index")
            pair = evidence["pairs"][i]
            a, b = points((pair["from"], pair["to"]))
            d = matrix[:2] @ np.append(a, 1) - b
            distances.append(np.linalg.norm(d))
            close([residual["dx"], residual["dy"], residual["distance"]],
                  [*d, distances[-1]], label+" residual")
        close(group["rms"], np.sqrt(np.mean(np.square(distances))), label+" RMS")
        close(group["maximum"], max(distances), label+" maximum")


def contains(geometry, x, y):
    if geometry["kind"] == "rectangle":
        return ((geometry["x"] <= x) & (x < geometry["x"]+geometry["width"]) &
                (geometry["y"] <= y) & (y < geometry["y"]+geometry["height"]))
    # Winding number with explicit inclusion of points on an edge.
    poly = points(geometry["points"])
    edge = np.zeros_like(x, dtype=bool)
    winding = np.zeros_like(x, dtype=int)
    for (u, v), (s, t) in zip(poly, np.roll(poly, -1, axis=0), strict=True):
        area = (s-u)*(y-v)-(t-v)*(x-u)
        edge |= (area == 0) & ((x-u)*(x-s) + (y-v)*(y-t) <= 0)
        winding += (v <= y) & (t > y) & (area > 0)
        winding -= (v > y) & (t <= y) & (area < 0)
    return edge | (winding != 0)


def native_region(case, roi, matrix):
    geom = roi["geometry"]
    if geom["kind"] == "rectangle":
        x, y = geom["x"], geom["y"]
        end, bottom = x+geom["width"], y+geom["height"]
        corners = np.array([[x, y], [end, y], [end, bottom], [x, bottom]])
    else:
        corners = points(geom["points"])
    physical = np.eye(3)
    if roi["coordinateSpace"] == "physical":
        for i, a in enumerate(case.image_axes):
            same(a["unit"], roi["units"][i], "physical unit")
            physical[i, i] = a["step"]
            physical[i, 2] = a["origin"] - .5*a["step"]
    vertices = (matrix @ np.linalg.inv(physical) @
                np.column_stack([corners, np.ones(len(corners))]).T)[:2].T
    h, w, _ = case.detector.shape
    start = np.floor(vertices.min(axis=0)).astype(int)
    stop = np.ceil(vertices.max(axis=0)).astype(int)
    x0, y0 = np.maximum(start, 0)
    x1, y1 = np.minimum(stop, (w, h))
    bounds = dict(x=int(x0), y=int(y0), width=int(x1-x0), height=int(y1-y0))
    clipped = bool(np.any(start < 0) or np.any(stop > (w, h)))
    # Enumerate the full small detector grid independently of the candidate bounds.
    yy, xx = np.indices((h, w))
    homogeneous = np.stack((xx.ravel()+.5, yy.ravel()+.5, np.ones(h*w)))
    raw = np.linalg.solve(matrix, homogeneous)
    valid = (raw[0] >= 0) & (raw[0] < case.image.shape[1]) & (raw[1] >= 0) & (raw[1] < case.image.shape[0])
    a, b, _ = physical @ raw
    chosen = (valid & contains(geom, a, b)).reshape(h, w)
    indices = np.flatnonzero(chosen)
    mask = chosen[y0:y1, x0:x1].astype("uint8")
    same(int(mask.sum()), len(indices), "conservative bounds")
    values = case.detector[chosen].astype(">u4")
    return (dict(vertices=[dict(x=x, y=y) for x, y in vertices], selected=len(indices),
                 bounds=bounds, clipped=clipped), indices, mask, values)


def check_axis(axis, expected):
    same(axis["length"], expected["length"], axis["id"]+" length")
    same(axis.get("unit"), expected.get("unit"), axis["id"]+" unit")
    coords = axis["coordinates"]
    same(coords["type"], expected.get("coordinateType", "index"), axis["id"]+" coordinates")
    if "step" in expected:
        close([coords["origin"], coords["step"]], [expected["origin"], expected["step"]],
              axis["id"]+" origin/step")


def native_windows(case, windows, spectrum):
    energy, = [a for a in case.axes if a["id"] == "energy"]
    bins = np.arange(len(spectrum))
    selected, sums = [], []
    for item in windows:
        if item["unit"] == "bin":
            centers = bins
        else:
            same(item["unit"], energy["unit"], "energy unit")
            centers = energy["origin"]+bins*energy["step"]
        take = (centers >= item["from"]) & (centers <= item["to"])
        selected.append(dict(item, indices=bins[take].tolist()))
        sums.append(dict(name=item["name"], counts=int(spectrum[take].sum())))
    return selected, sums


def array(path, dtype, shape):
    # Bound the read to the independently computed extent. Never use pickle.
    n = int(np.prod(shape))
    if path.stat().st_size > 4096 + n*np.dtype(dtype).itemsize:
        raise ValueError(f"Oversized {path.name}")
    with path.open("rb") as stream:
        same(np.lib.format.read_magic(stream), (1, 0), path.name+" version")
        dimensions, fortran, actual = np.lib.format.read_array_header_1_0(stream, max_header_size=4096)
        same((dimensions, fortran, actual), (shape, False, np.dtype(dtype)), path.name+" header")
        data = np.fromfile(stream, dtype=dtype, count=n)
        same(stream.read(1), b"", path.name+" trailing bytes")
        return data.reshape(shape)


def compare_values(actual, expected, linear, label):
    if linear:
        np.testing.assert_allclose(actual, expected, rtol=1e-6, atol=1e-5, err_msg=label)
    else:
        np.testing.assert_array_equal(actual, expected, err_msg=label)


def slices(length, size, stride, halo):
    """Split adjacent overlapping valid spans at the lower integer midpoint."""
    spans = [(0, size-2*halo)]
    while spans[-1][1] < length:
        x, y = spans[-1]
        spans.append((x+stride, y+stride))
    boundaries = [0] + [(a[1]+b[0])//2 for a, b in zip(spans, spans[1:])] + [length]
    return [(s-halo, lo-s+halo, hi-lo) for (s, _), lo, hi in zip(spans, boundaries, boundaries[1:])]


def check_patches(folder, case, grid, saved):
    """Sample one complete small image, then compare extracted patches and placement."""
    spacing = grid["spacing"]
    dx, dy = spacing["x"], spacing["y"]
    if spacing["unit"] != "pixel":
        dx /= abs(case.image_axes[0]["step"])
        dy /= abs(case.image_axes[1]["step"])
    extent = grid.get("extent", dict(x=0, y=0, width=case.image.shape[1], height=case.image.shape[0]))
    width, height = ceil(extent["width"]/dx), ceil(extent["height"]/dy)
    transform = np.array([[dx, 0, extent["x"]], [0, dy, extent["y"]], [0, 0, 1]])
    for key in ("gridToBase", "gridToLevel"):
        close(saved[key], transform[:2].ravel(), key)
    close(saved["levelToBase"], [1, 0, 0, 0, 1, 0], "levelToBase")
    same((saved["width"], saved["height"], saved["level"]), (width, height, 0), "output grid")
    gy, gx = np.indices((height, width))
    u, v = (gx+.5)*dx, (gy+.5)*dy
    valid = (u < extent["width"]) & (v < extent["height"])
    u += extent["x"]
    v += extent["y"]
    linear = grid["sampling"] == "bilinear"
    if linear:
        from scipy.ndimage import map_coordinates
        image = map_coordinates(case.image, (v-.5, u-.5), mode="nearest", order=1, output=np.float32)
    else:
        image = case.image[np.clip(v.astype(int), 0, case.image.shape[0]-1),
                           np.clip(u.astype(int), 0, case.image.shape[1]-1)]
    same(saved["dtype"], image.dtype.name, "patch sample type")
    w, h = grid["size"]
    halo = grid["halo"]
    step_x = w-2*halo-grid["overlap"][0]
    step_y = h-2*halo-grid["overlap"][1]
    cols = slices(width, w, step_x, halo)
    rows = slices(height, h, step_y, halo)
    count = len(cols)*len(rows)
    same((saved["count"], saved["stride"], len(saved["geometry"])), (count, [step_x, step_y], count),
         "patch partition")
    patches = array(folder/"patches.npy", ">f8", (count, 2, h, w))
    reconstructed, denominator = np.zeros((2, height, width))
    prediction = image >= grid["threshold"] if "threshold" in grid else image
    for index, tile in enumerate(saved["geometry"]):
        row, col = divmod(index, len(cols))
        x, left, cw = cols[col]
        y, top, ch = rows[row]
        same((tile["index"], tile["id"], tile["x"], tile["y"], tile["halo"]),
             (index, saved["id"]+"/"+str(index), x, y, halo), f"patch {index} identity")
        same(tile["core"], dict(x=left, y=top, width=cw, height=ch), f"patch {index} core")
        same(tile["shape"], [h, w, 1] if grid["layout"] == "HWC" else [1, h, w], "layout")
        matrix = transform @ np.array([[1, 0, x], [0, 1, y], [0, 0, 1]])
        for key in ("toBase", "toLevel"):
            close(tile[key], matrix[:2].ravel(), f"patch {index} {key}")
        close(tile["fromBase"], np.linalg.inv(matrix)[:2].ravel(), f"patch {index} inverse")
        j, i = np.mgrid[y:y+h, x:x+w]
        samples = np.s_[np.clip(j, 0, height-1), np.clip(i, 0, width-1)]
        inside = (i >= 0) & (i < width) & (j >= 0) & (j < height) & valid[samples]
        np.testing.assert_array_equal(patches[index, 1], inside, err_msg=f"patch {index} validity")
        compare_values(patches[index, 0], image[samples], linear, f"patch {index} input")
        if grid["policy"] == "mean":
            take = np.s_[halo:h-halo, halo:w-halo]
        else:
            take = np.s_[top:top+ch, left:left+cw]
        use = inside[take]
        pixels = (j[take][use], i[take][use])
        denominator[pixels] += 1
        reconstructed[pixels] += prediction[pixels]
    if grid["policy"] == "core":
        np.testing.assert_array_equal(denominator, valid)
    reconstructed /= np.maximum(denominator, 1)
    np.testing.assert_array_equal(reconstructed, np.where(valid, prediction, 0))
    output, weight = array(folder/"stitch.npy", ">f8", (2, height, width))
    np.testing.assert_array_equal(weight, denominator, err_msg="overlap denominator")
    compare_values(output, reconstructed, linear, "stitch")
    return dict(width=width, height=height, count=count, positive=int((reconstructed > 0).sum()),
                covered=int((denominator > 0).sum()))


def read_json(path):
    if path.stat().st_size > 2**20:
        raise ValueError("Oversized JSON")
    return json.loads(path.read_text())


def verify(folder, case):
    if case.refusal:
        raise ValueError("A refused experiment must not produce a result")
    manifest = read_json(folder/"measurement.json")
    job = manifest["job"]
    req = case.request
    actual = job["request"]
    align = dict(actual["alignment"])
    pair = align.pop("pairId")
    same(len(pair), 64, "pair ID length")
    same(dict(actual, alignment=align), req, "experiment inputs")
    for role, axes in (("image", case.image_axes), ("detector", case.axes)):
        plane = job[role]
        expected = {"detector"} if "image" not in case.resources else (
            {"image"} if role == "image" else set(case.resources)-{"image"})
        same(plane["identity"]["datasetId"], req[role+"Dataset"], role+" dataset")
        resources = {r["id"]: (r["identity"]["digest"], r["identity"]["size"])
                     for r in plane["identity"]["resources"]}
        same(resources, {k: case.resources[k] for k in expected}, role+" identity")
        recorded = {a["id"]: a for a in plane["descriptor"]["axes"]}
        same(set(recorded), {a["id"] for a in axes}, role+" axes")
        for a in axes:
            check_axis(recorded[a["id"]], a)
    matrix = coefficients(req["alignment"])
    check_fit(job["alignment"], req["alignment"], matrix)
    region, ids, mask, samples = native_region(case, req["recipe"]["roi"], matrix)
    for field in ("bounds", "selected", "clipped"):
        same(job["region"][field], region[field], field)
    close(points(job["region"]["vertices"]), points(region["vertices"]), "detector vertices")
    spectrum = samples.sum(axis=0, dtype=np.uint64)
    windows, sums = native_windows(case, req["recipe"]["windows"], spectrum)
    same(job["windows"], windows, "channel membership")
    same(job["channels"], len(spectrum), "channel count")
    for filename, values, dtype in (("mask", mask, "u1"), ("samples", samples, ">u4"),
                                     ("values", spectrum, ">f8")):
        raw = array(folder/(filename+".npy"), dtype, values.shape)
        np.testing.assert_array_equal(raw, values, err_msg=filename)
    grid = req.get("patches")
    patches = check_patches(folder, case, grid, job["patches"]) if grid else None
    summary = dict(schemaVersion=1, operation="registered-spectrum", unit="counts", channels=len(spectrum),
                   total=int(spectrum.sum()), included=len(ids), bounds=region["bounds"], windows=sums,
                   status="partial" if region["clipped"] else "complete", invalid=0, missingCoverage=0,
                   outsideRoi=mask.size-len(ids), physicalAlignment="unverified", subset=True, patches=patches)
    same(read_json(folder/"summary.json"), summary, "result summary")
    expected_files = {"values.npy", "mask.npy", "samples.npy", "project.json", "summary.json", "preview.bmp"}
    if patches:
        expected_files.update(["stitch.npy", "patches.npy"])
    same(set(manifest["files"]), expected_files, "artifact inventory")
    def check_file(filename, record):
        file = folder / filename
        if file.stat().st_size > 16*1024**2:
            raise ValueError("Oversized artifact")
        same(record, dict(bytes=file.stat().st_size, sha256=hashlib.sha256(file.read_bytes()).hexdigest()),
             filename+" receipt")
    for filename in expected_files:
        check_file(filename, manifest["files"][filename])
    check_file("measurement.json", read_json(folder/"complete.json")["manifest"])
    return {"input": case.name, "indices": ids.tolist(), "summary": summary}
