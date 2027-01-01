"""Find panels of a published figure in the original pictures of the authors.

Each panel is compared with every original. A search over position and scale runs for each pair, so a
wrong original shows how low the result of a wrong pair is. For the right one the script fits position
and scale, and then the curve that turns gray values of the original into gray values of the paper.

The result is the field `panels` in the record of the document in expectations/documents.

  .cache/oracles/bin/python -B oracles/panels.py            replay and compare with the record
  .cache/oracles/bin/python -B oracles/panels.py --write    measure again and store the panels

Needs oracles/environment.txt and Poppler 26.01.0. pdfimages takes the stored figure out of the PDF.
"""
import json
from pathlib import Path
import subprocess
import sys
import tempfile

import numpy as np
from PIL import Image
from scipy import ndimage, optimize, signal
import tifffile

ROOT = Path(__file__).resolve().parents[1]
DOCUMENT = "document/pdf/plos-0232992"
PAGE, OBJECT = 4, 42
# The letter, a point inside the panel, and the original that it shows.
PANELS = [("B", (1400, 400), "scientific/tiff/lavender-petal-13"), ("C", (1940, 400), "scientific/tiff/lavender-petal-3")]
# The instrument wrote a strip below this row. Its white bar for 10 um covers columns 850 to 956.
STRIP, BAR, BAR_MICROMETERS = 960, 107, 10
# Parts of a panel that the paper drew: the letter, and the scale bar at the lower right.
LETTER, DRAWN_BAR = np.s_[30:115, 30:110], np.s_[680:715, 390:518]
EDGE = 10


def load(case_id):
    """Open a case from the files in Git, with the name of its file."""
    case = json.loads((ROOT / "catalog" / "cases" / case_id.split("/")[0] / f"{case_id.replace('/', '-')}.json").read_text())
    asset = case["assets"][0]
    return asset["path"], ROOT / "assets" / "vendored" / "sha256" / asset["sha256"][:2] / asset["sha256"]


def figure(path):
    found = [row.split() for row in
             subprocess.run(["pdfimages", "-list", "-f", str(PAGE), "-l", str(PAGE), path], capture_output=True,
                            check=True, text=True).stdout.splitlines()[2:]]
    if len(found) != 1 or found[0][10] != str(OBJECT):
        raise ValueError("Expected one picture on the page")
    with tempfile.TemporaryDirectory() as folder:
        subprocess.run(["pdfimages", "-all", "-f", str(PAGE), "-l", str(PAGE), path, f"{folder}/figure"], check=True)
        with Image.open(Path(folder, "figure-000.jpg")) as picture:
            return np.asarray(picture).astype(float)


def panel_box(colors, x, y):
    """Go from a point to the colored frame. A panel is gray, so the distance between channels is small."""
    color = colors.max(2) - colors.min(2)

    def reach(line, start):
        framed = np.flatnonzero(line > 40)
        return int(framed[framed < start].max()) + 1, int(framed[framed > start].min())

    left, right = reach(np.median(color[y-60:y+60], axis=0), x)
    top, bottom = reach(np.median(color[:, x-60:x+60], axis=1), y)
    return left, top, right, bottom


def search(panel, source):
    """Best correlation over all positions and over scales from 0.5 to 1.2, with every fourth pixel."""
    small = ndimage.gaussian_filter(panel, 2)[120:670:4, 15:-15:4]
    small = small - small.mean()
    best = (-1.0, 0.0, 0.0, 0.0)
    for scale in np.arange(0.5, 1.205, 0.01):
        smooth = ndimage.gaussian_filter(source, 2 / scale)
        height, width = (int(n * scale / 4) for n in source.shape)
        if height < small.shape[0] or width < small.shape[1]:
            continue
        rows, columns = np.mgrid[:height, :width] * 4 / scale
        view = ndimage.map_coordinates(smooth, [rows, columns], order=1)
        ones = np.ones(small.shape)
        total, squares = (signal.fftconvolve(v, ones, "valid") for v in (view, view * view))
        spread = np.sqrt(np.maximum(squares - total**2 / small.size, 1e-9) * (small**2).sum())
        match = signal.fftconvolve(view, small[::-1, ::-1], "valid") / spread
        row, column = np.unravel_index(match.argmax(), match.shape)
        best = max(best, (float(match[row, column]), float(scale), (column * 4 - 15) / scale, (row * 4 - 120) / scale))
    return best


def draw(source, place, shape):
    """Draw the original at the size of the panel. `place` is the scale and the corner of the panel in the original."""
    across, down, left, top = place
    rows, columns = np.mgrid[:shape[0], :shape[1]] + 0.5
    return ndimage.map_coordinates(ndimage.gaussian_filter(source, 0.55), [rows / down + top - 0.5, columns / across + left - 0.5],
                                   order=3, mode="nearest")


def correlation(a, b):
    return float(np.corrcoef(a, b)[0, 1])


def curve(seen, panel):
    """The median gray value of the panel for each gray value of the original."""
    levels = np.clip(np.round(seen), 0, 255)
    near = [panel[abs(levels - gray) <= 2] for gray in range(256)]
    known = [gray for gray in range(256) if near[gray].size > 50]
    return np.interp(np.arange(256), known, [np.median(near[gray]) for gray in known])


