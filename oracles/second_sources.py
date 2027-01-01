"""Check research files that give a format family a second, openly licensed source. Run via regions.py."""
from importlib.metadata import version
import xml.etree.ElementTree as ET
from zipfile import ZipFile

import numpy as np

from instrument_maps import linear, series, xy_selection
from microanalysis import region
from real_demos import digest_region

# Two points with exchanged coordinates find a reader that swaps the axes.
POINTS = [(13, 7), (7, 13)]


def index(**lengths):
    return [dict(id=name, length=n, coordinateType="index") for name, n in lengths.items()]


def windows(dataset, image, axes, boxes=(), whole=True, **fixed):
    """Single points, small boxes (x, y, width, height) and a digest of the whole plane."""
    found = [region(dataset, axes, ["x", "y"], x, y, image[y:y+h, x:x+w], **fixed)
             for x, y, w, h in [(*p, 1, 1) for p in POINTS] + list(boxes)]
    if whole:
        height, width = image.shape
        found.append(digest_region(dataset, axes, xy_selection(0, 0, width, height, **fixed), image))
    return found


def expect(image, shape, dtype, low, high, invalid=0):
    bad = int(np.count_nonzero(~np.isfinite(image)))
    found = (image.shape, image.dtype.name, float(np.nanmin(image)), float(np.nanmax(image)), bad)
    if found != (shape, dtype, low, high, invalid):
        raise ValueError(f"Unexpected samples {found}")


def heights(path, **options):
    """SurfaceTopography returns [x, y]. NaN marks a missing height."""
    from SurfaceTopography import open_topography
    with open_topography(str(path)) as reader:
        topography = reader.topography(**options)
        return np.ma.filled(topography.heights(), np.nan).T, topography, reader


def snom(path):
    from registered_inputs import gsf
    image, axes = gsf(path)
    shape, low, high = {
        "snom-633nm.gsf": ((200, 200), 0.5474525094032288, 43.82205581665039),
        "snom-730nm.gsf": ((199, 76), -6.2502641677856445, 14.867537498474121),
    }[path.name]
    expect(image, shape, "float32", low, high)
    if b"ZUnits=m" in path.read_bytes()[:400] or any(a["unit"] != "m" for a in axes):
        raise ValueError("Expected metres for X and Y and no value unit")
    return ["numpy"], windows("surface", image, axes)


def gold_crop(path):
    from PIL import Image
    from registered_inputs import gsf
    image, axes = gsf(path)
    expect(image, (768, 768), "float32", 249.1166229248047, 1219.8629150390625)
    with Image.open(path.with_name("gold-hrtem-crop-label.png")) as picture:
        label = np.asarray(picture)
    if (label.shape != image.shape or np.unique(label).tolist() != [0, 255]
            or np.count_nonzero(label) != 192219):
        raise ValueError("Unexpected particle label")
    return ["numpy", "pillow"], windows("surface", image, axes, [(340, 560, 5, 3)])


def gold(path):
    from PIL import Image
    from rsciio.digitalmicrograph import file_reader
    signal = file_reader(str(path))[0]
    image = signal["data"]
    expect(image, (4096, 4096), "float32", 0, 2620.421630859375)
    axes = [linear(a["name"], a["size"], a["offset"], a["scale"], a["units"]) for a in signal["axes"][::-1]]
    if any(a["unit"] != "nm" for a in axes):
        raise ValueError("Expected nm")
    with Image.open(path.with_name("gold-hrtem-label.png")) as picture:
        label = np.asarray(picture) > 0
    if label.shape != image.shape or np.count_nonzero(label[3328:4096, 2080:2848]) != 192219:
        raise ValueError("Unexpected particle label")
    # The digest covers the samples of scientific/gsf/gold-hrtem-crop.
    crop = digest_region("image-1", axes, xy_selection(2080, 3328, 768, 768), image[3328:4096, 2080:2848])
    return ["rosettasciio", "pillow"], windows("image-1", image, axes, [(2420, 3888, 5, 3)], whole=False) + [crop]


