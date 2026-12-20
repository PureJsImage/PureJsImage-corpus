"""Independently calculate registered detector selections and prediction tiles."""
from math import ceil
import json
import hashlib
import numpy as np


def same(actual, expected, field):
    # In Python True == 1 and False == 0. Keep the JSON types distinct at any depth.
    if isinstance(expected, dict) and isinstance(actual, dict) and actual.keys() == expected.keys():
        for key, value in expected.items():
            same(actual[key], value, f"{field}.{key}")
    elif isinstance(expected, (list, tuple)) and type(actual) is type(expected):
        for index, (value, wanted) in enumerate(zip(actual, expected, strict=True)):
            same(value, wanted, f"{field}[{index}]")
    elif isinstance(actual, bool) != isinstance(expected, bool) or actual != expected:
        raise ValueError(f"{field} differs")


def close(actual, expected, field):
    same(np.shape(actual), np.shape(expected), field+" shape")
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
        same(alignment["diagnostics"], None, "supplied transform diagnostics")
        return
    report = alignment["diagnostics"]
    for key in ("model", "reflected"):
        same(report[key], evidence[key], key)
    train = points(p["from"] for p in evidence["pairs"] if p["role"] == "fit")
    affine = evidence["model"] == "affine"
    same(report["minimal"], len(train) == (3 if affine else 2), "minimal fit")
    condition = np.linalg.cond(train-train.mean(axis=0)) if affine else 1
    close(report["condition"], condition, "fit condition")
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


def check_footprint(case, matrix, saved):
    """Intersect both acquisition rectangles in detector coordinates."""
    from scipy.spatial import ConvexHull, HalfspaceIntersection
    h, w = case.detector.shape[:2]
    height, width = case.image.shape
    # Each vertex must satisfy 0 <= (x, y, image_x, image_y) <= the axis lengths.
    basis = np.vstack((np.eye(3)[:2], np.linalg.inv(matrix)[:2]))
    limits = np.outer([w, h, width, height], [0, 0, 1])
    planes = np.vstack((-basis, basis-limits))
    # All the pinned experiments cover the detector center.
    corners = HalfspaceIntersection(planes, np.array([w/2, h/2])).intersections
    polygon = corners[ConvexHull(corners).vertices]
    if np.linalg.det(matrix) < 0:
        polygon = polygon[::-1]
    actual = points(saved)
    same(actual.shape, polygon.shape, "overlap footprint shape")
    first = np.argmin(np.linalg.norm(polygon-actual[0], axis=1))
    close(actual, np.roll(polygon, -first, axis=0), "overlap footprint")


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
    image_corners = np.linalg.solve(physical, np.column_stack([corners, np.ones(len(corners))]).T)
    # The metre-valued control edges are exact decimal multiples of the pitch.
    # Remove roundoff before rounding outwards. Membership still uses the original ROI.
    if roi["coordinateSpace"] == "physical":
        nearest = np.rint(image_corners)
        image_corners = np.where(np.abs(nearest-image_corners) < 1e-12, nearest, image_corners)
    vertices = (matrix @ image_corners)[:2].T
    h, w, _ = case.detector.shape
    start = np.floor(vertices.min(axis=0)).astype(int)
    stop = np.ceil(vertices.max(axis=0)).astype(int)
    (x0, y0), (x1, y1) = np.clip([start, stop], 0, (w, h))
    bounds = dict(x=int(x0), y=int(y0), width=int(x1-x0), height=int(y1-y0))
    source = image_corners[:2].T
    clipped = bool(np.any(start < 0) or np.any(stop > (w, h))
                   or np.any(source < 0) or np.any(source > case.image.shape[::-1]))
    # Enumerate the full small detector grid independently of the candidate bounds.
    yy, xx = np.indices((h, w))
    homogeneous = np.stack((xx.ravel()+.5, yy.ravel()+.5, np.ones(h*w)))
    raw = np.linalg.solve(matrix, homogeneous)
    valid = (raw[0] >= 0) & (raw[0] < case.image.shape[1]) & (raw[1] >= 0) & (raw[1] < case.image.shape[0])
    a, b, _ = physical @ raw
    inside = contains(geom, a, b)
    outside_overlap = int(np.count_nonzero(inside & ~valid))
    chosen = (valid & inside).reshape(h, w)
    indices = np.flatnonzero(chosen)
    mask = chosen[y0:y1, x0:x1].astype("uint8")
    same(int(mask.sum()), len(indices), "conservative bounds")
    values = case.detector[chosen].astype(">u4")
    return (dict(vertices=[dict(x=x, y=y) for x, y in vertices], selected=len(indices),
                 bounds=bounds, clipped=clipped, outsideOverlap=outside_overlap,
                 outsideRoi=mask.size-len(indices)-outside_overlap), indices, mask, values)


