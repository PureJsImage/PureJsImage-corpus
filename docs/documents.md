# Published papers and reports

The collection `real-papers` holds 13 whole PDF files: seven papers and six federal reports, 68 pages
and 13,085,861 bytes. All files are in Git, so a test needs no network.

Use it to test what a reader does with a real document: the size and rotation of a page, the place of
a picture, the text beside a figure, and pages that have no text at all.

```sh
npm run corpus -- verify --collection real-papers --offline
npm run corpus -- sync --collection real-papers --offline
```

The files appear in `.cache/materialized/document/pdf/`. Each PDF also works without the catalog. Its bytes
are at `assets/vendored/sha256/<first two digits>/<sha256>`.

## The files

| Case | What it tests |
| --- | --- |
| `document/pdf/plos-0232992` | Two figures made of several electron micrographs. Panel letters and scale bars exist only as pixels. |
| `document/pdf/joss-08457` | One picture object with a photograph beside a computed surface. |
| `document/pdf/joss-05177` | A table that exists only as a picture, and Miller indices with a minus sign. |
| `document/pdf/joss-11170` | Figures drawn as vectors, without a picture object. A text table with negative powers of ten. |
| `document/pdf/joss-09267` | Palettes of 1, 2 and 8 bits. One picture is placed twice, and the second copy is clipped away. |
| `document/pdf/usgs-mcs2025-germanium-v1-0` | A replaced edition. Do not quote it as current. |
| `document/pdf/usgs-mcs2025-germanium-v1-1` | The corrected edition. One statement about imports changed. |
| `document/pdf/usgs-mcs2025-gallium` | The same layout for another metal. |
| `document/pdf/usgs-ofr79580-scan` | A scan without text. A table lies sideways on a page that is not rotated. |
| `document/pdf/usgs-ofr69137-rotated` | Page rotations of 90, 180 and 270 degrees. Its text layer has reading mistakes. |
| `document/pdf/usgs-fs06699-crop` | A crop box of 612 by 792 points inside a page of 792 by 792. |
| `document/pdf/beilstein-bjnano-11-57` | Microscope and X-ray figures with soft masks. Powers of ten in the text. |
| `document/pdf/copernicus-jsss-10-171-2021` | Uncertainties in nm and pm. A logo is placed twice on the same spot. |

The feature `document.published` marks a real publication. The feature `document.conformance` marks a
file that somebody made to test a PDF reader. Every PDF case has one of the two.

## Reference records

[`expectations/documents`](../expectations/documents) has one record for each file. It holds

- the box, rotation and displayed size of every page, and if the page stores text,
- every picture object with its size, bits, color, encoding and soft mask, and each place where it is drawn,
- a few short lines of text with their boxes.

Check a reader against these values. The [schema](../schemas/document.schema.json) describes each
field, and `loadDocuments` in [documents.ts](../src/purejsimage/documents.ts) reads the records.

### Coordinates

Every box is `[left, top, right, bottom]` in points. One point is 1/72 inch. The origin is the top left
corner of the displayed page, after the crop and the page rotation, and y goes down. Only the boxes
below `stored` keep the numbers of the file in its own coordinates, where y goes up.

To find a box in a picture of the page, multiply it by the scale of that picture. At 144 dots per inch
the scale is 2.

`visible` is the part of a placed picture that is left after clipping. It is `null` when nothing is
left. It is missing when nothing is clipped.

### How the values were made

MuPDF gives the values and Poppler reads the same file. The record keeps the largest difference within
the tolerance, the tolerance, and every disagreement. Over all 13 files:

- Page boxes, picture boxes and the two ends of a line agree within 0.009 points.
- The top and bottom of a line differ by up to 3.632 points, in `usgs-ofr69137-rotated`. Both programs
  take the height of a line from different font values, so the tolerance here is 4 points.
- One title is over that tolerance. On page 1 of `usgs-fs06699-crop` its top edge differs by 7.04
  points. The record lists this as a disagreement and keeps the box from MuPDF.

`visible` comes from MuPDF alone. When it is `null`, a drawing made by Poppler has to agree that nothing
is there. All boxes were also drawn on their pages and looked at.

`npm run check` does not open the PDF files. It checks their hashes, and that the records, the cases and
the questions fit together. Only `oracles/documents.py` opens the files and measures them again. On
Debian and Ubuntu, install the package `python3-venv` first.

```sh
python3 -m venv .cache/documents
.cache/documents/bin/python -m pip install -r oracles/documents-environment.txt
.cache/documents/bin/python -B oracles/documents.py
.cache/documents/bin/python -B oracles/documents.py --sheets .cache/sheets --case joss-09267
```