def jpk(path):
    import tifffile
    with tifffile.TiffFile(path) as tiff:
        head = {t.code: t.value for t in tiff.pages[0].tags}
        page = tiff.pages[1]
        tags = {t.code: t.value for t in page.tags}
        slots = [tags[0x8090 + 48*k] for k in range(tags[0x8080])]
        slot = 0x8090 + 48*slots.index(tags[0x8081])
        raw = page.asarray()
        if (tiff.byteorder != ">" or len(tiff.pages) != 13 or head[0x8045] != 0 or head[0x804b] != "bottomUp"
                or tags[0x8050] != "measuredHeight" or tags[0x8051] != 1
                or tags[slot + 18] != "m" or tags[slot + 19] != "LinearScaling"):
            raise ValueError("Expected the measured height of the retrace")
        scale, offset = tags[slot + 20], tags[slot + 21]
    # The grid is not reflected, so the first stored row is the lowest row of the picture.
    raw = raw[::-1]
    expect(raw, (128, 256), "int32", -479223145, -435892089)
    metres = raw * scale + offset
    other, topography, reader = heights(path, channel_index=0)
    if reader.channels[0].name != "Height (measured, retrace)" or topography.unit != "m":
        raise ValueError("Unexpected default channel")
    limit = 2 * float(np.spacing(np.abs(metres).max()))
    np.testing.assert_allclose(other, metres, rtol=0, atol=limit)
    step = head[0x8042] / head[0x8046]
    if head[0x8043] / head[0x8047] != step:
        raise ValueError("Expected square samples")
    # Y grows from the lowest row upward.
    axes = [dict(id="x", length=256, coordinateType="linear", step=step, unit="m"),
            dict(id="y", length=128, coordinateType="linear", step=-step, unit="m")]
    found = windows("channel/1", metres, axes, [(120, 60, 5, 3)], whole=False)
    for item in found:
        item["tolerance"] = limit
    return ["tifffile", "SurfaceTopography"], found + windows("raw/1", raw, axes)


def stylus(path):
    line, topography, reader = heights(path)
    expect(line, (30001,), "float64", -10.942194394540415, 12.848350831775726)
    extent = reader.manifest["/1D_Data/Raw/Extent"].value
    step = reader.manifest["/MetaData/MeasurementSettings/ScanResolution"].value
    # The extent is the distance between the first and the last point.
    if topography.unit != "µm" or abs(extent / 30000 - step) > 1e-12:
        raise ValueError("Unexpected stylus sampling")
    axes = [linear("x", 30001, 0, step, "µm")]
    return ["SurfaceTopography"], [
        region("image", axes, ["x"], x, 0, line[x:x+n]) for x, n in [(0, 5), (13, 5), (12345, 64), (29996, 5)]
    ] + [digest_region("image", axes, series("x", 0, 30001), line[None])]


def damage(path):
    image, topography, reader = heights(path)
    expect(image, (1000, 1200), "float64", -68.9374213444519, -1.7596953795855046, 101996)
    pixel = reader.manifest["/MetaData/PixelSize"].value
    # Each extent is the distance between the first and the last sample center.
    for name, n in (("Dimension1Extent", 1000), ("Dimension2Extent", 1200)):
        if abs(reader.manifest["/2D_Data/Raw/" + name].value / (n - 1) - pixel) > 1e-12:
            raise ValueError("Unexpected sampling")
    if topography.unit != "µm":
        raise ValueError("Unexpected height unit")
    axes = [linear("x", 1200, 0, pixel, "µm"), linear("y", 1000, 0, pixel, "µm")]
    # The second box lies across a hole: 7 of its 15 samples are missing.
    return ["SurfaceTopography"], windows("height", image, axes, [(0, 0, 5, 3), (599, 497, 5, 3)], whole=False)


def lambda_stack(path):
    import tifffile
    with tifffile.TiffFile(path) as tiff:
        stack = tiff.series[0].asarray()
        info, page = tiff.lsm_metadata, tiff.pages[0]
        data = path.read_bytes()
        strips = [np.frombuffer(data, np.uint8, n, start).reshape(512, 512) for start, n in
                  zip(page.tags["StripOffsets"].value, page.tags["StripByteCounts"].value, strict=True)]
    np.testing.assert_array_equal(stack, strips)
    expect(stack, (22, 512, 512), "uint8", 0, 180)
    table = info["ChannelWavelength"]
    np.testing.assert_allclose(table[:, 0], (497.808838 + 10*np.arange(22)) * 1e-9, rtol=1e-9)
    np.testing.assert_allclose(table[:, 1] - table[:, 0], 1e-8, rtol=1e-6)
    axes = [linear("x", 512, info["OriginX"], info["VoxelSizeX"], "m"),
            linear("y", 512, info["OriginY"], info["VoxelSizeY"], "m"),
            dict(id="z", length=1), dict(id="channel", length=22), dict(id="time", length=1)]
    return ["tifffile"], [r for c in (0, 7, 21)
                          for r in windows("image-0", stack[c], axes, z=0, channel=c, time=0)]


