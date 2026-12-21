# Check a PureJsImage build against the measurement corpus

The [measurement workflow](../.github/workflows/measurements.yml) checks an
unreleased library revision on a separate runner. Pull requests and pushes
to main use eight generated cases. The weekly and manual runs select all 29
cases. The existing [0.17 comparison](../.github/workflows/ci.yml) still
checks the published package against its original baseline. Its 45 cases
include 42 passes and three expected failures on the ENVI int16 inputs
in BIP, BIL and BSQ order. The companion revision passes all three.

## Run the offline comparison

Use Bash on Linux, Node 26 and Python 3.12.13. Start in this repository
with a clean sibling checkout of [PureJsImage](https://github.com/PureJsImage/PureJsImage).
Read the exact revision from the workflow. Switch only a disposable
checkout. Dependency setup needs the network.

```sh
set -eu
pin=$(sed -n 's/^  COMPANION_REVISION: //p' .github/workflows/measurements.yml)
library=$(cd ../PureJsImage && pwd)
git -C "$library" fetch origin "$pin"
git -C "$library" switch --detach "$pin"
npm ci
python3.12 -m venv .cache/oracles
.cache/oracles/bin/python -m pip install --no-deps -r oracles/environment.txt
.cache/oracles/bin/python -m pip check
(
  cd "$library"
  npm ci --workspaces=false
  npx --no-install playwright install --with-deps chromium firefox webkit
  npm run build
)
```

After setup run the following offline. When testing a local edit, rebuild
the library and omit `--revision "$pin"`. The report records the Git
revision when available, working tree status and the compiled tree digest.

```sh
npm run check:measurements -- --library "$library" --revision "$pin"
```

Expect eight passes each from the library and Python. The [controls](../catalog/collections/verified-measurements-smoke.json)
cover ENVI scan orders and missing units, HSpy storage, two OME-Zarr inputs
and Sentinel-2 offsets. The command also validates the catalog and generated
index, checks the [Python pins](../oracles/environment.txt), prepares the
GSF regression input and runs the independent Python tests. It requires
at least 49 tests with no skips, including the ENVI and outcome checks.
It sets
`PUREJSIMAGE_EVAL_CORPUS` to this checkout for the library's
`tests/measurement-eval.test.ts`. Only the staging test runs without
that setting. Fewer than three passing tests, a skip or an absent checkout
fails the comparison. These tests exercise the scorer with scripted
answers. Agent trials are a [separate experiment](ORACLES.md#offline-measurement-task-scoring).

## Check files downloaded by three browsers

Run from the same shell. The site tests save the extracted files under
the temporary directory. Each browser must supply both complete directories.

```sh
export PUREJSIMAGE_EVAL_CORPUS="$PWD"
export PUREJSIMAGE_MEASUREMENT_EXPORTS=$(mktemp -d)
(
  cd "$library"
  npm run docs:build
  CI=true npm run test:measurement-site
)
fixtures="$library/tests/fixtures/scientific-containers"
for browser in chromium firefox webkit; do
  out="$PUREJSIMAGE_MEASUREMENT_EXPORTS/$browser"
  .cache/oracles/bin/python -B oracles/verify_measurement.py "$out/raman" --source "$fixtures/raman.wdf"
  .cache/oracles/bin/python -B oracles/verify_ome_export.py "$out/stack" --lif "$fixtures/channels.lif"
done
```

All three engines use the normal two workers. In the earlier build, WebKit
could send a pointer move at unchanged screen coordinates as the image
scrolled under the pointer. That replaced the keyboard selection. The
library now keeps it until the pointer actually moves. The coordinate
assertions and timeouts still apply on desktop and mobile.

The [workflow](../.github/workflows/measurements.yml) pins the reviewed
library revision from [PureJsImage #112](https://github.com/PureJsImage/PureJsImage/pull/112).
Its compiled tree has SHA-256
`c85af5d85ba5ceb03dfb33d9d4a290086b873e19ecfced876346db7cb40b2889`.
The local run used Chrome, Firefox and WebKit with two workers and no
retries. All 108 tests passed, including the stationary pointer check.
The six independent export checks passed. The previous pin ran 93 tests.
The extra cases come from using the current library suite in the same job.

The [Raman check](../oracles/verify_measurement.py) compares embedded
samples, values and masks with the WDF. The [Leica check](../oracles/verify_ome_export.py)
reopens the Zarr directory and compares the sample values, calibrated
positions, channels and receipt against the LIF.

## Compare 29 cases

Review [acquisition rights and the independent recipes](ORACLES.md#verified-scientific-measurements)
before downloading. Use `--full` with a prepared cache. Add `--sync`
to allow fetching missing external inputs.

```sh
npm run check:measurements -- --library "$library" --revision "$pin" --full --sync
```

The [full collection](../catalog/collections/verified-measurements.json)
pins 105 paths and 104 distinct blobs. Seventeen cases have unknown
redistribution rights and stay external. The workflow caches npm and pip
dependencies across runs. It keeps acquisitions in a runner-local
content-addressed cache. No input files or detailed reports are uploaded.
The scheduled job allows 35 minutes for comparison. The declared transport
sizes have a combined 512 MiB ceiling before retries. The downloader permits
up to three attempts per object. The materialized paths have a combined
768 MiB ceiling. The archive and member hashes are checked separately
when unpacking. Python rechecks the sizes and SHA-256 of materialized files.

Each library case runs in its own process under the catalog limits.
Unavailable inputs cause a skipped Python replay for that case. Other cases
still run. The job summary separates failed comparisons, unsupported
operations, unavailable inputs, timeouts, crashes and skips. Every selected
case must pass both checks. On a local run the command prints the private
report directory under `.cache/`. Retain it locally for diagnosis.

## Historical comparison and pin changes

On 2026-12-19 the [library build](https://github.com/PureJsImage/PureJsImage/commit/3a1f7676a4b061fa7e93e156246790685924bcf9)
passed 712 of 713 cases at [corpus d175ac8](https://github.com/PureJsImage/PureJsImage-corpus/commit/d175ac8f7e93a76d24ff4476be9a0125b7906672).
Only `geo/gsc/gsc-fakegsc-gsc` remained unsupported. That was a full-catalog
comparison. The 29-case workflow runs a smaller selection.

On the same date [library ad5df7a8](https://github.com/PureJsImage/PureJsImage/commit/ad5df7a8425a338bc84cb16f7ebe088b4de93c12)
and [corpus 509015b](https://github.com/PureJsImage/PureJsImage-corpus/commit/509015b24421869c43593e0fb21449ff23718c5a)
reproduced all 713 records. Rerunning the original 701 case definitions
also matched the pre-change results, including 362 ordinary output hashes.
Both comparisons exclude elapsed time and peak RSS. The full local
measurement command with `--full --sync` passed 29 cases with each
implementation. It used cached inputs. This does not test remote availability
on the next scheduled run.

Relative to [the earlier 701 cases](https://github.com/PureJsImage/PureJsImage-corpus/commit/ed9956d09da3fb820195508898a290f1ee805313),
the focused group contains 12 new cases, 12 revised cases and five
unchanged controls. The 63 added region records include five repeats
across ENVI layouts and one across HSpy storage variants. Counting each
once gives 57 distinct regions plus five optical windows across 21 logical
datasets. Nine of the datasets are new.

To update the pair, push and verify the library commit first. Change only
`COMPANION_REVISION` in the corpus workflow and rerun these checks.
After merge, pin a compatible commit on the library main branch. For a
released build, pin the corresponding source commit so the site, examples
and evaluation tests remain available. Keep this independent of the
published 0.17 baseline. No reciprocal corpus commit pin is required.

## Registered measurements

Use a local sibling build. Keep the original pinned workflow on its own
8 and 29 case selections. The three new controls are independent,
transparent CC0 writers for a GSF field, an SPD map, an SPC spectrum
and IPR spacing. The full set adds five real acquisitions and reuses all
eight original BCFs. It contains 16 logical cases, 33 paths, 31 distinct
blobs and 49 numerical regions. The new vendored bytes total 16,560.
The optional sync can fetch 1,274,812,939 transport bytes after reuse.
Allow several GB for working files. No instrument bytes are vendored.

```sh
npm run corpus -- sync --offline --collection registered-measurements-smoke
.cache/oracles/bin/python -B oracles/regions.py --collection registered-measurements-smoke
npm run corpus -- sync --collection registered-measurements
npm run corpus -- verify --offline --collection registered-measurements
.cache/oracles/bin/python -B oracles/regions.py --collection registered-measurements
npm run report:purejsimage -- --library ../PureJsImage --offline --collection registered-measurements --output .cache/registered-results
```

Run only the first two commands for the offline controls. The [case records](../catalog/cases/scientific)
list every required member, digest, size and selection. Rights on each
case apply to all of its assets. Keep the external inputs, embedded paths
and reports private.

| Input | Independent evidence and limits |
| --- | --- |
| Two [EDAX maps and a held-out SPC](../catalog/sources/rosettasciio.json) | RosettaSciIO 0.16.0 and explicit NumPy little-endian reads agree on Y, X and bin order. Compare the spatial samples and the stored spectrum separately. The 0.70 map has a zero SPC. The 0.61 map has twice as many stored channels as spatial bins. |
| [Kindisch sample 3](../catalog/sources/rodare-kindisch.json) | Kai Bachmann, Axel D. Renno, Solveig Pospiech and Alexandra Duckstein, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Two complete local ZIP records cover both X-Ray members. Compare six observations, including JKF assignments. Leave axes in index space when only software defaults are known. |
| [Allende 69-G](../catalog/sources/illinois-allende.json) | Use the [scan guide](https://publish.illinois.edu/allendedata/how-to-use-this-website/) and the four file IDs in the case. Pin the renamed IPR. A scan association alone supplies no transform. |
| Bruker BCF | Keep missing spatial records, invalid planes and independent stored spectra visible. A forced test reflection on the complete maps tests computation only. |

The two large EDAX ZIP members opt in to streamed expansion up to 256 MiB.
The usual limit and maximum transport remain 128 MiB. Both transport and
member have exact sizes and hashes. A server that ignores the Kindisch
range request is rejected before materializing the 15.8 GB archive.

### GSF coordinates

The [GSF specification](https://gwyddion.net/documentation/user-guide-en/gsf.html)
requires unprefixed units. Revision 2 of controls A, B and C stores the
same 80 float32 samples per image and expresses all lengths in metres.
The [Gwyddion 2.67 importer](https://gwyddion.net/download/2.67/)
in `modules/file/gsffile.c` copies the file offsets to the field.
The XYZ exporter in `modules/file/xyzexport.c` adds a half step when
locating each sample. This agrees with Gwyddion’s
[pixel coordinate conversions](https://gwyddion.net/documentation/libgwyprocess/GwyDataField.php#gwy-data-field-jtor).
For column `j`, use `XOffset + (j + 0.5) × XReal / XRes`. The same rule
applies to rows. An omitted offset is zero.

For an independent check, we read A, B, C and the 3 × 2 GSF with
Gwyddion 2.67 and [snpl’s GSF reader](https://github.com/shntrnkgw/snpl/blob/c4678df6deed6d89fd16ae17f5719a01b6fea8df/src/snpl/afm.py#L129-L139).
Across all 246 samples, every value agreed exactly with the Python
reference and every coordinate differed by less than 3.4 × 10⁻²¹ m.

The [reference](../oracles/registered_inputs.py) reads the decimal header
values before converting to sample centers. A and C start at the field
edge (0.5, 0.5) µm and their first center is (1, 1) µm. B shifts both
the X edge and the first X center by 1 µm. The shared physical rectangle
is [2.5, 6.5) µm on each axis. A and B select native detector positions
7, 8, 12 and 13 using their own transforms. C has no alignment evidence.

For a sensitive check on A, use [2, 5.25) × [2, 6) µm. The reflected
detector columns 3 and 2 land at 3.5 and 5.5 µm. Only column 3 qualifies.
Positions 8 and 13 give [131, 9] and [231, 14], totaling 362 and 23.
Treating the raw offsets as centers would have included both columns
and returned 704 and 44. Run the [regression](../oracles/test_registered_measurements.py)
with `.cache/oracles/bin/python -B -m unittest discover -s oracles -p test_registered_measurements.py`.

The CLI can still verify an embedded revision 1 subset from its saved
samples and mask. This does not confirm the physical alignment. Replaying
against the old files with the corrected reader fails the calibration
check. The revision 2 files have different digests and pair IDs. Inspect
the new pair and create a new plan to rerun the measurement.

### Numerical criteria

The replay receives original inputs, chosen landmarks, directed test
transforms, ROI definitions, requested windows and predictor parameters.
These are stipulated inputs. A reported fit, inverse, bounds, pixel list,
mask or channel selection cannot supply a reference. Compute the fit with
NumPy least squares. Allow 1e-9 absolute error in detector coordinates,
transform coefficients, residuals and RMS. Compare linear origins and
steps to within 1e-9 times the absolute reference step. Round rational
control vertices within 1e-12 pixel of an integer before computing bounds.
Count native centers inside the ROI but outside the image separately
from candidates outside the ROI. For resampled
float32 intensities allow 1e-5 absolute plus 1e-6 relative error to cover
rounding. Require exact shapes, indices, masks, validity, labels, native
identity, integer bins, counts, window inclusion and overlap denominators.
Compare each field independently. Altered or missing outputs must fail.

### Compare a CLI job or a browser export

```sh
npm run check:measurements -- --library ../PureJsImage --registered
npm run check:measurements -- --library ../PureJsImage --registered --full
.cache/oracles/bin/python -B oracles/check_registered.py --bundle "/path/to/unpacked/job" --case A
```

Use the first command offline. It runs three raw comparisons and six
experiments. The second uses the full cached collection. It checks 16
inputs and 15 experiments. The last command reopens the threshold example
with the original four A assets in the cache. Change the case to B or
69-G for those examples. Unpack the job into one directory first.

The [experiment inputs](../oracles/registered_inputs.py) specify what to
measure. The [oracle](../oracles/registered_measurements.py) enumerates the
full small detector plane and compares individual exported files. It uses
SciPy for bilinear interpolation and compares predictions with the complete
small image and a separate reconstruction. It checks file receipts, axes, calibration,
components, array lengths, patch IDs, edge values and masks. It rebuilds
both source identities and the pair ID from the pinned resources and
reader identities. No computed geometry or window membership is supplied
by the library. Use the CLI to check the full project and its integrity.

The previous [measurement workflow](../.github/workflows/measurements.yml) used
[PureJsImage 87484ecb](https://github.com/PureJsImage/PureJsImage/commit/87484ecbb94283c62320bfefcd0ae1347201e626)
from [PureJsImage #107](https://github.com/PureJsImage/PureJsImage/pull/107).
Its compiled library SHA-256 was
`c737ac3c0e9a1116be0a967426a641cc072b634d0c64a7c367e131072607ba0d`.

On that revision, the library and Python each passed the three offline
and 16 full registered cases. The CLI passed six offline and 15 full
experiments, including the expected refusals. The original eight offline
and 29 full cases passed in both implementations. All 63 Python tests
and four companion evaluation tests passed. The PR workflow runs the
original eight cases. The registered comparisons remain opt-in.

We independently replayed A from the installed CLI, Chromium, Firefox,
WebKit and the local Science app. All ten files matched. For 69-G, an earlier
run on the original files matched the CLI in all three browsers and passed
the independent check. Physical registration is unverified.

For a second offline browser check, use the first two windows from
`experiment("30", 30)` in [registered_inputs.py](../oracles/registered_inputs.py).
The editor accepts two windows. Keep the same test reflection and rectangle.
Independent reconstruction found 16 spectra, 330,596 total counts and
48,899 and 10,823 in the overlapping windows. All eight files agreed
across the three engines and the installed CLI. The ordinary corpus gate
still checks all three windows.

Node 22.21.1 and 26.15.0 passed `npm run check` and deterministic
regeneration. The offline 0.17.0 check reproduced the recorded 42 passes
and three Geo ENVI int16 failures (BIL, BIP and BSQ). The new build
passes all three.

| Selection | Included native positions | Observed result |
| --- | ---: | --- |
| Generated A and B | 4 each | 704/44 and 708/44. Shifted B uses its own transform. |
| Generated C | none attributed | MISSING_ALIGNMENT on stderr, empty stdout |
| Axis swap and clipped polygon | 13 | 2,053 and 127 |
| No SPC | 4 | Both bins total 748. A keV request fails. |
| A with bilinear spacing | 4 | 748 and matching mean overlap denominators |
| Bruker 16, 30, 50 and P45 | 16 each | 1,345, 330,596, 6,070 and 458 |
| Bruker over16bit | 2 | 29,675,809. Clipped to a 4 × 3 field. |
| TEM, Hitachi and EDX/EBSD | 13, 60,630 and 8,680 positions missing | MISSING_SPATIAL_COUNTS. Only the independent aggregate is available for spectroscopy. |
| Allende 69-G | 313 | 94,393 with 24,298 and 1,368 in the two windows. Registration remains unverified. |

The original Bruker map records have explicit X positions. A dense reference
can fill absent cells with zeros. The separate occupancy check walks each
record before using a hypermap and rejects the three incomplete acquisitions.
We do not substitute the aggregate, including when some or all bins agree.

## Review of single-case families

At the starting revision 45 of 131 scientific families had one case.
We ranked the following ten by the consequence of an undetected coordinate
or sample-type error. Eight new checks in six families passed both readers.

| Rank | Family | Attempt and disposition |
| ---: | --- | --- |
| 1 | H5OINA | Two original Oxford 6.0 acquisitions from [Kāmāʻehuakanaloa](../catalog/sources/cljdevitre-kamaehu-evo-2025-7670d1c.json). Different 10 and 20 µm steps exposed padded allocator metadata. |
| 2 | EBSD text | Original CTF from the same 187-11_121 scan as one H5OINA. Check phases and rotations alongside ANG. |
| 3 | TIA SER | [RosettaSciIO](../catalog/sources/rosettasciio.json) descending Y, anisotropic sampling and per-element tags. The signal is all zero. Use it for coordinate checks only. |
| 4 | TIA EMI | Five-frame diffraction SER. The EMI establishes reciprocal units. Verify first and last image and normalized row direction. |
| 5 | MIB | Single-frame triggers with U08 and quad U32 counters. Verify orientation, trigger order and 384 versus 768 header bytes. |
| 6 | Aperio SVS | The [OpenSlide Aperio index](https://openslide.cs.cmu.edu/download/openslide-testdata/Aperio/) timed out on both attempts. Use the cached CMU small region for tiled measurements. A second slide still needs source, privacy and license review. |
| 7 | EMPAD | Three XMLs under `empad/` in the pinned RosettaSciIO registry. No matching original RAW bytes there. A header alone cannot check scan geometry. |
| 8 | PTU | [PhasorPy](../catalog/sources/phasorpy-phasorpy-data-e3e5dcf.json) also lists the filtered derivative of the existing FLIM scan. No second independent acquisition in that set. |
| 9 | ScanImage | The pinned [ScanImageTiffIO tree](../catalog/sources/rhayman-scanimagetiffio-54fe886.json) has only test_file1.tif. Seek different channel and frame layout. |
| 10 | FIT2D mask | [FabIO](../catalog/sources/silx-detectors-20261217.json) Pilatus 1M. A 981-wide detector gap tests row padding and bit order. |

```sh
npm run corpus -- sync --collection acquisition-variants
npm run corpus -- verify --offline --collection acquisition-variants
.cache/oracles/bin/python -B oracles/regions.py --collection acquisition-variants
.cache/oracles/bin/python -B oracles/acquisition_variants.py
npm run report:purejsimage -- --library ../PureJsImage --offline --collection acquisition-variants --output .cache/variants
```

The two Oxford exports agree on all 25,704 positions, phase, bands, contrast
and slope. Convert H5OINA float32 radians to degrees before comparing CTF
angles to 0.0001 degree. Observed CTF and H5OINA error-code pairs were
(0,1), (3,2) and (5,0). Preserve each original code. No universal conversion
is inferred.

On the TIA spectrum raster the RosettaSciIO axis offset uses the dimension
header. The per-element XY tags give first center (−3.735974, 7.000376) nm
and steps (1.985914, −4.258194) nm. The stored Y calibration refers to
element 5. After accounting for that offset the header describes the edge.
Use all 25 tags for center positions. On the diffraction preview RosettaSciIO
reports a reciprocal step only when given the EMI. Read its SER payload
with the paired EMI and compare to the raw row reversal.

The 6-bit Merlin HDR has eight frames and one frame per trigger. The largest
gap after frame four exceeds the others by 21 µs. RosettaSciIO uses timing
to infer a 4 × 2 navigation shape. Check the raw trigger groups and all
eight vertically flipped frames in acquisition order. Neither the filename
nor the trigger grouping verifies a physical trajectory.

## Stored fibTOF peaks

The ninth [acquisition variant](../catalog/cases/scientific/scientific-tofwerk-pfib-opened.json)
uses the processed pFIB scan from [NexusLIMS](../catalog/sources/datasophos-nexuslims-1ce2eff.json).
The commands above also run this case. The 4,341,307-byte gzip stream expands
to 406,750,720 bytes. Sync keeps only the 4,664,118-byte member starting at
397,857,280 in the expanded stream. Verify both digests and the full expanded
length. Do not mirror this archive or the scan. Asset rights are unconfirmed.

The array has 10 slices, 64 rows, 64 columns and 259 peaks. h5py and
RosettaSciIO read the same HDF5 data and count as one reference. Compare
the full peak array, table fields, labels, mass limits and selected profiles.
Slice 2 at (4, 7) has 0.25 in bin 0. Reversing the coordinates gives zero.
The peak windows span six compressed chunks. The slice index has no calibrated
depth unit. The raw event file does not contain this peak array.

## Change in coverage

Relative to `4642ec24`, 713 logical cases became 730, 187 families became
190, and 35 collections became 38. Scientific numerical cases rose from
510 to 527. Locally replayable scientific recipes rose from 436 to 453
after optional sync. 41 of 134 scientific families now have one case,
including the new MLA and fibTOF records. The 17 additions comprise three
generated pairs and 14 external cases. Count the two Oxford encodings of 187-11_121 once
to obtain 13 distinct external inputs, comprising 12 acquisition groups
plus a detector mask. This counts distinct recorded inputs. Specimen
independence is unknown. Distinct vendored bytes grew from 2,948,503 to
2,965,063. No original instrument data entered Git. The CLI experiments
check four refused registrations and one additional refused keV operation.

### Compare the complete cached catalog

After syncing the inputs, run these commands in the corpus checkout.

```sh
npm run report:purejsimage -- --library ../PureJsImage --offline --jobs 2 --output .cache/all
.cache/oracles/bin/python -B oracles/regions.py
```

The earlier library build `13226d4a` passed 729 of 730 before the GSF correction. The existing
`geo/gsc/gsc-fakegsc-gsc` remained unsupported. No comparisons failed,
timed out, crashed or lacked an input. The two-worker comparison with
library `4f75bb68f216b7e728dcd71269fc5f3e9a863c26` used the same
execution settings. Its compiled SHA-256 was
`50be133655836c4421e8d92894fea1f2bad88f87ce41e78ff24b75fc333e1a2f`.
Every one of the original 713 records matched, including 362 output
hashes. We compared records by case ID, excluding only elapsed time and
worker peak RSS. All 17 new cases passed. Repeating the comparison after
the empty-region fix preserved all 730 outcomes and outputs. The Python
run independently checked all 453 scientific and 125 geo measurements
with replay recipes.

From the built sibling library, exercise the [paired task pack](ORACLES.md#paired-microscope-and-eds-exercises)
with `PUREJSIMAGE_EVAL_CORPUS=../PureJsImage-corpus node_modules/.bin/vitest run tests/measurement-eval.test.ts`.
The scripted public API test passed all four usable cases and three refusals.
Fourteen offline attempts in fresh contexts also passed on the first
submission, seven with the packed library at `97841b58` and seven with
independent tools. This optional check adds no hosted job.
