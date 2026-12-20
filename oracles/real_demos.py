"""Checks for the pinned originals used in the scientific demos. Run via regions.py."""
import hashlib
from importlib.metadata import version
import struct

import numpy as np

from instrument_maps import series, xy_selection
from microanalysis import axis, edax_map, region


def digest_region(dataset, axes, selection, values):
    """Use the corpus's big-endian scalar layout, independent of file byte order."""
    if values.shape != (selection["height"], selection["width"]):
        raise ValueError("Unexpected measurement shape")
    data = values.astype(values.dtype.newbyteorder(">"), copy=False)
    return dict(dataset=dataset, axes=axes, sampleType=values.dtype.name, selection=selection,
                sha256=hashlib.sha256(data.tobytes(order="C")).hexdigest())


def image_regions(dataset, image, axes, points):
    height, width = image.shape
    regions = [region(dataset, axes, ["x", "y"], x, y, image[y:y+1, x:x+1]) for x, y in points]
    regions.append(digest_region(dataset, axes, xy_selection(0, 0, width, height), image))
    return regions


def hela(path):
    from registered_inputs import gsf
    image, axes = gsf(path)
    if (image.shape != (300, 300) or not np.isfinite(image).all()
            or any(a["unit"] != "m" for a in axes)):
        raise ValueError("Expected the complete HeLa surface")
    with path.open("rb") as stream:
        if b"ZUnits=m" not in stream.read(324).splitlines():
            raise ValueError("Unexpected height unit")
    return image_regions("surface", image, axes, [(144, 81), (81, 144)])


def stardist(path):
    import tifffile
    with tifffile.TiffFile(path) as tiff:
        page, = tiff.pages
        if (tiff.byteorder != ">" or page.compression != 1 or page.shape != (1024, 1024)
                or page.samplesperpixel != 1):
            raise ValueError("Expected one uncompressed ImageJ plane")
        image = page.asarray()
        if path.name == "labels.tif":
            if (page.photometric != 3 or image.dtype != np.uint8
                    or np.count_nonzero(image) != 96218 or np.count_nonzero(image == 14) != 525):
                raise ValueError("Unexpected palette indices or foreground count")
            np.testing.assert_array_equal(np.unique(image), np.arange(210))
            axes = [dict(id=k, length=1024, coordinateType="index") for k in "xy"]
        else:
            unit = tiff.imagej_metadata["unit"]
            if (path.name != "signal.tif" or page.photometric != 1 or image.dtype != np.uint16
                    or image.min() != 0 or image.max() != 8023 or unit != "µm"):
                raise ValueError("Unexpected ImageJ intensity plane")
            axes = []
            for name in "XY":
                numerator, denominator = page.tags[name+"Resolution"].value
                # Check the numerical pitch. The TIFF stores an escaped ImageJ unit.
                axes.append(dict(id=name.lower(), length=1024, origin=0,
                                 coordinateType="linear", step=denominator/numerator))
        # The two entry points use the same native grid. Check the seam and a label edge.
        return image_regions("series-0", image, axes, [(208, 208), (192, 208), (193, 208)])