def calibration_source(reader, key):
    letter = key.upper()
    if reader == "bcf":
        locator = ("SpectrumData0/TRTSpectrumHeader/CalibAbs,CalibLin" if key == "energy"
                   else "TRTSEMData/D"+letter)
        return "embedded", "detector", locator
    if reader == "gsf":
        return "derived", "image", f"gsf:header:{letter}Real,{letter}Res,{letter}Offset,XYUnits"
    if key == "energy":
        return "sidecar", "spectrum", "SPC/startEnergy,evPerChan"
    return "sidecar", "parameters", "IPR/mpp"+letter


def check_axis(axis, expected, reader):
    kind = "spectral" if axis["id"] == "energy" else "index" if reader == "bmp" else "space"
    same(axis["kind"], kind, axis["id"]+" kind")
    same(axis["length"], expected["length"], axis["id"]+" length")
    same(axis.get("unit"), expected.get("unit"), axis["id"]+" unit")
    coords = axis["coordinates"]
    same(coords["type"], expected.get("coordinateType", "index"), axis["id"]+" coordinates")
    if "step" in expected:
        np.testing.assert_allclose([coords["origin"], coords["step"]],
                                   [expected["origin"], expected["step"]],
                                   rtol=0, atol=abs(expected["step"])*1e-9,
                                   err_msg=axis["id"]+" origin/step")
        cal = axis["calibration"]
        same((cal["kind"], cal["resourceId"], cal["locator"]), calibration_source(reader, axis["id"]),
             axis["id"]+" calibration source")
    elif "calibration" in axis:
        raise ValueError(f"Unexpected calibration for {axis['id']}")


def check_sources(job, case, req):
    """Rebuild both identities from pinned resources and check each ordered descriptor."""
    pair = {}
    bcf = "image" not in case.resources
    for role, axes in (("image", case.image_axes), ("detector", case.axes)):
        image = role == "image"
        if bcf:
            ids, reader = ["detector"], "bcf"
        elif image:
            ids, reader = ["image"], case.files["image"].suffix[1:]
        else:
            ids, reader = sorted(set(case.resources)-{"image"}), "edax"
        resources = []
        for key in ids:
            digest, size = case.resources[key]
            resource = dict(kind="content", stability="content-addressed", strength="strong",
                            algorithm="sha256", digest=digest, size=size)
            resources.append(dict(id=key, identity=resource))
        pair[role] = dict(kind="scientific-dataset", datasetId=req[role+"Dataset"],
                          reader=dict(id="purejsimage/"+reader, version="1.0.0"), resources=resources)
        same(job[role]["identity"], pair[role], role+" identity")
        saved = job[role]["descriptor"]
        same(saved["schemaVersion"], 1, role+" descriptor version")
        lengths = [dict(axisId=a["id"], length=a["length"]) for a in axes]
        same(saved["levels"], [dict(level=0, axisLengths=lengths)], role+" native level")
        if not image:
            components = [dict(id="counts", kind="intensity", unit="counts")]
        elif reader == "bmp":
            components = [dict(id=c, kind=c) for c in ("red", "green", "blue")]
        else:
            components = [dict(id="value", kind="intensity" if bcf else "scalar")]
        same(saved["components"], components, role+" components")
        # RosettaSciIO narrows the hypermap by observed count range. The public
        # Bruker count grid always expands the packed records to uint32.
        dtype = case.image.dtype.name if image else "uint32" if bcf else case.detector.dtype.name
        same(saved["sampleType"], dtype, role+" sample type")
        same([a["id"] for a in saved["axes"]], [a["id"] for a in axes], role+" axis order")
        for axis, expected in zip(saved["axes"], axes, strict=True):
            check_axis(axis, expected, reader)
    # All strings in these pinned identities are ASCII and sizes are integers.
    payload = json.dumps(pair, sort_keys=True, separators=(",", ":")).encode("ascii")
    digest = hashlib.sha256(b"purejsimage.registered.pair.v1\0"+payload).hexdigest()
    same(job["request"]["alignment"]["pairId"], digest, "pair ID")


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
        same([a["unit"] for a in case.image_axes], [spacing["unit"]]*2, "patch spacing units")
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
    # A partial last cell has no sample when its center falls outside the extent.
    # Edge padding repeats the nearest valid sample and retains a false validity bit.
    same(grid["padding"], {"mode": "edge"}, "reference padding mode")
    nx, ny = np.count_nonzero(valid.any(axis=0)), np.count_nonzero(valid.any(axis=1))
    if not nx or not ny:
        raise ValueError("No samples in patch extent")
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
        samples = np.s_[np.clip(j, 0, ny-1), np.clip(i, 0, nx-1)]
        inside = (i >= 0) & (i < nx) & (j >= 0) & (j < ny)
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

    def unique(items):
        obj = dict(items)
        same(len(obj), len(items), path.name+" duplicate key")
        return obj

    def reject(value):
        raise ValueError("Invalid JSON number "+value)

    return json.loads(path.read_text(encoding="utf8"), object_pairs_hook=unique, parse_constant=reject)


