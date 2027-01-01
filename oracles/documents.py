"""Reference values for PDF documents, read by software that is not PureJsImage.

Each record in expectations/documents holds the boxes, rotation and displayed size of every page,
every picture object with each place where it is drawn, and a few short lines of text with their
boxes. MuPDF gives the values. Poppler reads the same file, and the record keeps the differences.

Every box is [left, top, right, bottom] in points on the displayed page: after the crop and the
page rotation, with the origin at the top left and y down. Only `stored` keeps the numbers of the
file in its own coordinates. `visible` is the part of a picture that is left after clipping, from
MuPDF alone. When nothing is left, the SVG that Poppler writes has to agree.

  python -B oracles/documents.py                replay and compare with the stored records
  python -B oracles/documents.py --write        measure again and store the records
  python -B oracles/documents.py --sheets DIR   draw every box on a picture of its page

The field `panels` comes from panels.py and stays as it is.

Install the package in documents-environment.txt and Poppler 26.01.0.
"""
import argparse
import hashlib
import json
import re
import subprocess
import sys
import tempfile
import unicodedata
import xml.etree.ElementTree as ElementTree
from pathlib import Path

import pymupdf

ROOT = Path(__file__).resolve().parents[1]
STORE = ROOT / "expectations" / "documents"
mupdf = pymupdf.mupdf
POPPLER = "26.01.0"
# Largest accepted difference in points. Poppler prints page boxes with two decimals.
# Readers take the height of a line from different font values, so its top and bottom differ more.
TOLERANCE = dict(page=0.01, picture=0.05, lineSide=1, lineEdge=4)
FILTERS = {"FlateDecode": "flate", "DCTDecode": "jpeg", "CCITTFaxDecode": "ccitt", "JBIG2Decode": "jbig2",
           "JPXDecode": "jpx"}


def poppler(*command):
    return subprocess.run(command, capture_output=True, check=True).stdout.decode()


def poppler_version():
    text = subprocess.run(["pdfinfo", "-v"], capture_output=True, check=True).stderr.decode()
    return text.split("\n")[0].split()[-1]


def rounded(values, digits=2):
    return [round(float(value), digits) + 0.0 for value in values]


class Pictures(mupdf.FzDevice2):
    """Collect each drawn picture with its matrix and the clip box that applies to it."""

    def __init__(self, page):
        super().__init__()
        for name in ("fill_image", "fill_image_mask", "clip_path", "clip_stroke_path", "clip_text", "clip_stroke_text",
                     "clip_image_mask", "begin_mask", "pop_clip"):
            getattr(self, f"use_virtual_{name}")()
        self.page = tuple(page)
        self.clips = [self.page]
        self.drawn = []

    def push(self, bound):
        last = self.clips[-1]
        self.clips.append((max(last[0], bound.x0), max(last[1], bound.y0), min(last[2], bound.x1), min(last[3], bound.y1)))

    def clip_path(self, _context, path, _even_odd, matrix, _scissor):
        self.push(mupdf.ll_fz_bound_path(path, None, matrix))

    def clip_stroke_path(self, _context, path, stroke, matrix, _scissor):
        self.push(mupdf.ll_fz_bound_path(path, stroke, matrix))

    def clip_text(self, _context, text, matrix, _scissor):
        self.push(mupdf.ll_fz_bound_text(text, None, matrix))

    def clip_stroke_text(self, _context, text, stroke, matrix, _scissor):
        self.push(mupdf.ll_fz_bound_text(text, stroke, matrix))

    def clip_image_mask(self, _context, _image, matrix, _scissor):
        self.push(pymupdf.Rect(0, 0, 1, 1) * pymupdf.Matrix(matrix.a, matrix.b, matrix.c, matrix.d, matrix.e, matrix.f))

    def begin_mask(self, _context, area, *_rest):
        self.push(area)

    def pop_clip(self, _context):
        self.clips.pop()

    def fill_image(self, _context, image, matrix, *_rest):
        self.add(image, matrix)

    def fill_image_mask(self, _context, image, matrix, *_rest):
        self.add(image, matrix)

    def add(self, image, m):
        box = tuple(pymupdf.Rect(0, 0, 1, 1) * pymupdf.Matrix(m.a, m.b, m.c, m.d, m.e, m.f))
        clip = self.clips[-1]
        seen = (max(box[0], clip[0]), max(box[1], clip[1]), min(box[2], clip[2]), min(box[3], clip[3]))
        shown = seen[2] > seen[0] and seen[3] > seen[1]
        self.drawn.append(dict(size=(image.w, image.h), box=box, visible=seen if shown else None))


def number_list(document, xref, key):
    kind, value = document.xref_get_key(xref, key)
    return rounded(re.findall(r"-?\d*\.?\d+", value)) if kind == "array" else None


