"""Opt-in black-box comparison of the installed inspection CLI. No downloads."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile

import numpy as np
from PIL import Image, ImageOps


ROOT = Path(__file__).resolve().parents[1]
SOURCES = {
    "cube": "scientific/envi/bsq-int16",
    "surface": "scientific/gsf/float32-3x2",
    "stars": "scientific/fits/int16-3x2",
    "ordinary": "ordinary/tiff/gray-2x2",
    "tagged": "geo/geotiff/wgs84-2x2",
    "stack": "scientific/ome-tiff/uint8-2x2",
    "world": "geo/world-file/png-affine",
    "cells.zarr": "scientific/ome-zarr/int16-2x3",
    "grid.zarr": "geo/geozarr/int16-2x3",
    "damaged": "negative/tiff/bad-ifd-offset",
    "wrong-size": "negative/srtm-hgt/wrong-size",
    "bad-png": "negative/png/bad-checksum"
}


def same(actual, expected, label):
    if actual != expected:
        raise ValueError(f"{label}: {actual!r} != {expected!r}")


def run(cli, *args, status=0):
    p = subprocess.run(["node", cli, *args], capture_output=True, timeout=120)
    if p.returncode != status or p.stderr:
        raise ValueError(f"{args[0]} returned {p.returncode}: {p.stderr[:240]!r} {p.stdout[:240]!r}")
    result = json.loads(p.stdout)
    same(result["schemaVersion"], 1, "protocol")
    return result


def materialized(case):
    root = ROOT/".cache/materialized"/case["id"]
    for a in case["assets"]:
        path = root/a["path"]
        same(path.stat().st_size, a["bytes"], "size")
        with path.open("rb") as stream:
            same(hashlib.file_digest(stream, "sha256").hexdigest(), a["sha256"], "input")
    return root


def arrange(cases, folder):
    """Only the temporary directory has renamed files and incomplete pairs."""
    originals = {}
    for name, key in SOURCES.items():
        case = cases[key]
        root = materialized(case)
        for a in case["assets"]:
            path = a["path"]
            dst = folder/name/{"surface": "probe.jpg", "stars": "record.raw",
                               "stack": "capture.tiff", "ordinary": "frame"}.get(name, path)
            originals[dst] = (root/path, a["sha256"])
    for name in ["missing", "wrong", "ambiguous"]:
        originals[folder/name/"tiny-bsq.hdr"] = originals[folder/"cube/tiny-bsq.hdr"]
    originals[folder/"wrong/tiny-bsq.bin"] = originals[folder/"surface/probe.jpg"]
    for alias in ["tiny-bsq.bin", "tiny-bsq"]:
        originals[folder/"ambiguous"/alias] = originals[folder/"cube/tiny-bsq.bin"]
    originals[folder/"unpaired/map.png"] = originals[folder/"world/map.png"]
    for dst, (source, _) in originals.items():
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, dst)
    return {path.relative_to(folder).as_posix(): sha for path, (_, sha) in originals.items()}


def groups(cli, cases, work):
    folder = work/"mix"
    hashes = arrange(cases, folder)
    expected = json.loads((ROOT/"expectations/purejsimage/inspection.json").read_text())
    report = work/"inventory.json"
    sheet = work/"sheet.png"
    args = ["scan", folder, "--output", report, "--thumbnails", "--contact-sheet", sheet]
    result = run(cli, *args)
    original = report.read_bytes()
    inv = json.loads(original)
    same(inv["kind"], "purejsimage-inventory", "kind")
    same(inv["schemaVersion"], expected["schemaVersion"], "inventory schema")
    entries = {e["primary"]: e for e in inv["entries"]}
    same(sorted(entries), sorted(expected["entries"]), "grouping")
    same(len(inv["entries"]), len(entries), "unique groups")
    same(result["summary"], inv["summary"], "CLI counts")
    same(inv["skipped"], [], "skipped inputs")
    same(inv["summary"]["verifiedFiles"], len(hashes), "hashed members")
    members = [m for e in inv["entries"] for m in e["members"]]
    same(sorted(m["path"] for m in members), sorted(hashes), "file ownership")
    same({m["path"]: m["sha256"] for m in members}, hashes, "content hashes")
    same(inv["overview"]["omitted"], 0, "sheet completeness")
    same(hashlib.sha256(sheet.read_bytes()).hexdigest(), inv["overview"]["sha256"], "sheet")
    photo = np.asarray(Image.open(folder/"world/map.png").convert("RGBA"))
    with Image.open(sheet) as image:
        montage = image.convert("RGB")
        for i, p in enumerate(inv["products"]):
            key = p["primary"]
            e, want = entries[key], expected["entries"][key]
            for attr in ["code", "status", "verified"]:
                same(e[attr], want[attr], key)
            same(e.get("reader", {}).get("id"), want["reader"], key)
            same([m["role"] for m in e["members"]], want["roles"], key)
            d = e["datasets"][0] if e["datasets"] else {}
            same([d.get(k) for k in ["width", "height", "sampleType"]],
                 want.get("shape", [None]*3), key)
            same(d.get("operations", []), want.get("operations", []), key)
            same(p["cell"]["cell"], i, "sheet order")
            if "preview" not in want.get("operations", []):
                if not p.get("previewIssue") or "thumbnail" in p:
                    raise ValueError("Missing preview refusal for "+key)
                continue
            item = p["thumbnail"]
            path = (work/item["path"]).resolve()
            if not path.is_relative_to(work.resolve()):
                raise ValueError("Unexpected thumbnail path")
            same(hashlib.sha256(path.read_bytes()).hexdigest(), item["sha256"], key)
            with Image.open(path) as thumb:
                same(thumb.size, (d["width"], d["height"]), key)
                box = p["cell"]["area"]
                x, y = box["x"], box["y"]
                same(montage.getpixel((x, y)), thumb.convert("RGB").getpixel((0, 0)), key)
                if key.endswith("map.png"):
                    np.testing.assert_array_equal(np.asarray(thumb.convert("RGBA")), photo)
            if key == "cube/tiny-bsq.hdr":
                same(p["at"], dict(channel=0), "two-channel thumbnail")
    same(sorted(p["primary"] for p in inv["products"]), sorted(entries), "sheet entries")
    again = run(cli, *args, "--resume")
    same(again["reused"], dict(inspections=10, thumbnails=9), "resume")
    same(report.read_bytes(), original, "resumed inventory")
    same(hashlib.sha256(sheet.read_bytes()).hexdigest(), inv["overview"]["sha256"], "resumed sheet")
    for product in inv["products"]:
        if "thumbnail" in product:
            item = product["thumbnail"]
            same(hashlib.sha256((work/item["path"]).read_bytes()).hexdigest(),
                 item["sha256"], "resumed thumbnail")

    def grid(primary):
        return entries[primary]["datasets"][0]["spatialReference"]

    a, d, b, e, c, f = map(float, (folder/"world/map.pgw").read_text().split())
    affine = [a, b, c-(a+b)/2, d, e, f-(d+e)/2]
    same(grid("world/map.png")["pixelToWorld"], affine, "world-file pixel center")
    same(grid("world/map.png")["kind"], "unknown", "world file has no CRS")
    same(grid("tagged/wgs84-2x2.tiff")["code"], 4326, "TIFF CRS")
    same(grid("cube/tiny-bsq.hdr")["pixelToWorld"], [.01, 0, -120, 0, -.01, 45], "ENVI map")
    for key in ["ambiguous/tiny-bsq.hdr", "missing/tiny-bsq.hdr", "wrong/tiny-bsq.hdr"]:
        outcome = run(cli, "preview", folder/key, "--output", work/"refused.png", status=2)
        same(outcome["code"], entries[key]["code"], "refusal")
        same((work/"refused.png").exists(), False, "refusal output")
    short = run(cli, "inspect", folder/"wrong-size/N00E000.hgt", status=2)
    if "purejsimage/geo/srtm-hgt" not in short["candidates"] or "reader" in short:
        raise ValueError("A filename is only a candidate for the truncated tile")
    return folder


def samples(cli, cases, work, folder):
    # The expected arrays come from the corpus, never from CLI output.
    for name, source in [("surface", "surface/probe.jpg"), ("stars", "stars/record.raw"),
                         ("cube", "cube/tiny-bsq.hdr"), ("stack", "stack/capture.tiff"),
                         ("tagged", "tagged/wgs84-2x2.tiff"), ("cells.zarr", "cells.zarr"),
                         ("grid.zarr", "grid.zarr")]:
        region = cases[SOURCES[name]]["expected"]["comparison"]["regions"][0]
        s = region["selection"]
        target = work/(name+".npy")
        options = []
        for item in s["fixedIndices"]:
            options.extend(["--at", f"{item['axisId']}={item['index']}"])
        axes = ["x", "y"]
        if name == "grid.zarr":
            axes = ["dim1", "dim0"]
            options.extend(["--axes", ",".join(axes)])
        crop = ",".join(str(s[k]) for k in ["x", "y", "width", "height"])
        reply = run(cli, "extract", folder/source, *options, "--region", crop, "--output", target)
        same(reply["selection"]["axes"], axes, name)
        same(reply["sampleType"], region["sampleType"], name)
        plane = np.load(target, allow_pickle=False)
        same(plane.dtype.name, region["sampleType"], name)
        same(plane.shape, (s["height"], s["width"]), name)
        np.testing.assert_array_equal(plane.ravel(), region["values"])
        meta = json.loads(target.with_suffix(".npy.json").read_text())
        same([a["id"] for a in meta["axes"]], axes[::-1], "NumPy order")
        if name == "surface":
            # Signed and fractional heights with a specified linear grayscale range.
            output = work/"heights.png"
            run(cli, "preview", folder/source, "--range=-3,42", "--palette", "grayscale",
                "--output", output)
            expected = np.floor((plane.astype(float)+3)*255/45+.5).astype("u1")
            with Image.open(output) as png:
                np.testing.assert_array_equal(np.asarray(png.convert("RGB")),
                                              np.repeat(expected[:, :, None], 3, axis=2))
            point = run(cli, "extract", folder/source, "--point", "1,1")
            same([point["value"], point["unit"]], [-2.25, "m"], "unchanged height")


def orientation(cli, cases, work):
    case = cases["ordinary/migrated/exif-orientation-6"]
    src = materialized(case)/case["layout"]["entrypoint"]
    path = work/"landscape.tif"
    shutil.copyfile(src, path)
    report = run(cli, "inspect", path)
    same(report["reader"]["id"], "purejsimage/jpeg", "JPEG data under TIFF suffix")
    same([report["image"][k] for k in ["width", "height", "orientation", "displayWidth", "displayHeight"]],
         [1200, 1800, 6, 1800, 1200], "orientation")
    dst = work/"oriented.png"
    run(cli, "preview", path, "--width", "300", "--height", "300", "--output", dst)
    with Image.open(src) as image, Image.open(dst) as png:
        same(image.getexif()[274], 6, "source EXIF")
        same(png.size, (300, 200), "oriented preview dimensions")
        ref = ImageOps.exif_transpose(image).convert("RGB").resize(png.size, Image.Resampling.LANCZOS)
        error = np.abs(np.asarray(ref, dtype=int)-np.asarray(png.convert("RGB"), dtype=int))
        if error.mean() > 2 or np.percentile(error, 99) > 12:
            raise ValueError("JPEG preview differs from the oriented Pillow reference")
        print(f"JPEG RGB error, mean {error.mean():.3f}, p99 {np.percentile(error, 99):.1f}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cli", required=True, type=Path)
    parser.add_argument("--photo", action="store_true", help="Also use the external orientation case")
    args = parser.parse_args()
    catalog = json.loads((ROOT/"generated/catalog.json").read_text())
    cases = {c["id"]: c for c in catalog["cases"]}
    smoke = next(c for c in catalog["collections"] if c["id"] == "inspection-smoke")
    same(sorted(SOURCES.values()), smoke["caseIds"], "offline collection")
    with tempfile.TemporaryDirectory() as temporary:
        work = Path(temporary)
        folder = groups(args.cli, cases, work)
        samples(args.cli, cases, work, folder)
        print("Verified 16 groups, 9 thumbnails, 7 numeric exports and a resumed contact sheet")
        if args.photo:
            orientation(args.cli, cases, work)


if __name__ == "__main__":
    main()
