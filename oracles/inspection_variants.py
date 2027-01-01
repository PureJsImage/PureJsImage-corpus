"""Cross-check stored arrays, row conventions, support files and calibrated axes."""
import bz2
import re
import struct
from importlib.metadata import version

import numpy as np

from microanalysis import region
from selection import samples


def flir(path):
    from PIL import Image

    with Image.open(path) as jpeg:
        if jpeg.size != (640, 512):
            raise ValueError("Unexpected camera preview")
        chunks = [b for kind, b in jpeg.applist if kind == "APP1" and b.startswith(b"FLIR")]
    if len(chunks) != 11 or any(b[6:8] != bytes([i, 10]) for i, b in enumerate(chunks)):
        raise ValueError("Unexpected FLIR segment numbering")
    fff = b"".join(b[8:] for b in chunks)
    if (struct.unpack_from(">3I", fff, 20) != (101, 64, 14) or
            struct.unpack_from(">HHIIII", fff, 64) != (1, 2, 100, 1, 512, 655392) or
            struct.unpack_from("<HHH", fff, 512) != (2, 640, 512)):
        raise ValueError("Unexpected FFF directory or thermal array")
    plane = np.frombuffer(fff, dtype="<u2", count=640*512, offset=544).reshape(512, 640)
    return [samples(plane, ["y", "x"], dataset="thermal", origin=p)
            for p in [(414, 151), (151, 414), (635, 509)]]


def imaris(path):
    import h5py

    regions = []
    with h5py.File(path, "r") as h:
        levels = h["DataSet"]
        key = "TimePoint 0/Channel 0"
        if len(levels) != 3:
            raise ValueError("Changed IMS level count")
        for i, size in enumerate([(1484, 1491), (742, 745), (371, 372)]):
            channel = levels[f"ResolutionLevel {i}/{key}"]
            w, hgt, z = (int(b"".join(channel.attrs["ImageSize"+a])) for a in "XYZ")
            data = channel["Data"]
            if ((w, hgt) != size or z != 1 or data.chunks is None or data.dtype != np.uint16
                    or data.shape[0] != 1 or data.shape[1] <= hgt or data.shape[2] <= w):
                raise ValueError("Expected padded IMS chunks")
            for x, y in ([(510, 1023)] if i == 0 else []) + [(w-5, hgt-3)]:
                r = samples(data[:, y:y+3, x:x+5], ["z", "y", "x"], dataset=key)
                # Scientific descriptors describe the base level. The request
                # and output values are in the selected level's coordinates.
                for a, n in zip(r["axes"], [1484, 1491, 1], strict=True):
                    a.update(length=n, coordinateType="index")
                r["selection"].update(x=x, y=y, resolutionLevel=i)
                regions.append(r)
    return regions


def mi(path):
    from PIL import Image
    from scipy.ndimage import gaussian_filter

    raw = path.read_bytes()
    header, data = raw.split(b"data          BINARY", 1)
    encoding, payload = data.split(b"\n", 1)
    dtype = {b"": "<i2", b"_32": "<i4"}[encoding]
    if (re.findall(br"[xy]Pixels +(\d+)", header) != [b"256", b"256"]
            or re.search(br"xLength|yLength|scanUp", header)
            or header.split(b"bufferLabel", 1)[1].split()[0] != b"Topography"
            or re.search(br"bufferUnit +(\S+)", header)[1] != b"um"):
        raise ValueError("Expected compact MI height data")
    planes = np.frombuffer(payload, dtype=dtype).reshape(header.count(b"bufferLabel"), 256, 256)
    scale = float(re.search(br"bufferRange +(\S+)", header)[1])/2**(planes.itemsize*8-1)
    data = planes[0].astype(np.float64) * scale

    # Only compare orientation. The publisher applied its own display range.
    def highpass(a):
        return (a - gaussian_filter(a, sigma=8)).ravel()

    with Image.open(path.with_suffix(".png")) as image:
        if image.size != (256, 256):
            raise ValueError("Unexpected author preview dimensions")
        ref = highpass(np.asarray(image.convert("L"), dtype=float))
    for y, x in [(1, 1), (-1, 1), (1, -1), (-1, -1)]:
        coefficient = np.corrcoef(ref, highpass(data[::y, ::x]))[0, 1]
        if not np.isfinite(coefficient) or (coefficient > .999) != ((y, x) == (-1, 1)):
            raise ValueError("Ambiguous MI orientation")
    regions = []
    for p in [(144, 81), (81, 144), (0, 253)]:
        r = samples(data[::-1], ["y", "x"], origin=p, dataset="height")
        for a in r["axes"]:
            a.update(coordinateType="index")
        regions.append(r)
    if path.name == "image_7.mi":
        # One raised disk of the grid and the floor to its left and right, without leveling.
        axes = [dict(id=k, length=256, coordinateType="index") for k in "xy"]
        disk, left, right = [region("height", axes, ["x", "y"], x, 156, data[::-1][156:173, x:x+w])
                             for x, w in [(174, 17), (148, 5), (212, 5)]]
        step = np.mean(disk["values"]) - (np.mean(left["values"]) + np.mean(right["values"])) / 2
        if abs(step - 0.14893973153374552) > 1e-12:
            raise ValueError(f"Unexpected step height {step} um")
        regions += [disk, left, right]
    return regions