def inherited(document, page, key):
    """Page boxes can come from a parent node."""
    xref = page.xref
    while xref:
        found = number_list(document, xref, key)
        if found:
            return found
        kind, value = document.xref_get_key(xref, "Parent")
        xref = int(value.split()[0]) if kind == "xref" else 0
    return None


def picture_object(document, entry):
    xref, mask, width, height, bits, color, _alternate, _name, filters, _referrer = entry
    names = filters.split()
    record = dict(object=xref, width=width, height=height, bits=bits, colorSpace=color or "ImageMask",
                  encoding=FILTERS[names[-1]])
    if color == "Indexed":
        record["paletteColors"] = palette_colors(document, xref)
    if mask:
        size = [int(document.xref_get_key(mask, key)[1]) for key in ("Width", "Height", "BitsPerComponent")]
        record["softMask"] = dict(object=mask, width=size[0], height=size[1], bits=size[2])
    return record


def palette_colors(document, xref):
    kind, value = document.xref_get_key(xref, "ColorSpace")
    if kind == "xref":
        value = document.xref_object(int(value.split()[0]), compressed=True)
    # [/Indexed base highest-index table]
    found = re.match(r"\[\s*/Indexed\s*(?:/\w+|\d+ 0 R|\[.*?\])\s*(\d+)[\s(<]", value)
    return int(found.group(1)) + 1


def squeeze(text):
    """One spelling for ligatures, spaces and mathematical letters."""
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", text))


def find_line(words, text):
    """Box of the only run of words that spells this text."""
    wanted = squeeze(text)
    found = []
    for start in range(len(words)):
        spelled, end = "", start
        while end < len(words) and len(spelled) < len(wanted) and wanted.startswith(spelled):
            spelled += squeeze(words[end][1])
            end += 1
        if spelled == wanted:
            boxes = [box for box, _ in words[start:end]]
            found.append([min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes)])
    if len(found) != 1:
        raise ValueError(f"{text!r} was found {len(found)} times")
    return found[0]


def read_mupdf(path, lines):
    document = pymupdf.open(path)
    pages, pictures, text = [], {}, []
    for index, page in enumerate(document, 1):
        width, height = page.rect.width, page.rect.height
        crop, media = page.cropbox, page.mediabox
        # MuPDF gives both boxes with y down, measured from the top of the media box.
        shown = pymupdf.Rect(media.x0 - crop.x0, -crop.y0, media.x1 - crop.x0, media.height - crop.y0) * page.rotation_matrix
        device = Pictures(page.rect)
        mupdf.fz_run_page(page.this, device, mupdf.FzMatrix(), mupdf.FzCookie())
        mupdf.fz_close_device(device)
        placed = page.get_image_info(xrefs=True)
        if [item["size"] for item in device.drawn] != [(item["width"], item["height"]) for item in placed]:
            raise ValueError(f"page {index}: two lists of drawn pictures differ")
        listed = {entry[0]: entry for entry in page.get_images(full=True)}
        for drawn, info in zip(device.drawn, placed):
            xref = info["xref"]
            record = pictures.setdefault(xref, dict(**picture_object(document, listed[xref]), placements=[]))
            visible = drawn["visible"] and rounded(drawn["visible"])
            box = rounded(drawn["box"])
            record["placements"].append(dict(page=index, box=box, **({} if visible == box else dict(visible=visible))))
        words = [(tuple(pymupdf.Rect(word[:4]) * page.rotation_matrix), word[4]) for word in page.get_text("words", sort=False)]
        text += [dict(page=index, text=line, box=rounded(find_line(words, line))) for number, line in lines if number == index]
        stored = dict(mediaBox=inherited(document, page, "MediaBox"))
        stored["cropBox"] = inherited(document, page, "CropBox") or stored["mediaBox"]
        pages.append(dict(page=index, width=round(width, 2), height=round(height, 2), rotation=page.rotation,
                          mediaBox=rounded(shown), stored=stored, storedText=bool(words)))
    return pages, [pictures[xref] for xref in sorted(pictures)], text


