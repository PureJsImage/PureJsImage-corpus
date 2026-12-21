# Check file discovery, previews and native values

The [offline cases](../catalog/collections/inspection-smoke.json) work from
this checkout alone. To check the inspection CLI, use the linked PureJsImage
change or its unpacked npm archive. A version string alone cannot identify
an unreleased build. Use the commits in the review and keep the generated
reports in `.cache`. The [measurement workflow](../.github/workflows/measurements.yml)
checks out the exact companion commit. Normal corpus checks work without
a sibling library.

## Offline comparison

Start with Node 26, Python 3.12 and the existing [Python pins](../oracles/environment.txt).
Install the tools once. The first three corpus commands below can also run
without the library.

```sh
npm ci
python3.12 -m venv .cache/oracles
.cache/oracles/bin/python -m pip install --no-deps -r oracles/environment.txt
.cache/oracles/bin/python -m pip check
npm run check
npm run corpus -- sync --collection inspection-smoke --offline
npm run corpus -- verify --collection inspection-smoke --offline
(cd ../PureJsImage && npm ci && npm run build)
npm run report:purejsimage -- --library ../PureJsImage --collection inspection-smoke --offline --output .cache/inspection-smoke
.cache/oracles/bin/python -B oracles/check_inspection.py --cli ../PureJsImage/dist/analysis/measurements/cli.js
```

The [recipe](../oracles/check_inspection.py) verifies the 17 original hashes
(10,343 bytes in 12 cases) before making a temporary folder. It renames GSF
to JPEG and FITS to raw, removes the suffix from a TIFF, pairs and unpairs
a PNG with its world file, and tests ENVI with zero, one, two and a wrong
payload. Other controls distinguish ordinary, OME and geographic TIFF,
two Zarr layouts, a candidate HGT name and invalid TIFF and PNG files.

The [expected groups](../expectations/purejsimage/inspection.json) describe
this downstream API. The original numerical case records supply the samples.
Check all 16 groups and their members, roles, refusals, dimensions and
operations. Verify the nine thumbnails and contact sheet cells, recompute the
world-file corner from its pixel center and compare seven NumPy arrays. The
signed surface uses a fixed grayscale range from −3 to 42. Its value at
(1, 1) remains −2.25 m. A second run reused ten inspections and nine thumbnails
with the same output bytes. The incomplete and damaged inputs remain visible.

## Optional photo

```sh
npm run corpus -- sync --collection inspection-photo
npm run corpus -- verify --collection inspection-photo --offline
.cache/oracles/bin/python -B oracles/check_inspection.py --cli ../PureJsImage/dist/analysis/measurements/cli.js --photo
```