def inventory(folder, patches):
    expected = {"values.npy", "mask.npy", "samples.npy", "project.json", "summary.json", "preview.bmp"}
    if patches:
        expected.update(["stitch.npy", "patches.npy"])
    missing = expected | {"measurement.json", "complete.json"}
    if folder.is_symlink():
        raise ValueError("Expected a local directory")
    for path in folder.iterdir():
        if path.name not in missing or path.is_symlink() or not path.is_file():
            raise ValueError("Unexpected artifact "+path.name)
        missing.remove(path.name)
    if missing:
        raise ValueError("Missing artifacts "+", ".join(sorted(missing)))
    return expected


def verify(folder, case):
    if case.refusal:
        raise ValueError("A refused experiment must not produce a result")
    req = case.request
    expected_files = inventory(folder, "patches" in req)
    manifest = read_json(folder/"measurement.json")
    same(manifest["profile"], "purejsimage.measurement", "measurement profile")
    same(set(manifest["files"]), expected_files, "artifact inventory")
    complete = read_json(folder/"complete.json")
    job = manifest["job"]
    actual = job["request"]
    for obj in (complete, manifest, job, actual):
        if type(obj.get("schemaVersion")) is not int or obj["schemaVersion"] != 1:
            raise ValueError("Unsupported registered measurement version")
    same(job["operation"], req["operation"], "job operation")
    align = dict(actual["alignment"])
    align.pop("pairId")
    same(dict(actual, alignment=align), req, "experiment inputs")
    check_sources(job, case, req)
    matrix = coefficients(req["alignment"])
    check_fit(job["alignment"], req["alignment"], matrix)
    check_footprint(case, matrix, job["alignment"]["footprint"])
    region, ids, mask, samples = native_region(case, req["recipe"]["roi"], matrix)
    for field in ("bounds", "selected", "clipped", "outsideOverlap"):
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
    if not grid:
        same(job.get("patches"), None, "unexpected patch plan")
    patches = check_patches(folder, case, grid, job["patches"]) if grid else None
    summary = dict(schemaVersion=1, operation="registered-spectrum", unit="counts", channels=len(spectrum),
                   total=int(spectrum.sum()), included=len(ids), bounds=region["bounds"], windows=sums,
                   status="partial" if region["clipped"] else "complete", invalid=0, missingCoverage=0,
                   outsideRoi=region["outsideRoi"], physicalAlignment="unverified", subset=True, patches=patches)
    if region["outsideOverlap"]:
        summary["outsideOverlap"] = region["outsideOverlap"]
    same(read_json(folder/"summary.json"), summary, "result summary")

    def check_file(filename, record):
        file = folder / filename
        if file.stat().st_size > 16*1024**2:
            raise ValueError("Oversized artifact")
        same(record, dict(bytes=file.stat().st_size, sha256=hashlib.sha256(file.read_bytes()).hexdigest()),
             filename+" receipt")

    for filename in expected_files:
        check_file(filename, manifest["files"][filename])
    check_file("measurement.json", complete["manifest"])
    return {"input": case.name, "indices": ids.tolist(), "summary": summary}