def read_poppler(path, count, folder):
    boxes = {}
    for line in poppler("pdfinfo", "-box", "-f", "1", "-l", str(count), str(path)).split("\n"):
        found = re.match(r"Page\s+(\d+) (size|rot|MediaBox|CropBox):\s+(.*)", line)
        if found:
            boxes.setdefault(int(found.group(1)), {})[found.group(2)] = [float(v) for v in re.findall(r"-?\d+\.?\d*", found.group(3))]
    rows = []
    for line in poppler("pdfimages", "-list", str(path)).split("\n")[2:]:
        if line.strip():
            page, _number, kind, width, height, color, _components, bits, encoding, _interpolate, xref, _generation = line.split()[:12]
            rows.append(dict(page=int(page), kind=kind, width=int(width), height=int(height), color=color, bits=int(bits),
                             encoding=encoding, object=int(xref)))
    layout = Path(folder) / "layout.html"
    poppler("pdftotext", "-cropbox", "-bbox-layout", str(path), str(layout))
    words = []
    for page in ElementTree.parse(layout).iter("{http://www.w3.org/1999/xhtml}page"):
        words.append([(tuple(float(word.get(key)) for key in ("xMin", "yMin", "xMax", "yMax")), word.text or "")
                      for word in page.iter("{http://www.w3.org/1999/xhtml}word")])
    poppler("pdftohtml", "-q", "-xml", "-nodrm", "-noroundcoord", "-zoom", "1", str(path), str(Path(folder) / "page"))
    source = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", (Path(folder) / "page.xml").read_text())
    drawn = []
    for page in re.findall(r"<page [^>]*>.*?</page>", source, re.S):
        found = re.findall(r'<image top="([^"]+)" left="([^"]+)" width="([^"]+)" height="([^"]+)"', page)
        corners = [[float(value) for value in item] for item in found]
        drawn.append([(min(x, x + w), min(y, y + h), max(x, x + w), max(y, y + h)) for y, x, w, h in corners])
    return boxes, rows, words, drawn


def uses_in_svg(path, page, width, height):
    """How often Poppler really draws the pictures of this size on a page, after clipping."""
    svg = poppler("pdftocairo", "-svg", "-f", str(page), "-l", str(page), str(path), "-")
    names = re.findall(rf'<image id="([^"]+)" x="0" y="0" width="{width}" height="{height}"', svg)
    return sum(svg.count(f'href="#{name}"') for name in names)


def compare(path, pages, pictures, text):
    """Every difference between the two readers, and the largest one within the tolerance."""
    notes, largest = [], dict(page=0.0, picture=0.0, lineSide=0.0, lineEdge=0.0)

    def near(kind, page, what, first, second):
        apart = max(abs(a - b) for a, b in zip(first, second, strict=True))
        if apart > TOLERANCE[kind]:
            notes.append(dict(page=page, item=what, mupdf=str(rounded(first)), poppler=str(rounded(second))))
        else:
            largest[kind] = max(largest[kind], round(apart, 3))

    def same(page, what, first, second):
        if first != second:
            notes.append(dict(page=page, item=what, mupdf=str(first), poppler=str(second)))

    with tempfile.TemporaryDirectory() as folder:
        boxes, rows, words, drawn = read_poppler(path, len(pages), folder)
    same(1, "page count", len(pages), len(boxes))
    for page in pages:
        number, left, top = page["page"], *page["mediaBox"][:2]
        box = boxes[number]
        near("page", number, "media box", page["stored"]["mediaBox"], box["MediaBox"])
        near("page", number, "crop box", page["stored"]["cropBox"], box["CropBox"])
        same(number, "rotation", page["rotation"], int(box["rot"][0]))
        size = box["size"][:2]
        near("page", number, "displayed size", (page["width"], page["height"]), size[::-1] if page["rotation"] % 180 else size)
        same(number, "stored text", page["storedText"], bool(words[number - 1]))
        placed = [(picture, place) for picture in pictures for place in picture["placements"] if place["page"] == number]
        listed = [row for row in rows if row["page"] == number]
        for kind, expected in (("image", sorted(described(picture) for picture, _ in placed)),
                               ("smask", sorted(described(picture, "softMask") for picture, _ in placed if "softMask" in picture))):
            same(number, f"{kind} rows", expected, sorted(tuple(row[key] for key in ("object", "width", "height", "bits", "color", "encoding"))
                                                           for row in listed if row["kind"] == kind))
        same(number, "other picture rows", [], [row["kind"] for row in listed if row["kind"] not in ("image", "smask")])
        found = [(x0 + left, y0 + top, x1 + left, y1 + top) for x0, y0, x1, y1 in drawn[number - 1]]
        same(number, "drawn pictures", len(placed), len(found))
        for picture, place in placed if len(found) == len(placed) else []:
            nearest = min(found, key=lambda box: max(abs(a - b) for a, b in zip(box, place["box"])))
            found.remove(nearest)
            near("picture", number, f"box of object {picture['object']}", place["box"], nearest)
        for picture in pictures:
            places = [place for place in picture["placements"] if place["page"] == number]
            if any(place.get("visible", True) is None for place in places):
                shown = [place for place in places if place.get("visible", True) is not None]
                same(number, f"visible uses of object {picture['object']}", len(shown),
                     uses_in_svg(path, number, picture["width"], picture["height"]))
    for line in text:
        second = find_line(words[line["page"] - 1], line["text"])
        upright = pages[line["page"] - 1]["rotation"] % 180 == 0
        ends, edges = ((0, 2), (1, 3)) if upright else ((1, 3), (0, 2))
        near("lineSide", line["page"], f"ends of {line['text']!r}", [line["box"][i] for i in ends], [second[i] for i in ends])
        near("lineEdge", line["page"], f"edges of {line['text']!r}", [line["box"][i] for i in edges], [second[i] for i in edges])
    return notes, largest