This adds one existing 352,727-byte download. The
[orientation examples](https://github.com/recurser/exif-orientation-examples/blob/219294e144531b0c01247913cb58b6f5531b5081/README.markdown)
credit [Pierre Bouillot](https://unsplash.com/photos/v15iOM6pWgI).
The recipe gives the JPEG a TIFF suffix. It checks the stored 1200 × 1800
dimensions, EXIF 6 and the displayed 1800 × 1200 orientation. Compare the
decoded 300 × 200 preview with Pillow's EXIF transpose and Lanczos resize.
The mean absolute 8-bit channel error was 1.127 and the 99th percentile
was 7. Allow at most 2 and 12 respectively for decoder and filter differences.

## Independent measurements

Sync only the collections you want to check. The eight new cases below use
86,177,624 download bytes and 102,842,681 materialized bytes. The
[Velox checks](ORACLES.md#velox-image-coordinates) and
[original demo files](ORACLES.md#original-demo-files) have separate budgets.
Use private local storage for instrument headers, location data and reports.
All new source files remain external.

```sh
for name in inspection-acquisitions velox-coordinates real-scientific-demos; do
  npm run corpus -- sync --collection "$name" || exit 1
  npm run corpus -- verify --collection "$name" --offline || exit 1
  .cache/oracles/bin/python -B oracles/regions.py --collection "$name" || exit 1
  npm run report:purejsimage -- --library ../PureJsImage --collection "$name" --offline --jobs 2 --output ".cache/inspect-$name" || exit 1
done
```

The [reference code](../oracles/inspection_variants.py) reads these bytes
independently. Coordinates are zero-based. The cases pin the selected regions,
versions, source and member hashes, attribution, privacy and permissions.
The Zenodo records license these data under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

| Risk | Evidence and decision |
| --- | --- |
| Padded microscopy data | [Thabault et al.](https://zenodo.org/records/20758452) identify mouse tissue. Use h5py to compare the active IMS image (1484 × 1491) inside 1536 × 2048 storage. Check a chunk boundary and the last pixels of this level and both smaller levels (742 × 745 and 371 × 372). One time, channel and Z plane. |
| Two images of equal size | In [Messmer and Groos](https://zenodo.org/records/7692542), Pillow reads 11 FLIR segments. The FFF 101 directory points to little-endian detector codes. (414, 151) gives 2811 and (151, 414) gives 2873. Both images are 640 × 512. No temperature conversion. The ZIP digest covers one local record only. Keep the GPS data private. |
| Unlabeled row direction | [Rankl](https://zenodo.org/records/60434) supplies two different MI scans and their previews. Scale the signed 32-bit grid and 16-bit capacitance sample by their individual ranges. After subtracting a Gaussian blur with sigma 8, only bottom-up order correlates above 0.999 with both author previews. SurfaceTopography 1.31 rejects the missing `xLength`. An exploratory copy with added geometry cannot establish a physical pitch. Keep lateral axes in pixels. |
| Event wrap and display scaling | In [Wetzker](https://zenodo.org/records/7656540), decode [PicoHarp T3](https://github.com/PicoQuant/PicoQuant-Time-Tagged-File-Format-Demos/blob/master/doc/apx_tttrrecords.html) events line by line. The 512 × 512 frame has 81 ticks per pixel and 324 clock overflows. Check intensity (274 at 144, 81) and delay bin 10. The published TIFF correlates at 0.999526 but sums to 17,322,556 versus 13,993,988 detected events. Use it only for orientation. Opening this PTU takes 55,991,588 bytes across 56 reads. The inspector’s 64 MiB metadata allowance covers it. `purejsimage extract 2a_FLIM_single_image.ptu --dataset 0 --point 144,81` reads 238,516 more bytes and returns 274. |
| Radar masks and offsets | For [NOAA KDMX](https://registry.opendata.aws/noaa-nexrad/) at 00:03:03 UTC on 21 May 2024, read the [message 31 tables](https://www.roc.noaa.gov/public-documents/icds/2620002W.pdf). Check the 52-byte version 3 volume block, the first 720 rays of reflectivity and zero masks. Gate 46 at ray 118 gives code 114 at 13,625 m and 193.23028564453125°. |
| Opposite grid order | Check big-endian HGT and GTX nodes, masks and coordinates with NumPy and rasterio. [S03E037](../catalog/sources/srtmgl1-s03e037.json) starts in the north. The ESA mirror has a different ZIP size from the NASA catalog. Only the mirror is pinned. [EGM96](../catalog/sources/osgeo-egm96-b6593c9.json) starts in the south. The OSGeo download and pinned Git bytes agree. Count this public-domain model separately from acquisitions. |

## Coverage review

Compared with `54e2e380`, the [generated coverage](../generated/coverage.md)
changes as follows. Count unique assets by SHA-256 across the whole catalog.

| Measure | Before | After |
| --- | ---: | ---: |
| Cases / numerical cases | 736 / 658 | 745 / 667 |
| All families / numerical families | 190 / 172 | 190 / 172 |
| Families with one / at most two numerical cases | 57 / 112 | 50 / 111 |
| Regions / series | 1012 / 71 | 1047 / 73 |
| External member objects / bytes | 935 / 14,437,767,221 | 947 / 14,801,168,810 |
| External downloads / bytes | 901 / 13,802,879,638 | 913 / 13,965,404,039 |
| In Git objects / bytes | 155 / 2,965,063 | 155 / 2,965,063 |

The nine new primary hashes represent one Ti Velox stack, seven additional
acquisitions in six families and the EGM96 model. Three author images supply
independent evidence. Six corrected Velox cases reuse their original bytes.
MI went from one numerical case to three. FLIR, IMS, PTU, NEXRAD Level II,
SRTM HGT and GTX each went from one to two.

### Other candidates

The review prioritized a plausible wrong answer over a clean refusal.
It began with the [Velox axis discrepancy](ORACLES.md#velox-image-coordinates)
and existing demonstration inputs. FITS and GeoTIFF already had 21 numerical
cases each and NCEM EMD had 11. Recheck those, including the Eagle mosaic,
and prioritize the IMS padding and thermal selection risks for new data.

1. **Page and channel order.** Requests to the OME sample index, Micro-Manager
   1.4.22, ScanImage and the OpenSlide Aperio examples timed out. The pinned
   ScanImageTiffIO input was already present. No slide cleared a new rights and
   privacy review. For IMS we skipped [unclear material](https://zenodo.org/records/17257407)
   and [human tissue](https://zenodo.org/records/4632320).
2. **Sparse spectra.** The [MLA archive](https://doi.org/10.14278/rodare.4896)
   lists 724 members. The 6,200,480-byte GXMAP selection matched the existing
   X-Ray sample 3 by SHA-256 (`32bd4ed3…`). Other xpoints members each required
   at least 2,005,819,440 bytes. No second acquisition counted.
3. **Time order.** [LSM_2.ptu](https://zenodo.org/records/19661778) has 152
   frame markers and a different header version. The [compressed SDT](https://zenodo.org/records/7542467)
   page expands to 134,217,728 bytes in a different measurement mode.
   Skip both profiles. A third MI image agreed on orientation but added no new layout.
4. **Grid interpretation.** [The NOAA monthly archive](https://downloads.psl.noaa.gov/Datasets/ncep.reanalysis.derived/surface/air.mon.ltm.nc)
   contains HDF5 despite the `.nc` suffix. It cannot test classic NetCDF-CF
   layout. A legacy Mars sol 00003 link returned HTML instead of PDS4 data.
   The world-file comparison uses a generated map. A second real acquisition
   with a rotated world file remains open.

### Replay a populated cache

```sh
npm run check:measurements -- --library ../PureJsImage --full
npm run check:measurements -- --library ../PureJsImage --full --registered
npm run report:purejsimage -- --library ../PureJsImage --offline --jobs 2 --allow-failures --output .cache/inspect-all
```

The full local comparison passed 744 cases. The 56-byte GDAL
`geo/gsc/gsc-fakegsc-gsc` sample still has no reader, as in the
[earlier report](../expectations/purejsimage/c155168.json).
There were no mismatches, timeouts, crashes or unavailable inputs.
The replay used [PureJsImage 949fb9f8](https://github.com/PureJsImage/PureJsImage/commit/949fb9f8ad3865e0b9560035482bc1ce932d6553).
The [browser comparison](measurement-checks.md) pins the subsequent
checklist update. The two builds have the same compiled digest and
byte-for-byte identical npm archives. The offline smoke checks and
published package baselines remain independent.
