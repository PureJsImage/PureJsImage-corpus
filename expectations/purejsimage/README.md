# PureJsImage expectations

Project-specific results belong here and may use `pass`, `known-unsupported`, `known-failure`,
`crash`, or `timeout`. They do not change generic format validity. No baseline result is committed
until it has been measured against an exact PureJsImage revision.

Run `npm run report:purejsimage` to produce a measured JSON and Markdown report. Runtime reports
record the Git state and fingerprint the exact built `dist/` tree; they are observations, not
accepted baselines. Promote a reviewed result here only when its build identity and expectations
are intentional.

## Full compatibility runs

The [main run](c155168-geo-compatibility.json) and
[PR 98 run](56e42a9-geo-compatibility.json) use the same 682 case revisions.
The [scientific report](../../docs/SCIENTIFIC.md#pinned-compatibility-results)
compares their results and explains the four revisions since the previous run.

The [earlier stage-coordinate run](c155168-stage-coordinates.json), [numerical run](c155168-numerical.json)
and [earlier observation](c155168.json) use the same PureJsImage revision and distribution.
The numerical run added 293 comparisons and corrected the point-grid convention.
The stage-coordinate run repeats the comparison after reviewing the StreamLine stage order
and the StackBuilder slice index. All snapshots preserve every failure. Check the case revision when comparing
them. The [scientific report](../../docs/SCIENTIFIC.md) documents the inputs,
changes and limits. For a new observation, run the harness with
`--output .cache/pinned` and review `.cache/pinned.summary.json`. Expect new
timestamps and runtime measurements.

## Ordinary pictures

The [picture run](d28c987-pictures.json) compares a build of revision `d28c987` with the
[reference values](../../docs/ORACLES.md#ordinary-pictures). It keeps every difference, with
its sign. It is an observation and not an accepted baseline.

## Real papers and measurements

The [0.34.0 run](0.34.0-real-papers.json) uses the package from npm with the 22 new science cases and the
13 PDF files of `real-papers`. It is an observation and not an accepted baseline. No reference value was
changed because of it. 13 science cases pass. These nine do not:

| Case | Result |
| --- | --- |
| `scientific/opdx/eli-np-stylus-line` | The heights match. The profile has no coordinates, although the file holds a step of 0.33331 µm. |
| `scientific/opdx/eli-np-vsi-damage` | The heights match. The pixel size is 0.1 percent too small, because the extent is divided by the number of samples. |
| `scientific/x3p/mahr-ps10-profile` | Refused. Only surfaces are supported, not profiles. |
| `scientific/bcrf/hecn-indent-triboscan` | Refused. The heights are in nm, and only µm is supported. |
| `scientific/sdf/hecn-indent-gwyddion` | Not recognized. The header is `aBCR-0.0`. |
| `scientific/nid/zno-phema-down-scan` | Refused. Only scans with the direction Up are supported. |
| `scientific/ome-tiff/visiview-companion-sg1-s1` | Not recognized from its companion file. |
| `scientific/tiff/lavender-petal-3`, `scientific/tiff/lavender-petal-13` | The samples match. The axes get a pixel size of 93.7 µm, which comes from the 271 dots per inch for printing. The bar in the picture says about 0.093 µm. |

`scientific/bcf/intercalation-film-tem-eds` passes, but only its picture and sum spectrum open. The library
skips the map of spectra, because this file uses more than one chunk index.

The case runner does not open PDF files. A separate script compared the public PDF functions with the
[document records](../../docs/documents.md#reference-records). Pages, rotations and all 72 places of pictures
match. In seven sample lines a raised or lowered character becomes a word of its own, and the box of one
title is too small.

## Pinned package smoke test

The [0.17.0 baseline](0.17-smoke.json) covers all 45 cases in the original
offline collection. Each successful decode has its full output digest.
Expected rejections record the error code. Three ENVI files pass their
sample comparisons but fail the affine check. For a map reference of
(−120, 45) with 0.01 degree pixels, Rasterio gives that position as the
corner and the package reports (−120.005, 45.005). Keep the raw failure in
the reports until the convention is resolved.

Run this command against an unpacked `purejsimage@0.17.0` package to reproduce
the CI check.

```sh
npm run report:purejsimage -- --library .ci/purejsimage --offline --collection purejsimage-0-17-smoke --check-smoke-baseline
```

The opt-in check compares the exact build digest, case list, verdicts,
decoded output hashes or rejection codes and discrepancy messages. A changed
transform, additional failure or unexpected pass fails this check. Without the
flag the same three failures produce a nonzero exit code. No full-catalog
verdict uses the smoke baseline.
