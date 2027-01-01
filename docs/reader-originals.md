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
| [PSD and PSB](../catalog/cases/document) | 22 PSD, 3 PSB | ImageMagick 7.1.2-18 measured size and image count. Photoshop layer records include group markers. The largest count is 31. |
| [PDF](../catalog/cases/document) | 26 external | Poppler 26.01.0 counted pages, rotations and image rows. The USGS scans include CCITT and JPEG. Two Internet Archive books use JPEG 2000 and JBIG2. Three JOSS papers include repeated images and soft masks. |
| [JBIG2 masks](../catalog/cases/document) | 8 | Poppler measured the masks in the books. Each stream starts at its case offset and spans exactly the asset byte count. |
| [JBIG2 files](../catalog/cases/document) | 117 | The expected pixels come from the bitmap that was encoded. Poppler gives the same pixels for 97. |
| [HTJ2K](../expectations/pictures) | 14 | OpenJPEG 2.5.4 and OpenJPH 0.33.0 read the same bytes. Eight reversible streams have exact references. |
| [OpenEXR](../catalog/cases/scientific) | 16 | ImageMagick measured the data size. The first header gives the display window, channel types, sampling and compression. Cases include tiles, deep samples and multiple parts. |
| [DNG](../catalog/cases/scientific) | 29 | tifffile 2026.12.12 and imagecodecs 2026.11.11 read each sensor plane. Inputs use IFD 0. Merged results use the first SubIFD under a preview. |
| [Look-alike pairs](../catalog/collections/look-alikes.json) | 32 | Pillow and imagecodecs for JPEG, tifffile and Pillow for TIFF, Pillow and libpng for PNG. |
| [Van Gogh reproductions](../catalog/collections/painting-matches.json) | 63 | Pillow and imagecodecs measured JPEG samples. They can share libjpeg-turbo, so these cases claim a single oracle. |

The document cases check structure. They make no claim about rendered pages or composited layers.
Check Photoshop resource 1057 before using a merged picture. Its flag is false in
`adjustment-fillers`, `blend-and-clipping` and `layer-name-emoji`. Some editors omit the flag.

Thirteen more PDF files are in Git. [Published papers and reports](documents.md) describes them.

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

## Standalone JBIG2 files

The [SerenityOS files](../catalog/sources/serenity.json) encode one 399 by 400 drawing in 117 ways.
Each case points to `ordinary/bmp/serenity-jbig2-reference`. Its `rawSha256` covers packed rows of
50 bytes, most significant bit first, with 1 for black.

To compare with Poppler, the global segments and the page segments were placed in a one page PDF.
Poppler 26.01.0 gave other pixels or an error for 20 files. These use skipped halftone cells,
refinement with typical prediction, reused coding contexts, some Huffman tables, or other ways of
combining regions. Those 20 cases have one reference.

## Look-alike pairs

Sync the `look-alikes` set. Each pair is two different pictures or shots that look alike. A matcher
should not call them the same. The two cases of a pair are linked with `similar-work`. The IDs end in
the pair number and `a` or `b`. DNG pairs are under `scientific/dng`.

| Pair | What it holds |
| --- | --- |
| 01 to 04 | Monet paintings of one subject in different light |
| 05 | Two impressions of one woodblock print. This is the hardest pair. A user may count it as one picture. |
| 06 | Two Greek fish plates |
| 07 to 11 | Two versions or copies of a painting |
| 12 and 13 | Two camera shots of one object or site |
| 14 | Two frames of one burst. The first is `scientific/dng/dusk-input`. |
| 15 | Two editions of one USGS map |
| 16 | Two table pages of the FIPS 81 scan, rendered with Poppler 26.01.0. The recipes are in `recipes/independent`. |

The museum and Wikimedia JPEG files are renditions made by their servers. A server can make new
bytes later. The download then fails the checksum.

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

No verified Krita or Affinity file, medical HTJ2K study or large HTJ2K picture is included. There is no DNG with lossy JPEG, linear RGB data or a DNG made by Adobe's converter. The
files with those features held GPS tags or a person's name. The new PSD files with no merged picture were
also left out because of their license. Automated downloads from the raw.pixls.us file routes are
disallowed. The CC0 camera files come from a GitHub mirror that records their raw.pixls.us addresses.
See the [license review](../ASSET-LICENSING.md#reader-originals) for the files that were left out.