The third command measures all files again and compares the result with the records. It needs Poppler 26.01.0.
The last one draws the boxes on pictures of the pages.

### Compare a box from your reader

Save this as `compare.ts` in the root of this repository and run `node --import tsx compare.ts`:

```ts
import { fromRoot } from './src/catalog/paths.js';
import { loadDocuments } from './src/purejsimage/documents.js';

// What your reader found for Figure 1 on page 3.
const measured = [43.2, 217.1, 576, 642.4];

const documents = await loadDocuments(fromRoot());
const record = documents.find(({ caseId }) => caseId === 'document/pdf/plos-0232992');
const figure = record?.pictures.find(({ width, height }) => width === 2220 && height === 1772);
const box = figure?.placements[0]?.box;
if (!record || !box) throw new Error('No such picture');
const apart = Math.max(...box.map((side, i) => Math.abs(side - (measured[i] ?? 0))));
console.log(apart <= record.tolerance.picture ? 'same place' : `${apart.toFixed(2)} points apart`);
```

It prints `same place`.

## Panels with their original files

`panels` in the record of `plos-0232992` links two panels of Figure 2 to the TIFF files that the authors
published. Panel B is `j_petal_13.tif` and panel C is `j_petal_3.tif`, both in `real-measurements`.

| | Panel B | Panel C |
| --- | ---: | ---: |
| Pixels in the stored figure | 520 x 720 | 523 x 719 |
| Scale across and down | 0.7291, 0.7535 | 0.7521, 0.7535 |
| Correlation with the original | 0.9843 | 0.9941 |
| The same after the gray curve | 0.9948 | 0.9955 |
| Best correlation with the other file | 0.25 | 0.25 |

The paper shows the middle part of each file. It cut off the strip with the instrument values, raised the
contrast, and added a letter and a new scale bar. Some things do not match:

- Panel B is 3.2 percent too narrow for its height, and panel C 0.2 percent.
- The gray curve is not a straight line. In panel B the bright parts are close to white and have lost detail.
- Both new bars are about 77.5 pixels long. At the scale of panel C, 10 µm are 80.5 pixels, so this bar is
  3.6 percent too short. It is the bar of panel B that fits, within 0.6 percent.

`.cache/oracles/bin/python -B oracles/panels.py` measures this again with tifffile, SciPy and Poppler.

## Questions with answers

[`tasks.json`](../expectations/documents/tasks.json) has questions about these papers and about some
measurement files. Each one has an independently checked answer, its place and a wrong answer that is easy to pick.
Questions marked `needsDownload` use files that are not in Git.
See [Document questions](document-questions.md).

## Licenses and credit

The MIT license of this repository does not cover the PDF files. The papers are CC BY 4.0. The federal
reports are in the public domain in the United States, and the credit line of each case names the
Geological Survey. Copy the `attribution` of the case when you show a page or a part of it, and say what you changed.

Read the `notes` of the case before you make a preview picture. Four rules come from them:

- Do not use the banner on page 1 of `usgs-fs06699-crop`. It holds the USGS logo.
- Show page 1 of `joss-11170` only as a whole, scaled page. Its ROR logos may not be edited.
- Name both papers beside a cut of Figure 1 in `copernicus-jsss-10-171-2021`.
- Follow CC BY-SA 4.0 for a cut of Figure 1 in `joss-09267`, and name both data records. See
  [Asset licensing](../ASSET-LICENSING.md#papers-and-measurement-files).

A contact line that a publisher or agency printed in its own publication may stay, whatever the mail
provider. Private addresses, account names of people whom the record does not name, and patient data
keep a file out.

## Add a paper

1. Take the file from the publisher or the archive that hosts it. Keep the bytes as they are.
2. Read the license in the file and on its page. Look at every figure for a note about another owner,
   and read the document properties for private data. An open license of the journal does not cover a
   picture that the authors took from somebody else.
3. Ask a second person to decide about the rights before the file enters Git.
4. Say which question the file answers that no other file here does. Stay below 2.5 MB when you can.
   Raise `maximumVendoredBytes` of the collection only with a reason.
5. Write the case as described in [Adding cases](ADDING_CASES.md) and give it `document.published`. The
   collection picks it up when its file is in Git.
6. Add the case and its lines of text to `oracles/documents.json`. Run `oracles/documents.py` with
   `--write`, and look at the sheets before you commit the record. Quote at most 15 words for a line.
7. Write down a replaced edition in the title and the description.

Candidates that were left out, with the reasons, are in the
[milestone](milestones/real-papers.md#left-out).

## Measurement files beside the papers

The collection `real-measurements` holds nine small acquisitions from open research records, also in
Git. [ORACLES.md](ORACLES.md#files-from-open-research-records) describes how their values were measured.
