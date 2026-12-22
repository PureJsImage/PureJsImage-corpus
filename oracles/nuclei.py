"""Label images for the nucleus sets, and the F1 score of a prediction against them.

  python -B oracles/nuclei.py generate --set bbbc039 --output DIR
  python -B oracles/nuclei.py check                      replay every set from the blob cache
  python -B oracles/nuclei.py score --set bbbc039 --split held-out --predicted DIR
  python -B oracles/nuclei.py baseline --set bbbc039 --split tuning

A label image is a 16-bit gray PNG: 0 is background and 1..n are the nuclei. A prediction
folder holds PNG or TIFF files with the same names, in the same form. Two nuclei match when
their intersection is more than the threshold times their union.
"""
import argparse
import hashlib
import io
import json
import sys
import zipfile
from pathlib import Path

import imagecodecs
import numpy as np
import tifffile
from scipy import ndimage
from skimage import filters, measure, segmentation

ROOT = Path(__file__).resolve().parents[1]
STORE = ROOT / "expectations" / "nuclei"
THRESHOLDS = [round(0.5 + 0.05 * step, 2) for step in range(10)]
EIGHT = np.ones((3, 3), int)


def split_components(values):
    """Label each connected region of one color, as the BBBC039 authors do with scikit-image."""
    labels = measure.label(values, background=0, connectivity=2)
    # SciPy works on one color at a time and must find the same regions.
    again, count = np.zeros(values.shape, np.int64), 0
    for color in np.unique(values[values > 0]):
        part, found = ndimage.label(values == color, EIGHT)
        again[part > 0] = part[part > 0] + count
        count += found
    pairs = np.unique(np.stack([labels.ravel(), again.ravel()], 1), axis=0)
    if count != labels.max() or len(pairs) != len(np.unique(labels)):
        raise ValueError("scikit-image and SciPy found different regions")
    return labels


def bbbc039(archives, name):
    mask = imagecodecs.png_decode(archives["masks"].read(f"masks/{name}.png"))
    image = tifffile.imread(io.BytesIO(archives["images"].read(f"images/{name}.tif")))
    return image, split_components(mask[..., 0])


def bbbc038(archives, name):
    archive = archives["train"]
    image = imagecodecs.png_decode(archive.read(f"{name}/images/{name}.png"))
    members = sorted(m for m in archive.namelist() if m.startswith(f"{name}/masks/") and m.endswith(".png"))
    labels = np.zeros(image.shape[:2], np.int64)
    for number, member in enumerate(members, 1):
        mask = imagecodecs.png_decode(archive.read(member))
        mask = (mask if mask.ndim == 2 else mask[..., 0]) > 0
        if not mask.any() or (labels[mask] > 0).any():
            raise ValueError(f"{member} is empty or overlaps another nucleus")
        labels[mask] = number
    return image, labels


SETS = {"bbbc039": bbbc039, "bbbc038": bbbc038}


def encode(labels):
    if labels.max() > 65535:
        raise ValueError("too many nuclei for a 16-bit label image")
    return imagecodecs.png_encode(labels.astype(np.uint16), level=9)


def describe(image, labels):
    areas = np.bincount(labels.ravel())[1:]
    height, width = labels.shape
    return dict(
        width=width, height=height, nuclei=int(labels.max()), nucleusPixels=int(areas.sum()),
        smallestNucleus=int(areas.min()), largestNucleus=int(areas.max()),
        labelsSha256=hashlib.sha256(labels.astype("<u2").tobytes()).hexdigest(),
        imageSha256=hashlib.sha256(image.astype(image.dtype.newbyteorder("<")).tobytes()).hexdigest(),
        imageMinimum=int(image[..., :3].min() if image.ndim == 3 else image.min()),
        imageMaximum=int(image[..., :3].max() if image.ndim == 3 else image.max()))


def overlaps(truth, predicted):
    """Intersection over union for every pair of nuclei that touch."""
    truth, predicted = (np.unique(a, return_inverse=True)[1].reshape(a.shape) if a.max() >= 1 << 20 else a
                        for a in (truth.astype(np.int64), predicted.astype(np.int64)))
    n, m = int(truth.max()) + 1, int(predicted.max()) + 1
    both = np.bincount((truth * m + predicted).ravel(), minlength=n * m).reshape(n, m)
    rows, columns = both.sum(1), both.sum(0)
    union = rows[:, None] + columns[None] - both
    ratio = both / np.maximum(union, 1)
    return ratio[1:, 1:][rows[1:] > 0][:, columns[1:] > 0]


def score(truth, predicted):
    if truth.shape != predicted.shape:
        raise ValueError(f"prediction is {predicted.shape}, field is {truth.shape}")
    ratio = overlaps(truth, predicted)
    scores = []
    for threshold in THRESHOLDS:
        # Above one half a nucleus can match only one other, so counting pairs is enough.
        hits = int((ratio > threshold).sum())
        total = ratio.shape[0] + ratio.shape[1]
        scores.append(2 * hits / total if total else 1.0)
    return scores


