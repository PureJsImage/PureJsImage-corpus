# Documents, camera files and matching pictures

Start with one local stream. This checks a 16 by 256 RGB picture whose first column starts at x = 1.

```sh
npm run corpus -- inspect ordinary/htj2k/rev53-x1
npm run corpus -- sync --case ordinary/htj2k/rev53-x1 --offline
npm run corpus -- verify --case ordinary/htj2k/rev53-x1 --offline
```

The bytes appear in `.cache/materialized/ordinary/htj2k/rev53-x1/`.
For the full sets, sync `reader-originals` and `painting-matches` separately.
Both include external files. Check the [license notes](../ASSET-LICENSING.md#reader-originals)
before redistributing them.

## What to compare

| Set | Files | Independent checks |
| --- | ---: | --- |
| [PSD and PSB](../catalog/cases/document) | 15 PSD, 3 PSB | ImageMagick 7.1.2-18 measured size and image count. Photoshop layer records include group markers. The largest count is 31. |
| [PDF](../catalog/cases/document) | 13 | Poppler 26.01.0 counted pages, rotations and image rows. The USGS scans include CCITT and JPEG. Two Internet Archive books use JPEG 2000 and JBIG2. Three JOSS papers include repeated images and soft masks. |
| [JBIG2](../catalog/cases/document) | 8 | Poppler measured the masks in the books. Each stream starts at its case offset and spans exactly the asset byte count. |
| [HTJ2K](../expectations/pictures) | 14 | OpenJPEG 2.5.4 and OpenJPH 0.33.0 read the same bytes. Eight reversible streams have exact references. |
| [OpenEXR](../catalog/cases/scientific) | 16 | ImageMagick measured the data size. The first header gives the display window, channel types, sampling and compression. Cases include tiles, deep samples and multiple parts. |
| [DNG](../catalog/cases/scientific) | 17 | tifffile 2026.12.12 and imagecodecs 2026.11.11 read each sensor plane. Inputs use IFD 0. Merged results use the first SubIFD under a preview. |
| [Van Gogh reproductions](../catalog/collections/painting-matches.json) | 63 | Pillow and imagecodecs measured JPEG samples. They can share libjpeg-turbo, so these cases claim a single oracle. |

The document cases check structure. They make no claim about rendered pages or composited layers.
Check Photoshop resource 1057 before using a merged picture. Its flag is false in
`adjustment-fillers`, `blend-and-clipping` and `layer-name-emoji`. Some editors omit the flag.

For PDFs use `pdfinfo -f 1 -l N` with the page count in place of N, then `pdfimages -list`.
Count repeated uses, masks and soft masks as separate rows. The invisible text count covers
Flate streams with a text object and rendering mode 3. It does not measure OCR quality.
For a JBIG2 mask, look up the image's Mask reference. Poppler lists the image object number.
The case records the mask object number. Each byte range is an embedded stream without a file header
or external globals. Part II page 77 has two dictionaries and no text region.

For DNG, hash the mosaic in row order as little-endian unsigned 16-bit words. Keep the entire plane,
including pixels outside the active area. Preserve values above white. Six merged files have them.
The cameras report angler, Nexus 5, Pixel XL and sailfish. The files cover both RGGB and BGGR,
uncompressed strips and tiles with lossless JPEG. A `same-burst` link joins a first exposure to a merged result.
The rapids input had a GPS tag and was excluded.

## When the readers disagree

- The OpenHTJ2K JPH file contains the corresponding JHC stream at offset 85.
  Six imagecodecs samples have a .jph extension but start directly with a codestream.
- Both tall streams with x origin 1 have 16 columns. The SIZ bounds give 17 minus 1.
  ImageMagick reports 15, while both JPEG 2000 decoders return 16.
- Check individual highlights in the four lossy balloon images. OpenJPEG returned 255 where
  OpenJPH returned 0 for 90 component samples in Grok, 441 in OpenJPH and 758 in each
  OpenHTJ2K file. Three of those comparisons pass the grid and mean limits alone.
  The stored results flag all four differences. No tolerance was raised.
- For EXR, compare ImageMagick's size to the data window. In t09 the two windows are disjoint.
  In t13 they share one pixel. In t15 the pixel aspect ratio is 1.5.

After syncing both sets, replay the ordinary picture records with the [oracle environment](../oracles/environment.txt).

```sh
.cache/oracles/bin/python -I oracles/pictures.py --case htj2k --case van-gogh
```

## Painting matches

Use `same-work` for a positive pair and `similar-work` for a deliberately difficult negative pair.
The group code is the first four characters of the filename. Each group contains reproductions
of one painting, with different framing, color, resolution or JPEG encoding. The groups were
checked against Commons categories and reviewed side by side. A shared painting does not prove
that one file was made from another. All are under 3,000,000 bytes.

| Groups | How to distinguish them |
| --- | --- |
| g034, g035, g036 | Three versions of the bedroom in Arles, in Amsterdam, Chicago and Paris. Keep the versions separate. |
| g038, g039 | A flowering branch in a glass, without and with a book. |
| g125, g126 | Falling Autumn Leaves, two paintings cataloged as F486 and F487. |
| g094 | The same cypresses in a frame and cropped to the canvas. |

## Gaps

No verified Krita or Affinity file, encrypted PDF that opens without a password, medical HTJ2K
study, standalone JBIG2 file or JBIG2 global dictionary is included. The DNGs come from one
mobile photography project. There are no interchangeable-lens camera samples. Automated downloads from the
raw.pixls.us file routes are disallowed. The reviewed arXiv pages had nonexclusive or noncommercial
terms. The papers here come directly from the journal. See the [license review](../ASSET-LICENSING.md#reader-originals)
for exclusions from code and data repositories.