def largest_shift(seen, panel, used):
    """Shift of each of nine parts that explains its remaining difference best, in pixels of the panel."""
    down, across = np.gradient(seen)
    shifts = []
    for rows in np.array_split(np.arange(panel.shape[0]), 3):
        for columns in np.array_split(np.arange(panel.shape[1]), 3):
            part = np.ix_(rows, columns)
            inside = used[part]
            slopes = np.stack([across[part][inside], down[part][inside]], axis=1)
            shifts.append(np.linalg.lstsq(slopes, (panel - seen)[part][inside], rcond=None)[0])
    return float(np.abs(shifts).max())


def bar_length(panel):
    """Distance between the two half-bright points at the ends of the bar that the paper drew."""
    rows, columns = DRAWN_BAR
    part = panel[rows, columns]
    bright = np.flatnonzero((part > 240).sum(axis=1) > 60)
    line = part[int(np.median(bright))]
    first, last = np.flatnonzero(line > 200)[[0, -1]]

    def half(outside, inside):
        level = (255 + np.median(line[outside])) / 2
        crossing = next(i for i in inside if (line[i] - level) * (line[i+1] - level) <= 0)
        return crossing + (level - line[crossing]) / (line[crossing+1] - line[crossing])

    return float(half(slice(last + 4, last + 12), range(last - 3, last + 4)) - half(slice(first - 12, first - 4), range(first - 4, first + 3)))


def measure(record):
    placed = next(p for p in record["pictures"] if p["object"] == OBJECT)
    left, top, right, bottom = placed["placements"][0]["box"]
    unit = [(right - left) / placed["width"], (bottom - top) / placed["height"]]
    colors = figure(load(DOCUMENT)[1])
    originals = {case_id: load(case_id) for _, _, case_id in PANELS}
    pictures = {case_id: tifffile.imread(path).astype(float)[:STRIP] for case_id, (_, path) in originals.items()}
    panels = []
    for letter, point, case_id in PANELS:
        box = panel_box(colors, *point)
        panel = colors[box[1]:box[3], box[0]:box[2]].mean(axis=2)
        height, width = panel.shape
        used = np.zeros(panel.shape, bool)
        used[EDGE:-EDGE, EDGE:-EDGE] = True
        used[LETTER] = used[DRAWN_BAR] = False
        found = {other: search(panel, picture) for other, picture in pictures.items()}
        _, scale, x, y = found[case_id]
        source = pictures[case_id]
        start = np.array([scale, scale, x, y])
        steps = np.diag([scale * 0.02, scale * 0.02, 4, 4])
        place = optimize.minimize(lambda p: -correlation(draw(source, p, panel.shape)[used], panel[used]), start, method="Nelder-Mead",
                                  options=dict(xatol=1e-4, fatol=1e-8, maxiter=800, initial_simplex=np.vstack([start, start + steps]))).x
        seen = draw(source, place, panel.shape)
        tones = curve(seen[used], panel[used])
        toned = np.interp(seen, np.arange(256), tones)
        across, down, x, y = map(float, place)
        panels.append(dict(
            letter=letter,
            page=PAGE,
            object=OBJECT,
            pixels=list(box),
            box=[round(n, 2) for n in (left + box[0] * unit[0], top + box[1] * unit[1], left + box[2] * unit[0], top + box[3] * unit[1])],
            source=dict(caseId=case_id, path=originals[case_id][0],
                        pixels=[round(n, 1) for n in (x, y, x + width / across, y + height / down)]),
            scale=[round(across, 4), round(down, 4)],
            match=dict(correlation=round(correlation(seen[used], panel[used]), 4),
                       withCurve=round(correlation(toned[used], panel[used]), 4),
                       difference=round(float(np.sqrt(np.mean((toned - panel)[used]**2))), 1),
                       largestShift=round(largest_shift(toned, panel, used), 2),
                       otherOriginal=round(max(value[0] for other, value in found.items() if other != case_id), 2)),
            grayCurve=[[gray, round(float(tones[gray]))] for gray in (64, 96, 128, 160, 192)],
            scaleBar=dict(micrometers=BAR_MICROMETERS, original=BAR, expected=round(BAR * across, 1), drawn=round(bar_length(panel), 1)),
        ))
    return panels


def main():
    version = subprocess.run(["pdfimages", "-v"], capture_output=True, text=True).stderr.split("\n")[0].split()[-1]
    if version != "26.01.0":
        sys.exit(f"Poppler 26.01.0 is needed, found {version}")
    target = ROOT / "expectations" / "documents" / f"{DOCUMENT.replace('/', '-')}.json"
    record = json.loads(target.read_text())
    panels = measure(record)
    for panel in panels:
        print(json.dumps(panel))
    if "--write" in sys.argv[1:]:
        target.write_text(json.dumps({**record, "panels": panels}, indent=2, ensure_ascii=False) + "\n")
    elif record.get("panels") != panels:
        sys.exit("The panels differ from the record")
    else:
        print(f"Verified {len(panels)} panels")


if __name__ == "__main__":
    main()