def threshold_and_split(image):
    """A plain scikit-image baseline: Otsu, then split touching nuclei by distance."""
    gray = image[..., :3].mean(2) if image.ndim == 3 else image.astype(float)
    smooth = filters.gaussian(gray, 1, preserve_range=True)
    level = filters.threshold_otsu(smooth)
    inside = smooth > level
    if inside.mean() > 0.5:
        inside = ~inside
    inside = ndimage.binary_fill_holes(inside)
    distance = filters.gaussian(ndimage.distance_transform_edt(inside), 1.5)
    peaks = measure.label(distance == ndimage.maximum_filter(distance, 11)) * inside
    labels = segmentation.watershed(-distance, peaks, mask=inside)
    areas = np.bincount(labels.ravel())
    labels[areas[labels] < 25] = 0
    return measure.label(labels, connectivity=2)


def load_catalog(name):
    """Archives and label images of one set, from the catalog records and the blob cache."""
    cases = {}
    archives = {}
    for path in sorted((ROOT / "catalog" / "cases" / "scientific").glob(f"scientific-{name}-*.json")):
        case = json.loads(path.read_text())
        cases[case["id"].rsplit("/", 1)[1]] = case
    record = json.loads((STORE / f"{name}.json").read_text())
    for key, entry in record["archives"].items():
        blob = blob_path(entry["sha256"])
        if hashlib.sha256(blob.read_bytes()).hexdigest() != entry["sha256"]:
            raise ValueError(f"{blob} is damaged")
        archives[key] = zipfile.ZipFile(blob)
    return record, archives, cases


def blob_path(digest):
    for base in (ROOT / "assets/vendored", ROOT / ".cache" / "blobs"):
        path = base / "sha256" / digest[:2] / digest
        if path.exists():
            return path
    raise FileNotFoundError(f"blob {digest} is not in the repository or the cache; run a corpus sync")


def generate(options):
    record = json.loads((STORE / f"{options.set}.json").read_text())
    archives = {key: zipfile.ZipFile(blob_path(entry["sha256"])) for key, entry in record["archives"].items()}
    options.output.mkdir(parents=True, exist_ok=True)
    for split, fields in record["splits"].items():
        for field in fields:
            image, labels = SETS[options.set](archives, field["name"])
            data = encode(labels)
            (options.output / f"{field['name']}.png").write_bytes(data)
            field.update(describe(image, labels), labelFileSha256=hashlib.sha256(data).hexdigest(), labelFileBytes=len(data))
        print(split, len(fields), "fields", sum(f["nuclei"] for f in fields), "nuclei")
    (STORE / f"{options.set}.json").write_text(json.dumps(record, ensure_ascii=False) + "\n")


def check(_options):
    failed = 0
    for name, decode in SETS.items():
        record, archives, cases = load_catalog(name)
        seen = {}
        for split, fields in record["splits"].items():
            assets = {asset["path"]: asset for asset in cases[split]["assets"]}
            for field in fields:
                if field["name"] in seen or field["imageSha256"] in seen.values():
                    raise ValueError(f"{field['name']} is in two sets")
                seen[field["name"]] = field["imageSha256"]
                image, labels = decode(archives, field["name"])
                stored = blob_path(assets[f"labels/{field['name']}.png"]["sha256"]).read_bytes()
                wanted = {key: field[key] for key in describe(image, labels)}
                good = wanted == describe(image, labels) and np.array_equal(imagecodecs.png_decode(stored), labels)
                if not good or stored != encode(labels):
                    print(f"{name} {split} {field['name']}: does not match", file=sys.stderr)
                    failed += 1
            print(name, split, len(fields), "fields", sum(f["nuclei"] for f in fields), "nuclei")
    return failed


def read_labels(folder, name):
    for suffix in (".png", ".tif", ".tiff"):
        path = folder / f"{name}{suffix}"
        if path.exists():
            data = imagecodecs.png_decode(path.read_bytes()) if suffix == ".png" else tifffile.imread(path)
            if data.ndim != 2 or data.dtype.kind not in "ui":
                raise ValueError(f"{path} is not a gray label image")
            return data
    raise FileNotFoundError(f"no prediction for {name} in {folder}")


def report(options, predict):
    record, archives, _ = load_catalog(options.set)
    rows = []
    for field in record["splits"][options.split]:
        image, labels = SETS[options.set](archives, field["name"])
        predicted = predict(field["name"], image)
        rows.append(dict(name=field["name"], nuclei=field["nuclei"], predicted=len(np.unique(predicted[predicted > 0])),
                         f1=[round(value, 4) for value in score(labels, predicted)]))
    mean = np.mean([row["f1"] for row in rows], 0)
    print(json.dumps(dict(set=options.set, split=options.split, fields=rows, thresholds=THRESHOLDS,
                          meanF1=[round(float(v), 4) for v in mean], overall=round(float(mean.mean()), 4)), indent=1))
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["generate", "check", "score", "baseline"])
    parser.add_argument("--set", choices=sorted(SETS))
    parser.add_argument("--split", choices=["tuning", "held-out"], default="tuning")
    parser.add_argument("--predicted", type=Path)
    parser.add_argument("--output", type=Path)
    options = parser.parse_args()
    if options.command == "check":
        return 1 if check(options) else 0
    if not options.set:
        parser.error("--set is required")
    if options.command == "generate":
        return generate(options) or 0
    if options.command == "score":
        return report(options, lambda name, _image: read_labels(options.predicted, name))
    return report(options, lambda _name, image: threshold_and_split(image))


if __name__ == "__main__":
    sys.exit(main())