def radar(path):
    # NOAA 2620002W, Tables XVII-E and XVII-I. The pinned volume contains
    # one metadata record, then six members of 120 radials each.
    gates = np.empty((720, 1832), dtype=np.uint8)
    with path.open("rb") as f:
        header = f.read(24)
        if not header.startswith(b"AR2V0006.") or header[-4:] != b"KDMX":
            raise ValueError("Unexpected radar or archive edition")
        for i in range(7):
            length = abs(struct.unpack(">i", f.read(4))[0])
            if not 0 < length < 1024**2:
                raise ValueError("Unexpected member length")
            decoder = bz2.BZ2Decompressor()
            block = decoder.decompress(f.read(length), max_length=2*1024**2)
            if not decoder.eof or decoder.unused_data:
                raise ValueError("Invalid compressed member")
            if i == 0:
                continue
            offset = 0
            for j in range(120):
                n = 120*(i-1)+j
                size = 12+2*struct.unpack_from(">H", block, offset+12)[0]
                ray = memoryview(block)[offset+28:offset+size]
                vol, _, _, ref = struct.unpack_from(">4I", ray, 32)
                if (block[offset+15] != 31 or len(ray) != struct.unpack_from(">H", ray, 18)[0]
                        or ray[21] != (3 if n == 0 else 2 if n == 719 else 1)
                        or ray[vol:vol+8] != b"RVOL\x004\x03\x00" or ray[ref:ref+4] != b"DREF"
                        or struct.unpack_from(">HhH", ray, ref+8) != (1832, 2125, 250)
                        or struct.unpack_from(">Bff", ray, ref+19) != (8, 2., 66.)):
                    raise ValueError("Unexpected level II ray or gate layout")
                if n == 118 and struct.unpack_from(">f", ray, 12)[0] != 193.23028564453125:
                    raise ValueError("Unexpected ray angle at the first selection")
                gates[n] = np.frombuffer(ray, dtype="u1", offset=ref+28, count=1832)
                offset += size
            if offset != len(block):
                raise ValueError("Unexpected trailing data")
    regions = []
    for p in [(46, 118), (63, 358), (68, 717)]:
        r = samples(gates, ["azimuth", "range"], dataset="sweep/1/REF", origin=p)
        r["axes"][0].update(coordinateType="linear", unit="m", origin=2125, step=250)
        r["axes"][1].update(unit="degree")
        r.update(noData=0, validMask=[v != 0 for v in r["values"]])
        regions.append(r)
    return regions