def tubulin(path):
    from PIL import Image
    import tifffile
    with tifffile.TiffFile(path) as tiff:
        stack = tiff.series[0].asarray()
        info = tiff.imagej_metadata
        pixels, units = tiff.pages[0].tags["XResolution"].value
        if (tiff.series[0].axes != "ZYX" or info["unit"] != "micron" or info["slices"] != 26
                or tiff.pages[0].tags["YResolution"].value != (pixels, units)):
            raise ValueError("Expected one ImageJ stack in micrometres")
    expect(stack, (26, 256, 256), "uint8", 0, 86)
    with Image.open(path) as picture:
        for z, plane in enumerate(stack):
            picture.seek(z)
            np.testing.assert_array_equal(np.asarray(picture), plane)
    axes = [linear("x", 256, 0, units / pixels, "µm"), linear("y", 256, 0, units / pixels, "µm"),
            linear("z", 26, 0, info["spacing"], "µm")]
    return ["tifffile", "pillow"], [r for z in (0, 7, 13) for r in windows("series-0", stack[z], axes, z=z)]


def petal(path):
    from PIL import Image
    import tifffile
    with tifffile.TiffFile(path) as tiff:
        page = tiff.pages[0]
        image, tags, palette = page.asarray(), page.tags, page.colormap
    # The palette is the plain gray ramp, so an index is also the gray value.
    np.testing.assert_array_equal(palette, np.tile(np.arange(256) * 257, (3, 1)))
    # 271 dots per inch is a size on paper. No tag gives the size of a pixel on the petal.
    if [tags[t].value for t in ("XResolution", "YResolution", "ResolutionUnit")] != [(2710000, 10000)] * 2 + [2]:
        raise ValueError("Unexpected print resolution")
    with Image.open(path) as picture:
        np.testing.assert_array_equal(np.asarray(picture), image)
    expect(image, (1024, 1280), "uint8", 0, 255)
    # The instrument wrote a black strip below row 960, with a white bar for 10 um in columns 850 to 956.
    bar = np.zeros((15, 115), np.uint8)
    bar[:, 4:111] = 255
    if image[960:969, :961].any():
        raise ValueError("Unexpected strip")
    np.testing.assert_array_equal(image[969:984, 846:961], bar)
    axes = [dict(id=name, length=n, coordinateType="index") for name, n in (("x", 1280), ("y", 1024))]
    return ["tifffile", "pillow"], windows("series-0", image, axes, [(510, 380, 5, 3), (846, 976, 115, 1)])


def header_text(text):
    pairs = (line.split("=", 1) for line in text.splitlines() if "=" in line and not line.startswith("#"))
    return {key.strip(): value.strip() for key, value in pairs}


def triboscan(path):
    data = path.read_bytes()
    head = header_text(data[:4096].decode("utf-16-le").rstrip("\0"))
    # The Unicode variant counts the header in characters of two bytes.
    image = np.frombuffer(data, "<f4", 512*512, 2*int(head["headersize"])).reshape(512, 512).astype(np.float64)
    expect(image, (512, 512), "float64", 134.00650024414062, 172.88479614257812)
    if (head["fileformat"], head["xunit"], head["yunit"], head["zunit"]) != ("bcrf_unicode", *["nm"]*3):
        raise ValueError("Expected a Unicode BCRF in nm")
    other, topography, _ = heights(path)
    np.testing.assert_array_equal(other, image)
    axes = [linear(k, 512, 0, float(head[k + "length"]) / 512, "nm") for k in "xy"]
    return ["numpy", "SurfaceTopography"], windows(None, image, axes, [(250, 250, 5, 3)])


def gwyddion_sdf(path):
    text, body = path.read_text(encoding="ascii").split("*\n", 1)
    head = header_text(text)
    image = (np.array(body.split(), np.float64) * float(head["Zscale"])).reshape(512, 512)
    expect(image, (512, 512), "float64", 1.34007e-07, 1.72885e-07)
    if not text.startswith("aBCR-0.0") or head["DataType"] != "3" or head["NanPresent"] != "0":
        raise ValueError("Expected ASCII surface data")
    # The file has no line ends between profiles, so SurfaceTopography returns one long row.
    other, *_ = heights(path, physical_sizes=(1.0,))
    np.testing.assert_array_equal(other.ravel(), image.ravel())
    axes = [linear(k, 512, 0, head[k.upper() + "scale"], "m") for k in "xy"]
    return ["numpy", "SurfaceTopography"], windows(None, image, axes, [(250, 250, 5, 3)])


