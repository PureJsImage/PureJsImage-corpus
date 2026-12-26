"""Measure the Hubble M16 F657N mosaic with astropy, NumPy and SciPy.

regions.py runs reference() and compares the stored numbers. Run this file with a FITS path to
print the numbers, and add --write to store them.
"""
import hashlib
import itertools
import json
import math
import sys
from importlib.metadata import version
from pathlib import Path

import numpy as np

STORE = Path(__file__).resolve().parents[1] / "expectations" / "astronomy" / "hubble-m16-f657n.json"
SHAPE = (8400, 8000)
PERCENTILES = [0.1, 1, 5, 25, 50, 75, 95, 99, 99.9]
POINTS = [(0, 0), (5200, 3100), (3100, 5200), (4000, 4200), (7999, 8399)]
# The first window holds a part of the border and both extreme pixels.
WINDOWS = [(0, 1500, 2048), (3744, 3944, 512)]


def read(path):
    from astropy.io import fits
    with fits.open(path, memmap=False, do_not_scale_image_data=True) as hdus:
        primary, = hdus
        header = primary.header
        if (header["INSTRUME"].strip() != "WFC3" or header["FILTER"].strip() != "F657N"
                or primary.data.shape != SHAPE or primary.data.dtype != ">f4"
                or any(key in header for key in ("BSCALE", "BZERO", "BLANK"))):
            raise ValueError("Expected the unscaled F657N mosaic")
        start = primary.fileinfo()["datLoc"]
        image = primary.data
    # Read the samples a second time without astropy.
    plain = np.fromfile(path, dtype=">f4", count=image.size, offset=start).reshape(SHAPE)
    np.testing.assert_array_equal(plain, image)
    return image, start


def exact_sum(values):
    parts = np.array_split(values, 64)
    return math.fsum(itertools.chain.from_iterable(part.tolist() for part in parts))


def place(image, index):
    y, x = np.unravel_index(index, image.shape)
    return dict(x=int(x), y=int(y), value=float(image[y, x]))


def statistics(image, start):
    from scipy import ndimage
    empty = image == 0
    labels, _ = ndimage.label(empty)
    edge = np.unique(np.concatenate([labels[0], labels[-1], labels[:, 0], labels[:, -1]]))
    border = np.isin(labels, edge[edge > 0])
    rows, columns = np.flatnonzero((~border).any(1)), np.flatnonzero((~border).any(0))
    measured = image[~border]
    return dict(
        width=SHAPE[1], height=SHAPE[0], sampleType="float32", byteOrder="big", dataOffset=start,
        sha256=hashlib.sha256(image.tobytes()).hexdigest(),
        notFinite=int(np.count_nonzero(~np.isfinite(image))),
        border=dict(value=0, pixels=int(border.sum()), zerosInside=int((empty & ~border).sum()),
                    firstColumn=int(columns[0]), lastColumn=int(columns[-1]),
                    firstRow=int(rows[0]), lastRow=int(rows[-1])),
        measured=dict(pixels=int(measured.size), negative=int((measured < 0).sum()),
                      sum=exact_sum(measured), mean=exact_sum(measured) / measured.size,
                      percentiles=dict(zip(map(str, PERCENTILES),
                                           np.percentile(measured.astype("f8"), PERCENTILES).tolist()))),
        allPixels=dict(sum=exact_sum(image.ravel()),
                       percentiles=dict(zip(map(str, PERCENTILES),
                                            np.percentile(image.astype("f8"), PERCENTILES).tolist()))),
        lowest=place(image, image.argmin()), highest=place(image, image.argmax()),
        points=[dict(x=x, y=y, value=float(image[y, x])) for x, y in POINTS])


def record(path):
    image, start = read(path)
    return image, dict(
        schemaVersion=1, caseId="scientific/fits/hubble-m16-f657n",
        reader=dict(name="astropy", version=version("astropy"), numpy=version("numpy"), scipy=version("scipy")),
        rules=["Rows are in stored order. The first stored row is y = 0.",
               "Border means zeros that touch the image edge through left, right, up or down neighbors.",
               "Measured means every pixel outside the border.",
               "Percentiles use linear interpolation between sorted values. Sums are exact and rounded once.",
               "The SHA-256 covers all samples in stored order as big-endian float32."],
        statistics=statistics(image, start))


def close(a, b):
    if isinstance(a, dict):
        return isinstance(b, dict) and a.keys() == b.keys() and all(close(a[k], b[k]) for k in a)
    if isinstance(a, list):
        return isinstance(b, list) and len(a) == len(b) and all(map(close, a, b))
    if isinstance(a, float) or isinstance(b, float):
        return math.isclose(a, b, rel_tol=1e-12)
    return a == b


def reference(path, family, domain):
    from microanalysis import region
    from real_demos import digest_region, xy_selection
    if (family, domain) != ("fits", "scientific"):
        raise ValueError("Expected the FITS mosaic")
    image, measured = record(path)
    if not close(measured["statistics"], json.loads(STORE.read_text())["statistics"]):
        raise ValueError("The stored statistics differ")
    axes = [dict(id=k, length=n, coordinateType="index") for k, n in zip("xy", SHAPE[::-1])]
    regions = [region("hdu-0", axes, ["x", "y"], x, y, image[y:y+1, x:x+1]) for x, y in POINTS]
    for x, y, n in WINDOWS:
        regions.append(digest_region("hdu-0", axes, xy_selection(x, y, n, n), image[y:y+n, x:x+n]))
    evidence = [dict(implementation="astropy", version=version("astropy"), operation="hubble_m16.py",
                     result="success", canonicalOutputSha256=r["sha256"]) for r in regions if "sha256" in r]
    return dict(regions=regions, evidence=evidence[0], checks=evidence)


if __name__ == "__main__":
    text = json.dumps(record(Path(sys.argv[1]))[1], indent=2) + "\n"
    if "--write" in sys.argv:
        STORE.parent.mkdir(exist_ok=True)
        STORE.write_text(text)
    print(text)