def alloy(path):
    spc = path.with_suffix(".spc")
    cube, axes = edax_map(path, spc, None)
    data = spc.read_bytes()
    start, count = struct.unpack_from("<IH", data, 28)
    if (cube.shape != (200, 256, 1100) or cube.dtype != np.uint8
            or (start, count) != (3840, 1100) or axes[0] != axis("energy", count, .01, "keV")
            or struct.unpack_from("<f", data)[0] != np.float32(.70)):
        raise ValueError("Expected the calibrated Figure 10 pair")
    stored = np.frombuffer(data, "<u4", count, start)
    np.testing.assert_array_equal(cube.sum(axis=(0, 1), dtype=np.uint64), stored)
    if stored.sum() != 6944974:
        raise ValueError("Unexpected Figure 10 count total")
    for a in axes[1:]:
        a["coordinateType"] = "index"
    crop = cube[64:128, 184:248, :]
    np.testing.assert_array_equal([crop.sum(), crop[7, 9].sum(), crop[9, 7].sum()],
                                  [566976, 158, 174])
    regions = [digest_region("spectrum", axes[:1], series("energy", 0, count), stored[None]),
               region("map", axes, ["energy", "x"], 207, 193, cube[71, 193:196, 207:228], y=71),
               region("map", axes, ["x", "y"], 191, 73, cube[73:76, 191:196, 212], energy=212)]
    for lo, hi, total in [(140, 160, 51974), (207, 228, 162327), (435, 465, 27051), (530, 550, 23325)]:
        plane = crop[:, :, lo:hi].sum(axis=2, dtype=np.float64)
        if plane.sum() != total:
            raise ValueError("Unexpected detector crop count")
        # The reduction uses inclusive centers. Put each limit between two channels.
        reduced = digest_region("map", axes[1:], xy_selection(184, 64, 64, 64), plane)
        reduced["reduction"] = {"spectralAxis": "energy", "from": (lo-.5)/100,
                                "to": (hi-.5)/100, "reduction": "sum"}
        regions.append(reduced)
    return regions


def apollo(path):
    from bcf_measurements import occupancy
    from rsciio.bruker._api import BCF_reader
    reader = BCF_reader(str(path))
    header = reader.header
    if reader.available_indexes != [0] or header.mapping_count != 1:
        raise ValueError("Expected one Bruker spectrum image")
    image, = header.image.images
    image = np.asarray(image["data"])
    spectrum = header.spectra_data[0]
    stored = spectrum.data
    payload = reader.get_file("EDSDatabase/SpectrumData0").get_as_BytesIO_string()
    if (image.shape != (464, 452) or image.dtype != np.uint16 or len(header.spectra_data) != 1
            or stored.shape != (2048,) or stored.dtype.kind != "u" or stored.sum() != 126948
            or occupancy(payload.getbuffer(), image.shape) != (464, 114485)):
        raise ValueError("Unexpected lunar image, stored counts or map coverage")
    # Test only the image and recorded aggregate. Never fill missing spectra.
    axes = [dict(id=k, length=n, coordinateType="index") for k, n in zip("xy", image.shape[::-1])]
    regions = image_regions("image/0", image, axes, [(81, 144), (144, 81)])
    energy = axis("energy", len(stored), spectrum.scale, "keV", spectrum.offset)
    regions.append(digest_region("SpectrumData0", [energy], series("energy", 0, len(stored)),
                                 stored.astype(np.uint32)[None]))
    return regions


def eagle(path):
    from astropy.io import fits
    with fits.open(path, do_not_scale_image_data=True) as hdus:
        primary, table = hdus
        header = primary.header
        if (header["INSTRUME"] != "WFPC2" or header["FILTNAM1"] != "F656N"
                or primary.data.shape != (1600, 1600) or primary.data.dtype != ">f4"
                or header.get("BSCALE", 1) != 1 or header.get("BZERO", 0) != 0
                or table.header["XTENSION"] != "TABLE"):
            raise ValueError("Expected an F656N mosaic followed by an ASCII table")
        axes = [dict(id=k, length=1600, coordinateType="index") for k in "xy"]
        return image_regions("hdu-0", primary.data, axes, [(871, 728), (728, 871)])


def reference(path, family, domain):
    if domain != "scientific":
        raise ValueError("Expected a scientific demo acquisition")
    package, method = {"gsf": ("numpy", hela), "tiff": ("tifffile", stardist),
                       "edax": ("numpy", alloy), "bcf": ("rosettasciio", apollo),
                       "fits": ("astropy", eagle)}[family]
    regions = method(path)
    evidence = [dict(implementation=package, version=version(package), operation="real_demos.py",
                     result="success", canonicalOutputSha256=r["sha256"])
                for r in regions if "sha256" in r]
    return dict(regions=regions, evidence=evidence[0], checks=evidence)
