"""Reference values for ordinary pictures, read by software that is not PureJsImage.

Each record in expectations/pictures holds the size, orientation, depth, channels and frames
of one picture, plus means over a grid of cells, a few sample points and, for lossless
pictures, a hash of every sample. A second program checks the first where one is available.

  python -B oracles/pictures.py            replay and compare with the stored records
  python -B oracles/pictures.py --write    measure again and store the records
"""
import argparse
import hashlib
import io
import json
import math
import subprocess
import sys
from pathlib import Path

import imagecodecs
import numpy as np
import tifffile
from PIL import Image, ImageCms, features

ROOT = Path(__file__).resolve().parents[1]
STORE = ROOT / "expectations" / "pictures"
Image.MAX_IMAGE_PIXELS = None
GRID = 8
# Values are stored in levels: the full range of an integer sample is 255 levels.
EXACT = dict(mean=0.001, cell=0.001, sample=0.001)
LOSSY = dict(mean=0.2, cell=0.35, sample=8)
CONVERTED = dict(mean=0.3, cell=0.6, sample=12)
SMALL = dict(mean=1, cell=2.5, sample=8)

TURN = {
    1: lambda a: a, 2: lambda a: a[:, ::-1], 3: lambda a: a[::-1, ::-1], 4: lambda a: a[::-1],
    5: lambda a: a.swapaxes(0, 1), 6: lambda a: np.rot90(a, -1),
    7: lambda a: a[::-1, ::-1].swapaxes(0, 1), 8: lambda a: np.rot90(a, 1),
}


class Unavailable(Exception):
    """This program cannot read this picture."""


def planes(a):
    return a[..., None] if a.ndim == 2 else a


def tool(command):
    done = subprocess.run(command, capture_output=True, check=False)
    if done.returncode:
        raise Unavailable(done.stderr.decode(errors="replace")[:200])
    return done.stdout


def tool_version(command):
    return tool([command, "-version"]).decode().split("\n")[0]


def pillow_version(family):
    part = {"jpeg": "libjpeg_turbo", "webp": "webp", "avif": "avif", "jp2": "jpg_2000", "tiff": "libtiff"}.get(family)
    if not part:
        return Image.__version__
    name = {"libjpeg_turbo": "libjpeg-turbo", "webp": "libwebp", "avif": "libavif", "jpg_2000": "OpenJPEG",
            "libtiff": "libtiff"}[part]
    number = features.version_feature(part) if part == "libjpeg_turbo" else (
        features.version_module(part) if part in ("webp", "avif") else features.version_codec(part))
    return f"{Image.__version__} with {name} {number}"


def pillow(path, family, wanted=None):
    image = Image.open(path)
    count = getattr(image, "n_frames", 1) if image.format in ("GIF", "PNG", "WEBP") else 1
    orientation = (image.tag_v2.get(274, 1) if image.format == "TIFF" else image.getexif().get(274, 1)) or 1
    frames, durations = {}, []
    for index in range(count):
        image.seek(index)
        if count > 1:
            durations.append(image.info.get("duration"))
        if wanted is not None and index not in wanted(count):
            continue
        frame = image
        if frame.mode in ("P", "PA"):
            frame = frame.convert("RGBA" if "transparency" in frame.info or frame.mode == "PA" else "RGB")
        elif frame.mode == "1":
            frame = frame.convert("L")
        elif count > 1 and frame.mode != "RGBA":
            frame = frame.convert("RGBA")
        elif frame.mode == "CMYK":
            ink = np.asarray(frame).astype(np.uint16)
            light = 255 - ink
            frames[index] = np.round(light[..., :3] * light[..., 3:] / 255).astype(np.uint8)
            continue
        frames[index] = planes(np.asarray(frame))
    result = dict(frames=frames, count=count, orientation=orientation)
    if count > 1 and all(value is not None for value in durations):
        result["durations"] = [round(float(value), 3) for value in durations]
    if image.info.get("icc_profile"):
        result["icc"] = image.info["icc_profile"]
    elif image.format == "PNG" and "srgb" not in image.info and image.info.get("gamma"):
        result["gamma"] = image.info["gamma"]
    return result