def sensofar(path):
    with ZipFile(path) as archive:
        general = ET.fromstring(archive.read("index.xml")).find("GENERAL")
        image = np.frombuffer(archive.read("LAYER_0.raw"), "<f4").reshape(1024, 1224).astype(np.float64)
    if (general.findtext("IMAGE_SIZE_X"), general.findtext("IMAGE_SIZE_Y")) != ("1224", "1024"):
        raise ValueError("Unexpected PLUx size")
    expect(image, (1024, 1224), "float64", -0.07557229697704315, 0.0786559134721756)
    other, topography, _ = heights(path)
    np.testing.assert_array_equal(other, image)
    if topography.unit != "µm":
        raise ValueError("Unexpected height unit")
    axes = [linear("x", 1224, 0, general.findtext("FOV_X"), "µm"),
            linear("y", 1024, 0, general.findtext("FOV_Y"), "µm")]
    return ["numpy", "SurfaceTopography"], windows("height", image, axes, [(1000, 100, 5, 3)])


def nanosurf(path):
    data = path.read_bytes()
    text, _, samples = data.partition(b"#!")
    sections, current = {}, {}
    for line in text.decode("latin-1").splitlines():
        if line.startswith("["):
            current = sections.setdefault(line.strip("[] "), {})
        elif "=" in line:
            key, value = line.split("=", 1)
            current[key] = value
    frames = [sections[sections["DataSet"][f"Gr{g}-Ch{c}"]] for g in (0, 1) for c in (1, 2, 3)]
    if (sections["DataSet-Info"]["Scan direction"] != "Down" or len(samples) != 6*512*512*2
            or any((f["Points"], f["Lines"]) != ("512", "512") for f in frames)):
        raise ValueError("Expected three channels of a downward scan in two directions")
    # SurfaceTopography puts the last stored line on top, as Gwyddion does. The header does not say which
    # edge of the picture the first line belongs to.
    planes = np.frombuffer(samples, "<i2").reshape(6, 512, 512)[:, ::-1]
    found = []
    # Heights come first in each direction. Amplitude and phase follow.
    for direction, channel in enumerate((0, 3)):
        frame, raw = frames[channel], planes[channel]
        if [frame[f"Dim{i}"] for i in ("2Name", "0Unit", "1Unit", "2Unit")] != ["Z-Axis", "m", "m", "m"]:
            raise ValueError("Expected heights in metres")
        scale, low = float(frame["Dim2Range"]) / 65536, float(frame["Dim2Min"])
        metres = low + (raw.astype(np.float64) + 32768) * scale
        other, *_ = heights(path, channel_index=direction)
        np.testing.assert_allclose(other, metres, rtol=0, atol=1e-20)
        step = float(frame["Dim0Range"]) / 512
        if frame["Dim1Range"] != frame["Dim0Range"]:
            raise ValueError("Expected square samples")
        axes = [dict(id=k, length=512, coordinateType="linear", step=v, unit="m") for k, v in (("x", step), ("y", -step))]
        found += windows(f"channel/1/{['forward', 'backward'][direction]}", raw, axes, [(311, 37, 5, 3)])
    return ["numpy", "SurfaceTopography"], found


def profile(path):
    with ZipFile(path) as archive:
        root = ET.fromstring(archive.read("main.xml"))
    if ([root.findtext(f"Record3/MatrixDimension/Size{k}") for k in "XYZ"] != ["9600", "1", "1"]
            or root.findtext("Record1/FeatureType") != "PRF"):
        raise ValueError("Expected one profile")
    line = np.array([float(e.text) for e in root.iterfind("Record3/DataList/Datum")])
    expect(line, (9600,), "float64", -4.276108405727739e-05, -2.840928388373365e-05)
    axes = [dict(id="x", length=9600, coordinateType="linear", unit="m",
                 step=float(root.findtext("Record1/Axes/CX/Increment")))]
    return ["numpy"], [region(None, axes, ["x"], x, 0, line[x:x+n]) for x, n in [(0, 5), (5000, 64), (9595, 5)]
                       ] + [digest_region(None, axes, series("x", 0, 9600), line[None])]


