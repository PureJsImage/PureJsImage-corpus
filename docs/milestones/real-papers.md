# Milestone: real papers and real measurements

Goal: whole published documents and small real acquisitions in Git, with reference values that do not
come from PureJsImage, so that a test of document and measurement tasks runs without a network.

## Checklist

- [x] Separate published documents from conformance files among the 26 older PDF cases, and correct their
      credit lines, license evidence and editions.
- [x] Add 13 PDF files to Git after a separate review of rights and privacy.
- [x] Write a [reference record](../documents.md#reference-records) for each of them, with a schema, a loader and a test.
- [x] Add the collection `real-papers` and verify it offline in `npm run check` and in CI.
- [x] Add 20 science cases with region checks by other readers. Seven cases are in Git in `real-measurements`.
- [x] Add a step height to `scientific/mi/keysight-grid`.
- [x] Write 24 document questions and 5 measurement questions with [checked answers](../document-questions.md).
- [x] Explain use, coordinates, licenses and how to add a paper in [documents.md](../documents.md).
- [ ] Open the Figshare page of record 7477886 in a browser and read its license (see below).

## Decisions

- PDF files are in Git because the collection must work offline. The 13 files have 13,085,861 bytes, and
  each one tests something that the others do not.
- One coordinate system for all boxes: points on the displayed page, origin at the top left, y down.
- The 26 older PDF cases stay external. The rights review allows 13 of them in Git, so a later change
  can move them without a new review.
- Both editions of the germanium sheet are here, because they differ in one statement. The older one
  says in its title that it was replaced.
- A contact line printed by a publisher or agency may stay in an unchanged file.
- Large measurement files stay with their publishers. Only files below 2.4 MB entered Git.
- The gold crop is a derived file. Its [recipe](../../recipes/independent/scientific-gsf-gold-hrtem-crop.json)
  names the source case, the position and the script.
- A case stays in the catalog when PureJsImage cannot read it. The values come from other readers, so the
  case shows what is missing.

## Numbers

| | Before | After |
| --- | ---: | ---: |
| Cases | 1,125 | 1,158 |
| Format families | 196 | 196 |
| Sources | 155 | 174 |
| Collections | 49 | 51 |
| Objects in Git | 261 | 282 |
| Bytes in Git | 4,722,067 | 23,899,044 |
| External objects | 1,447 | 1,465 |
| External bytes | 15,928,778,558 | 16,058,382,819 |
| Cases with numerical regions | 668 | 688 |
| Families with numerical regions | 172 | 172 |
| Regions | 1,054 | 1,165 |
| Regions with one axis | 73 | 83 |
| PDF cases | 26 | 39 |
| PDF files in Git | 0 | 13 |

Git grew by 19,176,977 bytes: 13,085,861 for the PDF files and 6,091,116 for the measurement files.

## What PureJsImage 0.34.0 does with the 20 new science cases

It passes 13 cases. These seven do not pass:

| Case | Result |
| --- | --- |
| `scientific/opdx/eli-np-stylus-line` | The heights match. The profile has no coordinates, although the file holds a step of 0.33331 µm. |
| `scientific/opdx/eli-np-vsi-damage` | The heights match. The pixel size is 0.1 percent too small, because the extent is divided by the number of samples. |
| `scientific/x3p/mahr-ps10-profile` | Refused. Only surfaces are supported, not profiles. |
| `scientific/bcrf/hecn-indent-triboscan` | Refused. The heights are in nm, and only µm is supported. |
| `scientific/sdf/hecn-indent-gwyddion` | Not recognized. The header is `aBCR-0.0`. |
| `scientific/nid/zno-phema-down-scan` | Refused. Only scans with the direction Up are supported. |
| `scientific/ome-tiff/visiview-companion-sg1-s1` | Not recognized from its companion file. |

`scientific/bcf/intercalation-film-tem-eds` passes, but only its picture and sum spectrum open. The
library skips the map of spectra, because this file uses more than one chunk index.

## Left out

Papers and reports:

| Candidate | Reason |
| --- | --- |
| JOSS 08144 | No source is given for the thin section pictures and for the logo of the program. |
| JOSS 08754 | Accepted by the review, not selected. Five of the chosen papers already have soft masks. |
| JOSS 06416 | 8.2 MB. One figure uses pictures from two older journal papers. |
| JOSS 04644 | No pictures. JOSS 09534 already covers that. |
| JOSS 07953 | 4.4 MB. The license of one thin section is unknown. |
| JOSS 04024 | A part of Figure 1 comes from a person who is not an author. |
| JOSS 03091 | No measurement in it. It adds little. |
| JOSS 10279 | JOSS 11170 covers vector figures in fewer bytes. |
| JOSS 07710 | Numbers and models come from a handbook whose terms were not checked. |
| USGS Mineral Commodity Summaries 2024, silver, original edition (replaced) | Accepted by the review. The germanium pair does the same job. |
| USGS Mineral Commodity Summaries 2024, silver, corrected edition | Accepted by the review. Not needed without the original. |
| USGS Open-File Reports 81-1143, 81-1145, 81-1146 and 81-1147 | Their maps are adapted from others. |
| USGS Fact Sheet 146-99 | Not all authors worked for the federal government. |
| Beilstein J. Nanotechnol. 11, 32 | Covers less than 11, 57 of the same journal. |
| Eur. J. Mineral. 38, 575 | 2.7 MB. The source of the crystal drawings needs a check. |
| IUCrData and Acta Cryst. E | Not reviewed. No file was fetched. |

Measurement files:

| Candidate | Reason |
| --- | --- |
| Raman map of an otolith, Renishaw WDF | Holds instrument scripts of another owner, and a folder path with the name of a person outside the record. |
| Two petal micrographs, Figshare 7477886 | Two sources disagree about the license. A person has to read the page once. |
| JPK force curve | No format family for it in the catalog, and its rights were not reviewed. |
| Data of a cobalt oxide paper, Fordatis 118 | CC BY-NC-ND 4.0 does not fit, and it has tables instead of pictures. |
| README and toolbox beside the X3P profile | Not part of the measurement. |
| XML file beside the depth grid | It has postal addresses. |
| Weather radar volume of Brisbane, ODIM HDF5 | The record says CC BY 4.0, but the file names the Bureau of Meteorology as owner. |
| V-groove scan with the name `.nid` | The file is a PNG picture. |
| Elevation map of Buenos Aires, PCRaster | The name points to the Copernicus elevation model, which has its own license. |
| Cobalt oxide particles in TEM | No pixel size for each picture, and rescaled values. The gold set does this better. |
| Titanium dioxide particles | The license forbids commercial use and changes. |
| Seven AFM scans of bacteriorhodopsin | The lattice is hardly visible. |
| Labeled nuclei, Zenodo 7949940 | Spare. Two thirds of the field is empty, and the catalog already has labeled nuclei. |
| Indentation mark with a mask, Zenodo 7639190 | Spare. No pixel size in the file. |
| Electron diffraction of Al-Co-Cu, Zenodo 13370975 | Spare. The scale is only printed in the picture. |
| Micrographs with masks, NIST mds2-3838 | Simulated, not measured. |
