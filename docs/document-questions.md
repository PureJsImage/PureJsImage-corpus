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
| `question` | The question in plain words. |
| `answer` | One of the five types below. |
| `where` | The places that hold the answer. |
| `evidence` | A short printed line, or a description of the picture. |
| `alsoAccept` | Other correct ways to give the answer. |
| `notTheAnswer` | Wrong values that are easy to give, and why they are wrong. |
| `checkedBy` | Tools with their versions, calculations, and what was read by eye. |
| `notes` | Where two readings differ, which one is right and why. |

The answer types are:

- `printed`: a number from the page. `value` is in the given unit. `printed` and
  `decimals` keep the digits as the page shows them. The unit `1` means that the
  number has no unit.
- `number`: a number that was measured, counted or added up, with its tolerance.
- `picture`: the pixel size of a stored picture and the number of visible places.
- `text`: an answer in words.
- `not-stated`: the file does not give the answer. Any number is wrong.

## Places

Pages count from 1. A page box is `[left, top, right, bottom]` in points. The
origin is the top left corner of the page as a reader sees it, after the crop box
and the page rotation. The y axis points down. `pages` lists the displayed size of
every page. Each side of a box may differ by the `tolerance` of the place.

Scientific files have no pages. Their boxes count samples from 0, and the last
column and row are not part of the box. `rows` says at which edge of the picture
row 0 lies. `plane` is the position in a stack or spectrum, also counted from 0.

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
`checkedBy`. Quote at most 15 words. Then run:

```sh
npx vitest run --dir test document-tasks
```

The test checks the file against its
[schema](../schemas/document-tasks.schema.json), the case IDs, the page numbers
and the boxes. It does not open the documents.