def photons(path):
    """Decode the single frame as a stream of line histograms using PicoHarp T3 fields."""
    import tifffile

    with path.open("rb") as f:
        header = f.read(4568)

    def tag(name, code="q"):
        if header.count(name+b"\0") != 1:
            raise ValueError("Unclear PTU tag")
        return struct.unpack_from("<"+code, header, header.index(name+b"\0")+40)[0]

    if (header[-48:-38] != b"Header_End" or tag(b"TTResultFormat_TTTRRecType") != 0x10303 or
            tag(b"ImgHdr_PixX") != 512 or tag(b"ImgHdr_PixY") != 512 or
            [tag(b"ImgHdr_"+name) for name in [b"LineStart", b"LineStop", b"Frame"]] != [1, 2, 3]):
        raise ValueError("Unexpected PicoHarp image layout")
    records = np.memmap(path, mode="r", dtype="<u4", offset=len(header))
    if len(records) != tag(b"TTResult_NumberOfRecords"):
        raise ValueError("Unexpected T3 record count")
    special = np.flatnonzero(records >> 28 == 15)
    flags = (records[special] >> 16) & 4095
    np.testing.assert_array_equal(flags[flags != 0], np.r_[np.tile([1, 2], 512), 4])
    clock = (records[special] & 65535) + 65536*np.cumsum(flags == 0)
    np.testing.assert_array_equal(clock[flags == 2]-clock[flags == 1], np.full(512, 512*81))
    # Line markers are separate events. Only delay-zero special events wrap the clock.
    planes = np.zeros((2, 512, 512), dtype=np.uint32)
    maximum = 0
    for row, (start, stop) in enumerate(zip(special[flags == 1], special[flags == 2], strict=True)):
        line = records[start+1:stop]
        hits = (line >> 28) == 1
        if not np.all(hits | (line == 0xf0000000)):
            raise ValueError("Unexpected detector or overflow code")
        ticks = (line & 65535) + 65536*np.cumsum(~hits) - int(records[start] & 65535)
        x = ticks[hits]//81
        delay = (line[hits] >> 16) & 4095
        maximum = max(maximum, int(delay.max()))
        planes[0, row] = np.bincount(x, minlength=512)
        planes[1, row] = np.bincount(x[delay == 10], minlength=512)
    # The author TIFF helps decide orientation. It has different intensities.
    preview = tifffile.imread(path.with_name("2b_FLIM_single_image_intensity.tif"))
    if (maximum != 272 or planes[0].sum() != 13993988 or preview.sum() != 17322556
            or not np.corrcoef(planes[0].ravel(), preview.ravel())[0, 1] > .999):
        raise ValueError("PTU event or image orientation mismatch")
    regions = []
    for plane, dataset in zip(planes, ["intensity", "decay"], strict=True):
        for p in [(144, 81), (81, 144), (469, 21)]:
            r = samples(plane, ["y", "x"], dataset=dataset, origin=p)
            for axis in r["axes"]:
                axis.update(coordinateType="linear", unit="µm", origin=0, step=tag(b"ImgHdr_PixResol", "d"))
            if dataset == "decay":
                r["axes"].append(dict(id="delay", length=273, coordinateType="linear", unit="ns",
                                      origin=0, step=tag(b"MeasDesc_Resolution", "d")*1e9))
                r["selection"]["fixedIndices"].append(dict(axisId="delay", index=10))
            regions.append(r)
    return regions


def terrain(path):
    import rasterio
    from rasterio.windows import Window

    if path.name == "S03E037.hgt":
        w = h = 3601
        transform = [1/3600, 0., 37., 0., -1/3600, -2.]
        raw = np.memmap(path, mode="r", dtype=">i2", shape=(h, w))
    else:
        with path.open("rb") as f:
            y0, x0, dy, dx, h, w = struct.unpack(">4dii", f.read(40))
        if (h, w, x0, y0, dx, dy) != (721, 1440, -180., -90., .25, .25):
            raise ValueError("Unexpected EGM96 grid")
        transform = [dx, 0., x0, 0., -dy, y0+(h-1)*dy]
        raw = np.memmap(path, mode="r", dtype=">f4", offset=40, shape=(h, w))[::-1]
    regions = []
    with rasterio.open(path) as ds:
        if (ds.shape != (h, w) or ds.crs.to_epsg() != 4326 or ds.count != 1
                or ds.transform.a != transform[0] or ds.transform.e != transform[4]):
            raise ValueError("Inconsistent terrain grid")
        for x, y in [(0, 0), (978, 354), (w-5, h-3)]:
            window = Window(x, y, 5, 3)
            values = ds.read(1, window=window)
            mask = ds.read_masks(1, window=window) != 0
            np.testing.assert_array_equal(values, raw[y:y+3, x:x+5])
            np.testing.assert_array_equal(mask, values != ds.nodata)
            for u, v in [(x, y), (x+4, y+2)]:
                np.testing.assert_allclose(ds.xy(v, u), [transform[2]+u*transform[0],
                                                        transform[5]+v*transform[4]], rtol=0, atol=1e-12)
            r = samples(values, ["y", "x"])
            r["selection"].update(x=x, y=y)
            for a, n in zip(r["axes"], [w, h], strict=True):
                a.update(length=n)
            r.update(noData=ds.nodata, validMask=mask.ravel().tolist(),
                     pixelToWorld=transform, pixelRegistration="pixel-is-point")
            regions.append(r)
    return regions


def reference(path, family, domain):
    method, packages = {
        ("scientific", "flir"): (flir, ["pillow", "numpy"]),
        ("scientific", "ims"): (imaris, ["h5py"]),
        ("scientific", "ptu"): (photons, ["numpy", "tifffile"]),
        ("scientific", "mi"): (mi, ["numpy", "pillow", "scipy"]),
        ("scientific", "nexrad-level2"): (radar, ["numpy"]),
        ("geo", "srtm-hgt"): (terrain, ["rasterio", "numpy"]),
        ("geo", "gtx"): (terrain, ["rasterio", "numpy"]),
    }[domain, family]
    checks = [dict(implementation=p, version=version(p), result="success",
                   operation="inspection_variants.py") for p in packages]
    return dict(evidence=checks[0], checks=checks, regions=method(path))
