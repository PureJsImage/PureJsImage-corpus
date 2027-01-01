# Questions about real documents

[`expectations/documents/tasks.json`](../expectations/documents/tasks.json) has
questions about papers, data sheets, scanned reports and scientific files of this
corpus. Each question has an answer that was checked in two ways.

The questions are public examples. They are not a hidden test. A program or a
model may have seen them, so a good score on this file proves little. Use them to
learn what goes wrong, to write your own tests, and to check a reader by hand.

## What an entry has

| Field | Meaning |
| --- | --- |
| `id`, `kind` | A fixed name, and the kind of difficulty. |
| `cases` | Catalog IDs of the files that the question needs. |
| `needsDownload` | `true` when a file of the cases is not in Git. Otherwise it is left out. |
| `question` | The question in plain words. |
| `answer` | One of the five types below. |
| `where` | The places that hold the answer. |
| `evidence` | A short printed line, or a description of the picture. |
| `alsoAccept` | Other complete answers that are correct. |
| `notTheAnswer` | Wrong values that are easy to give, and why they are wrong. |
| `checkedBy` | Tools with their versions, calculations, and what was read by eye. |
| `notes` | Where two readings differ, which one is right and why. |

The answer types are:

- `printed`: a number from the page. `value` is in the given unit. `printed` and
  `decimals` keep the digits as the page shows them. `printedFactor` is a factor
  that the page prints somewhere else, for example in the title of an axis. The
  unit `1` means that the number has no unit.
- `number`: a number that was measured, counted or added up, with its tolerance.
- `picture`: the pixel size of a stored picture and the number of visible places.
- `text`: an answer in words.
- `not-stated`: the file does not give the answer. Any number is wrong.

The kinds are:

| `kind` | What makes the question hard |
| --- | --- |
| `table-value` | A cell with its unit and its exponent or sign. |
| `similar-values` | A nearly equal name or value stands close by. |
| `conflicting-values` | The paper prints two values, and one is wrong. |
| `wrong-total` | A printed total does not match its rows. |
| `picture-value` | The value is printed or drawn in a figure. |
| `picture-box` | Place on the page and stored pixel size of a figure. |
| `repeated-picture` | One stored picture is drawn twice on the same spot. |
| `hidden-picture` | One stored picture is drawn twice, and one copy is clipped away. |
| `drawn-figure` | A figure made of lines, with no stored picture. |
| `scan` | The page has no stored text. |
| `turned-page` | The page is rotated, or its table lies on its side. |
| `crop-box` | The displayed page is smaller than the full sheet. |
| `edition-change` | Two editions of one document differ in one statement. |
| `similar-documents` | Two documents with the same layout are easy to mix up. |
| `not-stated` | The document does not give the answer. |
| `calibrated-length`, `calibrated-height` | The result needs the calibration in the file. |
| `uncalibrated-axis` | The file has no scale for this axis, so the answer stays in pixels. |
| `stack-position`, `spectrum-position` | The position comes from a plane or channel number and a step. |
| `original-of-figure` | One of two similar files is the original of a panel. |

## Questions that need a download

Most questions use only files that are in Git, so they work without a network. Questions with
`needsDownload` use files that are not in Git. Download the files of a case like this:

```sh
npm run corpus -- sync --case scientific/mi/keysight-grid
```

The command checks the size and the hash of each file.

## Places

Pages count from 1. A page box is `[left, top, right, bottom]` in points. The
origin is the top left corner of the page as a reader sees it, after the crop box
and the page rotation. The y axis points down. `pages` lists the displayed size of
every page. Each side of a box may differ by the `tolerance` of the place.

Scientific files have no pages. Their boxes count samples from 0, and the last
column and row are not part of the box. `file` and `dataset` have the names from
the case. `rows` says at which edge of the picture row 0 lies. `plane` is the
position in a stack or spectrum, also counted from 0.

## How the answers were checked

Each answer comes from the stored text, the drawing commands or the raw samples,
read with a tool that is not PureJsImage. Then the same place was read by eye on a
large render. Scans and pictures with printed numbers have no stored text. For
these the second check is a calculation where the page allows one, for example a
column total or a physical formula. No answer was changed to match a library.

Some pages are wrong or do not agree with themselves. The answer then says what
is right, and `notTheAnswer` has the printed mistake.

## Change the file

The questions about scientific files are in the block `scientificQuestions`. You
can remove the whole block and the file stays valid.

When you add a question, look for the answer in two ways and name both in
`checkedBy`. Quote at most 15 words. Add `"needsDownload": true` when a file of its
cases is not in Git. Then run:

```sh
npx vitest run --dir test document-tasks
```

The test checks the file against its
[schema](../schemas/document-tasks.schema.json), the cases and their files, the download labels, and
the reference records of the documents: page sizes, picture sizes and picture
places. It also compares each value with its printed form. It does not open the
documents, so it cannot tell if an answer is correct.