def codec(name):
    def read(path, _family, wanted=None):
        try:
            data = planes(getattr(imagecodecs, name)(Path(path).read_bytes()))
        except (RuntimeError, ValueError, NotImplementedError) as error:
            raise Unavailable(str(error)[:200]) from error
        if data.ndim == 3:
            return dict(frames={0: data}, count=1)
        chosen = range(len(data)) if wanted is None else wanted(len(data))
        return dict(frames={index: data[index] for index in chosen}, count=len(data))
    return read


def library_version(name):
    wanted = {"jpegxl_decode": "jpegxl_version", "avif_decode": "avif_version", "jpeg2k_decode": "jpeg2k_version",
              "png_decode": "png_version", "gif_decode": "gif_version", "webp_decode": "webp_version"}.get(name)
    own = f"imagecodecs {imagecodecs.__version__}"
    return f"{own} with {getattr(imagecodecs, wanted)()}" if wanted else own


def tiff(path, _family, wanted=None):
    with tifffile.TiffFile(path) as document:
        page = document.pages[0]
        data = page.asarray()
        kind = tifffile.PHOTOMETRIC(page.photometric).name
        if page.planarconfig == 2 and data.ndim == 3:
            data = np.moveaxis(data, 0, -1)
        if kind == "MINISWHITE":
            data = ~data if data.dtype == bool else np.iinfo(data.dtype).max - data
        if kind == "PALETTE":
            table = np.asarray(page.colormap)
            data = np.moveaxis(table[:, data], 0, -1).astype(np.uint16)
        if data.dtype == bool:
            data = data.astype(np.uint8) * 255
        data = planes(data)
        if page.extrasamples and page.extrasamples[0] == 1:
            alpha = data[..., -1:].astype(float)
            color = np.minimum(255, np.round(data[..., :-1] * 255.0 / np.maximum(alpha, 1)))
            data = np.concatenate([np.where(alpha > 0, color, 0).astype(np.uint8), data[..., -1:]], 2)
        turn = page.tags.get("Orientation")
        return dict(frames={0: data}, count=1, orientation=int(turn.value) if turn else 1, bits=page.bitspersample,
                    wideColors=kind == "PALETTE" and bool((data % 257).any()))


MATRIX = {"bt709": (0.2126, 0.0722), "bt2020nc": (0.2627, 0.0593)}


def upsample(plane, axis, smooth):
    """Double one axis. The smooth form is the 3:1 triangle filter that JPEG and WebP readers use."""
    if not smooth:
        return plane.repeat(2, axis)
    before = np.concatenate([plane.take([0], axis), plane.take(range(plane.shape[axis] - 1), axis)], axis)
    after = np.concatenate([plane.take(range(1, plane.shape[axis]), axis), plane.take([-1], axis)], axis)
    pair = np.stack([(3 * plane + before) / 4, (3 * plane + after) / 4], axis + 1)
    shape = list(plane.shape)
    shape[axis] *= 2
    return pair.reshape(shape)