def titan(path):
    from astropy.io import fits
    with fits.open(path, do_not_scale_image_data=True) as (primary,):
        head, cube = primary.header, primary.data
    data = path.read_bytes()
    plain = np.frombuffer(data, ">f4", cube.size, data.index(b"END" + b" "*77) // 2880 * 2880 + 2880)
    np.testing.assert_array_equal(plain.reshape(cube.shape), cube)
    expect(cube, (131, 51, 51), "float32", -0.03556256741285324, 0.45714855194091797)
    if (head["BUNIT"].strip(), head["BSCALE"], head["BZERO"], head["CTYPE3"]) != ("Jy/beam", 1, 0, "FREQ"):
        raise ValueError("Expected a frequency cube in Jy/beam")
    first = head["CRVAL3"] + (1 - head["CRPIX3"]) * head["CDELT3"]
    axes = [dict(id="x", length=51, unit="deg"), dict(id="y", length=51, unit="deg"),
            linear("axis-3", 131, first, head["CDELT3"], "Hz")]
    # Channel 9 holds the brightest sample. Channel 65 is the middle of the cube.
    return ["astropy", "numpy"], [r for c in (9, 65) for r in
                                  windows("hdu-0", cube[c], axes, [(24, 37, 5, 3)], **{"axis-3": c})]


def granite(path):
    from rsciio.mla_xpoints import file_reader
    signal, = file_reader(str(path), jkf=False)
    spectra, head = signal["data"], signal["original_metadata"]["spectrum_headers"]
    expect(spectra, (866, 2000), "uint16", 0, 168)
    fields = np.column_stack([head[k] for k in ("x", "y", "width", "height", "bse_mode", "bse_mode_fraction")])
    points, energy = [dict(id="field", length=9), dict(id="record", length=866)], index(energy=2000, record=866)
    found = []
    for first in (0, 7, 864):
        found += [region("points", points, ["field", "record"], 0, first, fields[first:first+2].astype(np.float64)),
                  region("spectra", energy, ["energy", "record"], 170, first, spectra[first:first+2, 170:186])]
    return ["rosettasciio"], found + [digest_region("spectra", energy, dict(
        displayAxes=["energy", "record"], x=0, y=0, width=2000, height=866, fixedIndices=[]), spectra)]


def companion(path):
    from PIL import Image
    import tifffile
    name = "{http://www.openmicroscopy.org/Schemas/OME/2016-06}"
    root = ET.parse(path).getroot()
    pixels = root.findall(name + "Image")[0].find(name + "Pixels")
    planes = {}
    for data in pixels.findall(name + "TiffData"):
        file = path.with_name(data.find(name + "UUID").get("FileName"))
        page = int(data.get("IFD", 0))
        plane = tifffile.imread(file, key=page)
        with Image.open(file) as picture:
            picture.seek(page)
            np.testing.assert_array_equal(np.asarray(picture), plane)
        planes[int(data.get("FirstC", 0)), int(data.get("FirstZ", 0))] = plane
    stack = np.stack([[planes[c, z] for z in range(3)] for c in range(4)])
    if [pixels.get("Size" + k) for k in "XYZCT"] != ["512", "512", "3", "4", "1"] or len(planes) != 12:
        raise ValueError("Unexpected position")
    expect(stack, (4, 3, 512, 512), "uint16", 1451, 25203)
    # OME-XML defines µm when no unit is written.
    axes = [linear("x", 512, 0, pixels.get("PhysicalSizeX"), "µm"), linear("y", 512, 0, pixels.get("PhysicalSizeY"), "µm"),
            dict(id="channel", length=4), linear("z", 3, 0, pixels.get("PhysicalSizeZ"), "µm"), dict(id="time", length=1)]
    return ["tifffile", "pillow"], [r for c, z in [(0, 0), (1, 2), (3, 1)] for r in windows(
        "image-0", stack[c, z], axes, channel=c, z=z, time=0)]


def film(path):
    from rsciio.bruker._api import BCF_reader
    header = BCF_reader(str(path)).header
    image, = header.image.images
    image, spectrum = np.asarray(image["data"]), header.spectra_data[0]
    counts = spectrum.data.astype(np.uint32)
    expect(image, (416, 564), "uint16", 0, 65535)
    if counts.shape != (4096,) or counts.sum() != 2167794:
        raise ValueError("Unexpected stored spectrum")
    energy = [linear("energy", 4096, spectrum.offset, spectrum.scale, "keV")]
    return ["rosettasciio"], windows("image/0", image, index(x=564, y=416), [(300, 10, 5, 3)]) + [
        digest_region("SpectrumData0", energy, series("energy", 0, 4096), counts[None])]


def aerosol(path):
    import h5py
    from hdf5_windows import check_layout
    with h5py.File(path) as file:
        spectra, peaks = file["FullSpectra/TofData"], file["PeakData/PeakData"]
        check_layout(spectra, (7, 5, 1, 86272), "<f4", (1, 1, 1, 86272), [1])
        check_layout(peaks, (7, 5, 1, 1034), "<f4", (1, 1, 1, 1034), [1])
        if file.userblock_size != 512:
            raise ValueError("Expected a user block")
        spectra, peaks = spectra[:], peaks[:]
    # Two of the 35 positions were never written.
    if np.argwhere(~spectra.any(axis=(2, 3))).tolist() != [[6, 3], [6, 4]]:
        raise ValueError("Unexpected empty spectra")
    found = []
    for name, data, points in [("/FullSpectra/TofData", spectra, [(27906, 0), (27906, 3)]),
                               ("/PeakData/PeakData", peaks, [(124, 0), (142, 1)])]:
        axes = [dict(id=f"axis{i}", length=n, coordinateType="index") for i, n in enumerate(data.shape)]
        for x, buffer in points:
            found.append(region(name, axes, ["axis3", "axis0"], x, 2, data[2:7, buffer, 0, x:x+3], axis1=buffer, axis2=0))
    return ["h5py"], found


def ridge(path):
    import netCDF4
    from scipy.io import netcdf_file
    with netcdf_file(str(path), mmap=False) as file:
        x, y, z = (np.array(file.variables[k].data) for k in "xyz")
        if any("units" in file.variables[k]._attributes for k in "xyz"):
            raise ValueError("Expected a grid without units")
    with netCDF4.Dataset(path) as file:
        file.set_auto_mask(False)
        np.testing.assert_array_equal(file["z"][:], z)
    z = z.astype(np.float32)
    expect(z, (1178, 1032), "float32", -4498.29248046875, -1935.3311767578125, 259012)
    steps = []
    for values in (x, y):
        steps.append(float((values[-1] - values[0]) / (len(values) - 1)))
        np.testing.assert_allclose(values, values[0] + steps[-1]*np.arange(len(values)), rtol=0, atol=1e-11)
    axes = [dict(id="x", length=1032), dict(id="y", length=1178)]
    edge = int(np.flatnonzero(np.isfinite(z[589]))[0])
    found = []
    for left, top, w, h in [(516, 589, 1, 1), (589, 516, 1, 1), (516, 589, 5, 3), (edge - 2, 589, 5, 1)]:
        part = z[top:top+h, left:left+w]
        found.append(dict(region("z", axes, ["x", "y"], left, top, part),
                          pixelToWorld=[steps[0], 0, float(x[0]), 0, steps[1], float(y[0])],
                          pixelRegistration="pixel-is-point", noData=None, validMask=np.isfinite(part).ravel().tolist()))
    return ["scipy", "netCDF4"], found


METHODS = {
    "gsf": {"snom-633nm.gsf": snom, "snom-730nm.gsf": snom, "gold-hrtem-crop.gsf": gold_crop},
    "opdx": {"stylus-line.opdx": stylus, "vsi-damage.opdx": damage},
    "dm3": gold, "jpk": jpk, "lsm": lambda_stack,
    "tiff": {"tubulin.tif": tubulin, "j_petal_3.tif": petal, "j_petal_13.tif": petal}, "bcrf": triboscan, "sdf": gwyddion_sdf,
    "plux": sensofar, "nid": nanosurf, "x3p": profile, "fits": titan, "mla-xpoints": granite,
    "ome-tiff": companion, "bcf": film, "tofwerk": aerosol, "netcdf-classic": ridge,
}


def reference(path, family, domain):
    method = METHODS[family]
    packages, regions = (method[path.name] if isinstance(method, dict) else method)(path)
    for item in regions:
        if item["dataset"] is None:
            del item["dataset"]
        if "values" in item:
            item["values"] = [None if v != v else v for v in item["values"]]
    item = dict(operation="second_sources.py", result="success")
    digests = list(dict.fromkeys(r["sha256"] for r in regions if "sha256" in r))
    checks = [dict(implementation=packages[0], version=version(packages[0]), **item,
                   **({"canonicalOutputSha256": d} if d else {})) for d in digests or [None]]
    checks += [dict(implementation=p, version=version(p), **item) for p in packages[1:]]
    return dict(evidence=checks[0], checks=checks, regions=regions)