def described(picture, part=None):
    """The same picture in the words of pdfimages, which gives a soft mask the number of its picture."""
    source = picture[part] if part else picture
    color = "gray" if part else {"DeviceRGB": "rgb", "DeviceGray": "gray", "CalGray": "gray", "DeviceCMYK": "cmyk",
                                 "ICCBased": "icc", "Indexed": "index"}[picture["colorSpace"]]
    encoding = picture["encoding"] if not part else "flate"
    return picture["object"], source["width"], source["height"], source["bits"], color, {"flate": "image"}.get(encoding, encoding)


def measure(case, lines):
    asset = next(item for item in case["assets"] if item["path"] == case["layout"]["entrypoint"])
    path = ROOT / "assets" / "vendored" / "sha256" / asset["sha256"][:2] / asset["sha256"]
    if hashlib.sha256(path.read_bytes()).hexdigest() != asset["sha256"]:
        raise ValueError(f"{case['id']}: input bytes do not match the catalog")
    pages, pictures, text = read_mupdf(path, lines)
    notes, largest = compare(path, pages, pictures, text)
    return dict(
        schemaVersion=1,
        caseId=case["id"],
        input=dict(path=asset["path"], bytes=asset["bytes"], sha256=asset["sha256"]),
        coordinates=dict(unit="pt", origin="top-left", y="down", page="displayed", order=["left", "top", "right", "bottom"]),
        reader=dict(name="MuPDF", version=pymupdf.mupdf_version),
        check=dict(name="Poppler", version=poppler_version(), largestDifference=largest, disagreements=notes),
        tolerance=TOLERANCE,
        pages=pages,
        pictures=pictures,
        lines=text,
    ), path


def sheets(record, path, folder):
    """Draw picture boxes in red, hidden ones in blue and lines in green on a Poppler render."""
    folder.mkdir(parents=True, exist_ok=True)
    name = record["caseId"].split("/")[-1]
    for page in record["pages"]:
        number = page["page"]
        target = folder / f"{name}-{number}"
        poppler("pdftoppm", "-cropbox", "-r", "100", "-png", "-singlefile", "-f", str(number), "-l", str(number), str(path), str(target))
        sheet = pymupdf.open()
        canvas = sheet.new_page(width=page["width"], height=page["height"])
        canvas.insert_image(canvas.rect, filename=f"{target}.png")
        for picture in record["pictures"]:
            for place in picture["placements"]:
                if place["page"] == number:
                    hidden = place.get("visible", True) is None
                    canvas.draw_rect(pymupdf.Rect(place["box"]), color=(0, 0, 1) if hidden else (1, 0, 0), width=1)
        for line in record["lines"]:
            if line["page"] == number:
                canvas.draw_rect(pymupdf.Rect(line["box"]), color=(0, 0.6, 0), width=0.5)
        canvas.get_pixmap(dpi=100).save(f"{target}.png")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--case", action="append", help="part of a case ID")
    parser.add_argument("--write", action="store_true", help="store the records")
    parser.add_argument("--sheets", type=Path, help="folder for pictures of the pages with the boxes")
    options = parser.parse_args()
    if poppler_version() != POPPLER:
        sys.exit(f"Poppler {POPPLER} is needed, found {poppler_version()}")
    chosen = json.loads(Path(__file__).with_name("documents.json").read_text())
    catalog = {}
    for source in (ROOT / "catalog" / "cases" / "document").glob("document-pdf-*.json"):
        case = json.loads(source.read_text())
        catalog[case["id"]] = case
    failed = 0
    for case_id, lines in chosen.items():
        if options.case and not any(part in case_id for part in options.case):
            continue
        record, path = measure(catalog[case_id], lines)
        target = STORE / f"{case_id.replace('/', '-')}.json"
        stored = json.loads(target.read_text()) if target.exists() else {}
        if "panels" in stored:
            record["panels"] = stored["panels"]
        if options.sheets:
            sheets(record, path, options.sheets)
        if options.write:
            STORE.mkdir(parents=True, exist_ok=True)
            target.write_text(json.dumps(record, indent=2, ensure_ascii=False) + "\n")
            state = "stored"
        else:
            state = "same" if stored == record else "DIFFERENT"
            failed += state != "same"
        check = record["check"]
        print(f"{case_id}: {state}, {len(record['pages'])} pages, {len(record['pictures'])} picture objects, "
              f"{len(record['lines'])} lines, {len(check['disagreements'])} disagreements, {check['largestDifference']}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