def ffmpeg_planes(path, smooth=True):
    """Decode without letting FFmpeg convert colors, then convert here with exact arithmetic."""
    probe = json.loads(tool(["ffprobe", "-v", "error", "-show_streams", "-show_stream_groups", "-of", "json", str(path)]))
    streams = probe["streams"]
    stream = next((s for s in streams if s.get("disposition", {}).get("default")), streams[0])
    width, height, form = stream["width"], stream["height"], stream["pix_fmt"]

    def decode(index):
        return np.frombuffer(tool(["ffmpeg", "-v", "error", "-noautorotate", "-i", str(path), "-map", f"0:{index}",
                                   "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", form, "-"]), np.uint8)

    grid = next((g["components"][0] for g in probe.get("stream_groups", []) if g["type"] == "Tile Grid"), None)
    if grid:
        stream = next(s for s in streams if s["index"] == grid["subcomponents"][0]["stream_index"])
        width, height, form = grid["width"], grid["height"], stream["pix_fmt"]
        if form not in ("yuv420p", "yuvj420p") or grid["horizontal_offset"] or grid["vertical_offset"]:
            raise Unavailable("this tile grid layout is not handled here")
        whole = [np.zeros((grid["coded_height"] >> part, grid["coded_width"] >> part), np.uint8) for part in (0, 1, 1)]
        for tile in grid["subcomponents"]:
            size = next(s for s in streams if s["index"] == tile["stream_index"])
            w, h, data, at = size["width"], size["height"], decode(tile["stream_index"]), 0
            for plane, part in zip(whole, (0, 1, 1)):
                y, x = tile["tile_vertical_offset"] >> part, tile["tile_horizontal_offset"] >> part
                count = (w >> part) * (h >> part)
                plane[y:y + (h >> part), x:x + (w >> part)] = data[at:at + count].reshape(h >> part, w >> part)
                at += count
        raw = np.concatenate([plane[:height >> part, :width >> part].ravel() for plane, part in zip(whole, (0, 1, 1))])
    else:
        raw = decode(stream["index"])
    if form == "gray":
        return raw.reshape(height, width, 1)
    if form in ("rgb24", "rgba"):
        return raw.reshape(height, width, -1)
    if form in ("bgra", "argb"):
        order = [2, 1, 0, 3] if form == "bgra" else [1, 2, 3, 0]
        return raw.reshape(height, width, 4)[..., order]
    if form == "gbrp":
        return np.moveaxis(raw.reshape(3, height, width), 0, -1)[..., [2, 0, 1]]
    alpha = None
    if form == "yuva420p":
        alpha, raw, form = raw[-width * height:].reshape(height, width, 1), raw[: -width * height], "yuv420p"
    shift = {"yuv420p": (1, 1), "yuvj420p": (1, 1), "yuv422p": (1, 0), "yuvj422p": (1, 0),
             "yuv440p": (0, 1), "yuvj440p": (0, 1), "yuv444p": (0, 0), "yuvj444p": (0, 0)}.get(form)
    if not shift:
        raise Unavailable(f"FFmpeg pixel format {form}")
    across, down = shift
    w, h = -(-width >> across), -(-height >> down)
    luma = raw[: width * height].reshape(height, width).astype(np.float32)
    color = []
    for part in raw[width * height:].reshape(2, h, w).astype(np.float32) - 128:
        if down:
            part = upsample(part, 0, smooth)
        if across:
            part = upsample(part, 1, smooth)
        color.append(part[:height, :width])
    blue, red = color
    if stream.get("color_range") == "tv":
        luma, blue, red = (luma - 16) * (255 / 219), blue * (255 / 224), red * (255 / 224)
    kr, kb = MATRIX.get(stream.get("color_space"), (0.299, 0.114))
    kg = 1 - kr - kb
    rgb = np.stack([luma + 2 * (1 - kr) * red,
                    luma - 2 * kb * (1 - kb) / kg * blue - 2 * kr * (1 - kr) / kg * red,
                    luma + 2 * (1 - kb) * blue], 2)
    rgb = np.clip(np.round(rgb), 0, 255).astype(np.uint8)
    return rgb if alpha is None else np.dstack([rgb, alpha])


def ffmpeg(path, _family, wanted=None):
    return dict(frames={0: ffmpeg_planes(path)}, count=1, partial=True)


def ffmpeg_rgb(path, _family, wanted=None):
    """Every frame, for formats that store RGB or a palette."""
    probe = json.loads(tool(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_streams", "-of", "json", str(path)]))
    stream = probe["streams"][0]
    form = "rgb48le" if "16" in stream["pix_fmt"] or "48" in stream["pix_fmt"] else "rgba"
    kind, channels = (np.dtype("<u2"), 3) if form == "rgb48le" else (np.uint8, 4)
    raw = np.frombuffer(tool(["ffmpeg", "-v", "error", "-noautorotate", "-i", str(path), "-map", "0:v:0", "-fps_mode", "passthrough",
                              "-f", "rawvideo", "-pix_fmt", form, "-"]), kind)
    data = raw.reshape(-1, stream["height"], stream["width"], channels)
    chosen = range(len(data)) if wanted is None else wanted(len(data))
    return dict(frames={index: data[index] for index in chosen if index < len(data)}, count=len(data))


def magick(path, _family, wanted=None):
    head = tool(["magick", "identify", "-format", "%w %h %[channels]\n", f"{path}[0]"]).decode().split()
    width, height = int(head[0]), int(head[1])
    raw = np.frombuffer(tool(["magick", f"{path}[0]", "-depth", "16", "-endian", "LSB", "rgba:-"]), "<u2")
    data = raw.reshape(height, width, 4)
    return dict(frames={0: data if head[2].endswith("a") else data[..., :3]}, count=1, partial=True)


def heic(path, _family, wanted=None):
    """FFmpeg's HEVC planes with nearest chroma. ImageMagick only hands over the ICC profile."""
    result = dict(frames={0: ffmpeg_planes(path, smooth=False)}, count=1)
    if b"icc:" in tool(["magick", "identify", "-verbose", str(path)]):
        result["icc"] = tool(["magick", str(path), "icc:-"])
    return result


def libheif(path, _family, wanted=None):
    """ImageMagick with libheif, which turns the picture as the file asks."""
    data = np.frombuffer(tool(["magick", f"{path}[0]", "-depth", "8", "ppm:-"]), np.uint8)
    width, height = (int(value) for value in data[:40].tobytes().split(b"\n", 3)[1].split())
    return dict(frames={0: data[-width * height * 3:].reshape(height, width, 3)}, count=1, partial=True)


def avif(path, family, wanted=None):
    """libavif returns the samples as stored. Pillow reports the rotation of the file as an Exif value."""
    result = codec("avif_decode")(path, family, wanted)
    return dict(result, orientation=Image.open(path).getexif().get(274, 1) or 1)


def avif_second(path, _family, wanted=None):
    """avifdec with libgav1, which is a different AV1 decoder from dav1d."""
    target = ROOT / ".cache" / "pictures-second.png"
    tool(["avifdec", "-c", "libgav1", "-d", "16", str(path), str(target)])
    data = planes(imagecodecs.png_decode(target.read_bytes()))
    target.unlink()
    return dict(frames={0: data}, count=1)


def rebuilt_jpeg(path, family, wanted=None):
    """JPEG XL that carries a whole JPEG: libjxl gives the JPEG back, Pillow decodes it."""
    return pillow(io.BytesIO(imagecodecs.jpegxl_decode_jpeg(Path(path).read_bytes())), family)


def reference_file(suffix):
    """The decoded picture that the publisher of a conformance set ships next to the input."""
    def read(path, _family, wanted=None):
        target = next(p for p in sorted(Path(path).parent.iterdir()) if p.name == f"ref.{suffix}")
        if suffix == "pfm":
            return dict(frames={0: pfm(target)}, count=1)
        if suffix == "png":
            data = planes(imagecodecs.png_decode(target.read_bytes()))
            icc = Image.open(target).info.get("icc_profile")
            return dict(frames={0: data}, count=1, **({"icc": icc} if icc else {}))
        return pillow(target, "png", wanted)
    return read


def pfm(path):
    kind, size, scale, data = Path(path).read_bytes().split(b"\n", 3)
    width, height = (int(value) for value in size.split())
    samples = np.frombuffer(data, "<f4" if float(scale) < 0 else ">f4")
    return samples.reshape(height, width, 3 if kind == b"PF" else 1)[::-1].astype(np.float32)


def netpbm(path, family, wanted=None):
    return dict(frames={0: pfm(path)}, count=1) if family == "pfm" else magick(path, family)


FFMPEG = ("FFmpeg", lambda: tool_version("ffmpeg").split()[2])
MAGICK = ("ImageMagick", lambda: tool_version("magick").split()[2])
PILLOW = "Pillow"
READERS = {
    "htj2k": (("imagecodecs", lambda: library_version("jpeg2k_decode"), codec("jpeg2k_decode")),
              ("OpenJPH", lambda: imagecodecs.htj2k_version(), codec("htj2k_decode"))),
    "jpeg": ((PILLOW, None, pillow), (*FFMPEG, ffmpeg)),
    "png": ((PILLOW, None, pillow), ("libpng", lambda: library_version("png_decode"), codec("png_decode"))),
    "apng": ((PILLOW, None, pillow), (*FFMPEG, ffmpeg_rgb)),
    "gif": ((PILLOW, None, pillow), (*FFMPEG, ffmpeg_rgb)),
    "webp": ((PILLOW, None, pillow), (*FFMPEG, ffmpeg)),
    "bmp": ((PILLOW, None, pillow), ("imagecodecs", lambda: library_version("bmp"), codec("bmp_decode")),
            (*MAGICK, magick)),
    "tiff": (("tifffile", lambda: tifffile.__version__, tiff), (PILLOW, None, pillow)),
    "jp2": ((PILLOW, None, pillow), (*FFMPEG, ffmpeg_rgb)),
    "avif": (("libavif", lambda: library_version("avif_decode"), avif),
             ("libgav1", lambda: tool(["avifdec", "--version"]).decode().split("\n")[0].strip(), avif_second)),
    "heic": ((*FFMPEG, heic), ("libheif", lambda: f"ImageMagick {MAGICK[1]()}", libheif)),
    "jpeg-xl": (("libjxl", lambda: library_version("jpegxl_decode"), codec("jpegxl_decode")), None),
    "qoi": ((PILLOW, None, pillow), ("imagecodecs", lambda: library_version("qoi"), codec("qoi_decode"))),
    "tga": ((PILLOW, None, pillow), (*MAGICK, magick)),
    "ico": ((PILLOW, None, pillow), (*MAGICK, magick)),
    "pbm": ((PILLOW, None, pillow), (*MAGICK, magick)),
    "pgm": ((PILLOW, None, pillow), (*MAGICK, magick)),
    "ppm": ((PILLOW, None, pillow), (*MAGICK, magick)),
    "pam": ((*MAGICK, magick), (*FFMPEG, ffmpeg_rgb)),
    "pfm": (("direct reading of the float values", lambda: "1", netpbm), None),
    "radiance-hdr": (("imagecodecs", lambda: library_version("rgbe"), codec("rgbe_decode")), None),
}
# Properties that the readers above do not report by themselves.
CASES = json.loads((Path(__file__).with_name("pictures.json")).read_text())


def chosen_frames(count):
    return sorted({0, count // 2, count - 1})


def opaque(a, bits):
    """Hide color where alpha is less than half a level, and drop an alpha channel that is never used."""
    if a.shape[2] in (2, 4):
        full = 1 if a.dtype.kind == "f" else 255
        level = a[..., -1] * scale_of(a, bits)
        if (level == full).all():
            return a[..., :-1]
        a = a.copy()
        a[level * (255 / full) < 0.5, :-1] = 0
        if a.shape[2] == 2:
            a = a[..., [0, 0, 0, 1]]
    return a


def summary(a, scale, exact):
    height, width, channels = a.shape
    rows, columns = min(GRID, height), min(GRID, width)
    ys = [index * height // rows for index in range(rows + 1)]
    xs = [index * width // columns for index in range(columns + 1)]
    cells = np.array([[a[ys[r]:ys[r + 1], xs[c]:xs[c + 1]].reshape(-1, channels).mean(0, dtype=np.float64)
                       for c in range(columns)] for r in range(rows)]) * scale
    weight = np.array([[(ys[r + 1] - ys[r]) * (xs[c + 1] - xs[c]) for c in range(columns)] for r in range(rows)])
    mean = (cells * weight[..., None]).sum((0, 1)) / weight.sum()
    points = sorted({((2 * i + 1) * width // 8, (2 * j + 1) * height // 8) for j in range(4) for i in range(4)},
                    key=lambda point: point[::-1])
    result = dict(
        channels=channels,
        mean=rounded(mean),
        grid=[columns, rows],
        cells=[rounded(cells[..., channel].ravel()) for channel in range(channels)],
        samples=[dict(x=x, y=y, value=rounded(a[y, x].astype(np.float64) * scale)) for x, y in points],
    )
    if exact and a.dtype.kind == "u":
        result["sha256"] = canonical_hash(a)
    return result


def rounded(values):
    return [0.0 if abs(value) < 5e-7 else round(float(value), 4) for value in values]


def canonical_hash(a):
    """RGBA, 16 bits little endian, rows from the top. 8-bit samples are multiplied by 257."""
    digest = hashlib.sha256()
    for start in range(0, a.shape[0], 256):
        part = a[start:start + 256].astype(np.uint32)
        if a.dtype == np.uint8:
            part *= 257
        rgba = np.full((*part.shape[:2], 4), 65535, "<u2")
        rgba[..., :3] = part[..., :3] if part.shape[2] >= 3 else part[..., :1]
        if part.shape[2] == 4:
            rgba[..., 3] = part[..., 3]
        digest.update(rgba.tobytes())
    return digest.hexdigest()


def to_srgb(a, icc):
    """Relative colorimetric conversion by LittleCMS, or None when the profile is sRGB already."""
    source = ImageCms.ImageCmsProfile(io.BytesIO(icc))
    if source.profile.xcolor_space.strip() not in ("RGB", "GRAY") or a.dtype != np.uint8:
        return None
    color = a[..., :3] if a.shape[2] >= 3 else a[..., 0]
    if source.profile.xcolor_space.strip() == "GRAY" and color.ndim == 3:
        return None
    image = Image.fromarray(np.ascontiguousarray(color))
    done = np.asarray(ImageCms.profileToProfile(image, source, ImageCms.createProfile("sRGB"),
                                                renderingIntent=ImageCms.Intent.RELATIVE_COLORIMETRIC,
                                                outputMode="RGB"))
    return np.dstack([done, a[..., 3]]) if a.shape[2] == 4 else done


def gamma_to_srgb(a, gamma):
    """What Chrome and WebKit show for a PNG with a gAMA chunk. Firefox shows the stored samples."""
    # A gamma near 1/2.2 is meant to be sRGB. libpng ignores the same difference.
    if a.dtype.kind != "u" or abs(gamma * 2.2 - 1) < 0.05:
        return None
    top = np.iinfo(a.dtype).max
    color = a if a.shape[2] in (1, 3) else a[..., :-1]
    light = (color / top) ** (1 / gamma)
    shown = np.where(light <= 0.0031308, light * 12.92, 1.055 * light ** (1 / 2.4) - 0.055)
    done = np.round(shown * top).astype(a.dtype)
    return done if color.shape == a.shape else np.dstack([done, a[..., -1]])


def scale_of(a, bits):
    if a.dtype.kind == "f":
        return 1.0
    top = np.iinfo(a.dtype).max
    # Some libraries leave 9 to 14 bit samples in the low bits of a 16-bit word.
    if a.dtype == np.uint16 and bits and bits < 16 and int(a.max()) < 1 << bits:
        top = (1 << bits) - 1
    return 255.0 / top


def measure(case, folder):
    family = case["format"]["family"]
    extra = CASES.get(case["id"], {})
    entry = case["layout"]["entrypoint"]
    asset = next(a for a in case["assets"] if a["path"] == entry)
    path = folder / entry
    if hashlib.sha256(path.read_bytes()).hexdigest() != asset["sha256"]:
        raise ValueError(f"{case['id']}: input bytes do not match the catalog")
    first, second, *others = [*READERS["apng" if extra.get("animated") else family], None][:3]
    if family == "jpeg" and {"motif.reproduction", "motif.look-alike"} & set(case["format"]["features"]):
        second = ("imagecodecs", lambda: library_version("jpeg8_decode"), codec("jpeg8_decode"))
    if "reference" in extra:
        second = first
        first = ("reference picture from the publisher", lambda: extra["revision"], reference_file(extra["reference"]))
    if extra.get("reader") == "jxl-jpeg":
        first, second = ("libjxl and Pillow", lambda: f"{library_version('jpegxl_decode')}, {pillow_version('jpeg')}", rebuilt_jpeg), first
    name, version, read = first
    try:
        got = read(path, family, chosen_frames)
    except OSError:
        if not others:
            raise
        # The first program cannot read this variant, so the next two take over.
        (name, version, read), second = second, others[0]
        got = read(path, family, chosen_frames)
    version = version() if version else pillow_version(family)
    orientation = extra.get("orientation", got.get("orientation", 1))
    turned = TURN[1 if extra.get("alreadyTurned") else orientation]
    exact = extra.get("exact", family not in ("jpeg", "heic", "avif", "jpeg-xl", "jp2", "htj2k", "webp"))
    sample = got["frames"][0].dtype
    bits = extra.get("bitDepth") or got.get("bits") or (32 if sample.kind == "f" else 8 * sample.itemsize)
    frames = {index: opaque(turned(frame), bits) for index, frame in got["frames"].items()}
    shown = frames[0]
    few = shown.shape[0] * shown.shape[1] < 64 * GRID * GRID
    tolerance = EXACT if exact else SMALL if few else LOSSY
    stored = [dict(frame=index, **summary(frame, scale_of(frame, bits), exact)) for index, frame in sorted(frames.items())]
    renderings = [dict(color="stored", tolerance=extra.get("tolerance", tolerance), frames=stored)]
    if got.get("icc") and len(frames) == 1:
        converted = to_srgb(shown, got["icc"])
        if converted is not None and not np.array_equal(converted, shown):
            renderings.append(dict(
                color="srgb",
                converter=f"LittleCMS {features.version_module('littlecms2')}, relative colorimetric",
                tolerance=SMALL if few else CONVERTED,
                frames=[dict(frame=0, **summary(converted, 255 / 255, False))]))
    if got.get("gamma") and len(frames) == 1:
        converted = gamma_to_srgb(shown, got["gamma"])
        if converted is not None:
            renderings.append(dict(
                color="srgb",
                converter=f"PNG gAMA {got['gamma']} to light, then the sRGB curve",
                tolerance=SMALL if few else CONVERTED,
                frames=[dict(frame=0, **summary(converted, scale_of(converted, bits), False))]))
    if got.get("wideColors"):
        bytes_only = opaque(turned(pillow(path, family)["frames"][0]), 8)
        renderings.append(dict(
            color="stored",
            converter=f"Pillow {pillow_version(family)}, which keeps the high byte of each 16-bit palette color",
            tolerance=EXACT,
            frames=[dict(frame=0, **summary(bytes_only, 1.0, exact))]))
    turned_size = orientation >= 5
    height, width = shown.shape[:2]
    record = dict(
        schemaVersion=1,
        caseId=case["id"],
        input=dict(path=entry, bytes=asset["bytes"], sha256=asset["sha256"]),
        reader=dict(name=name, version=version),
        stored=dict(width=height if turned_size else width, height=width if turned_size else height,
                    orientation=orientation, bitDepth=bits, channels=extra.get("channels", shown.shape[2]),
                    sampleType="float" if shown.dtype.kind == "f" else "unsigned"),
        display=dict(width=width, height=height),
        frames=got["count"],
        renderings=renderings,
    )
    if "durations" in got:
        record["frameDurationsMs"] = got["durations"]
    if "notes" in extra:
        record["notes"] = extra["notes"]
    checks = []
    if second and not extra.get("noSecond"):
        label, number, again = second
        number = number() if number else pillow_version(family)
        checks.append(cross_check(record, frames, label, number, again, path, family, extra, turned, bits))
    record["checks"] = checks
    return record


def cross_check(record, frames, label, number, again, path, family, extra, turned, bits):
    result = dict(name=label, version=number)
    try:
        other = again(path, family, chosen_frames)
    except (Unavailable, OSError, SyntaxError) as error:
        return dict(result, result="could not read", reason=str(error)[:160])
    worst, means = 0.0, None
    for index, frame in frames.items():
        if index not in other["frames"]:
            continue
        data = other["frames"][index]
        if not extra.get("secondAlreadyTurned"):
            data = turned(data)
        if extra.get("secondPremultiplied"):
            data = data.astype(float) * scale_of(data, bits) / 255
            data = np.dstack([data[..., :3] / np.maximum(data[..., 3:], 1e-9), data[..., 3:]])
            data = np.round(np.clip(data, 0, 1) * 65535).astype(np.uint16)
        data = opaque(data, bits)
        if data.shape[:2] != frame.shape[:2]:
            return dict(result, result="different size", reason=f"{data.shape[1]}x{data.shape[0]}")
        if family == "htj2k" and data.shape == frame.shape:
            # A few clipped highlights can disappear in an 8 by 8 grid.
            limit = record["renderings"][0]["tolerance"]["sample"]
            scale = scale_of(frame, bits)
            count = 0
            for y in range(0, frame.shape[0], 64):
                delta = frame[y:y + 64].astype(np.int32) - data[y:y + 64]
                count += np.count_nonzero(np.abs(delta) * scale > limit)
            if count:
                result["reason"] = f"{count} component samples exceed the tolerance of {limit} levels."
        left, right = summary(frame, scale_of(frame, bits), False), summary(data, scale_of(data, bits), False)
        c = max(left["channels"], right["channels"])
        wide = lambda s, key: np.array(s[key] if s["channels"] == c else expand(s[key], s["channels"], c), float)
        worst = max(worst, float(np.abs(wide(left, "cells") - wide(right, "cells")).max()))
        if means is None:
            means = rounded(wide(right, "mean") - wide(left, "mean"))
    limit = record["renderings"][0]["tolerance"]
    small = worst <= limit["cell"] + 1e-6 and max(abs(v) for v in means) <= limit["mean"] + 1e-6
    result.update(result="agrees" if small and "reason" not in result else "differs",
                  meanDifference=means, largestCellDifference=round(worst, 4))
    if not other.get("partial"):
        result["frames"] = other["count"]
        if other["count"] != record["frames"]:
            result["result"] = "differs"
    return result


def expand(values, channels, wanted):
    values = list(values)
    if channels == 1:
        values = values * 3
    if wanted == 4 and len(values) == 3:
        full = 255.0 if not isinstance(values[0], list) else [255.0] * len(values[0])
        values.append(full)
    return values


def same(a, b):
    """Stored numbers are rounded, so allow the last digit to move."""
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(same(a[k], b[k]) for k in a)
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(same(x, y) for x, y in zip(a, b))
    if isinstance(a, (int, float)) and isinstance(b, (int, float)) and not isinstance(a, bool):
        return math.isclose(a, b, abs_tol=2e-4)
    return a == b


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--write", action="store_true")
    parser.add_argument("--case", action="append", default=[], help="part of a case ID")
    parser.add_argument("--materialized", type=Path, default=ROOT / ".cache" / "materialized")
    options = parser.parse_args()
    STORE.mkdir(parents=True, exist_ok=True)
    failed = 0
    for path in sorted((ROOT / "catalog" / "cases" / "ordinary").glob("*.json")):
        case = json.loads(path.read_text())
        if options.case and not any(part in case["id"] for part in options.case):
            continue
        folder = options.materialized / case["id"]
        target = STORE / f"{case['id'].replace('/', '-')}.json"
        if not (folder / case["layout"]["entrypoint"]).exists():
            print(f"{case['id']}: not materialized", file=sys.stderr)
            failed += 1
            continue
        record = measure(case, folder)
        check = record["checks"][0] if record["checks"] else dict(name="none", result="no second reader")
        text = f"{case['id']}: {record['reader']['name']}; {check['name']} {check['result']}"
        if "meanDifference" in check:
            text += f" {check['meanDifference']} cell {check['largestCellDifference']}"
        if options.write:
            target.write_text(json.dumps(record, ensure_ascii=False) + "\n")
        elif not target.exists() or not same(record, json.loads(target.read_text())):
            text += " | DOES NOT MATCH THE STORED RECORD"
            failed += 1
        print(text + (f" ({check['reason']})" if "reason" in check else ""))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
