# Asset licensing boundary

The MIT license in `LICENSE` applies to repository code and documentation. Generated fixtures are
released under CC0-1.0 as recorded in `licenses/generated-fixtures/LICENSE.txt`. Third-party assets
retain their own rights.

Every case records a license name, evidence URL, attribution, and one redistribution status:
`allowed`, `download-only`, `unknown`, or `forbidden`. Only `allowed` assets may be committed as
vendored or generated blobs. A source repository license is not treated as automatic proof for
third-party test data. Public download access is not a redistribution grant.

The current external scientific seed is intentionally conservative: RosettaSciIO, OpenSlide, and
pydicom-data files remain external where asset-level rights are not established. The pydicom case
also remains privacy-pending.

The [scientific demo originals](docs/ORACLES.md#original-demo-files) stay external.
The [Eagle Nebula FITS](catalog/sources/esahubble-eagle-wfpc2.json) contains a primary
image and an ASCII table. [ESA/Hubble](https://esahubble.org/copyright/) covers the
image under CC BY 4.0. Redistribution of the complete file remains unknown because
the review found no separate grant for the table.

The [JPEG XL conformance files](catalog/sources/libjxl-conformance.json) have a license for each
test case in the README of their publisher. Most are CC0. `progressive` has a Microsoft
license and stays download-only. `bike` and `cafe` use the ITU-T T.24 terms and are not listed.

The images and outlines of [BBBC038](https://bbbc.broadinstitute.org/BBBC038) and
[BBBC039](https://bbbc.broadinstitute.org/BBBC039) are CC0. Their images stay external because of
their size. The label images in this repository were made from the published outlines.

The [pond photo](catalog/cases/ordinary/ordinary-ultrahdr-pond.json) is CC BY 4.0 and shows a small
figure at the edge. It stays external until someone reviews it for storage in Git.

The [M16 mosaic](catalog/sources/stsci-heritage-m16.json) is CC BY 4.0 under the
[MAST data use page](https://archive.stsci.edu/publishing/data-use). It stays external because of its size.

## Papers and measurement files

- The 13 files of [`real-papers`](docs/documents.md#licenses-and-credit) are in Git. Seven papers are
  CC BY 4.0. Six reports are works of the United States government in the public domain.
- Figure 1 of [`joss-09267`](catalog/cases/document/document-pdf-joss-09267.json) has a ShareAlike limit.
  The paper is CC BY 4.0. Its image data comes from a [cutout](https://zenodo.org/records/17803978)
  under CC BY 4.0 of a [larger record](https://zenodo.org/records/15061566) under
  [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). The larger record names more authors,
  and nothing shows that they agreed to CC BY 4.0. Follow CC BY-SA 4.0 when you reuse the figure or a
  cut of it, and name both records. The PDF in Git is the unchanged file of the publisher.
- The files of [`real-measurements`](catalog/collections/real-measurements.json) are CC BY 4.0, except the gold
  crop and its label, which are CC0. The [ALMA cube](catalog/cases/scientific/scientific-fits-alma-titan-ch3cn-2016.json)
  needs the full ALMA sentence in its credit line.
- The rights and the privacy of each file were reviewed separately before it entered Git.
  The [milestone](docs/milestones/real-papers.md#left-out) lists the files that were left out.

## Reader originals

- The [psd-tools fixture policy](https://github.com/psd-tools/psd-tools/blob/9ca55aa09f35504ff93eed0057ae882accedd8bb/docs/contributing.rst)
  names the test directory and MIT terms. Keep the [notice](licenses/psd-tools/LICENSE.txt)
  with the two small documents stored here.
- The [OpenJPH data collection](catalog/sources/openjph-streams.json) has its own
  [BSD license](licenses/openjph-streams/LICENSE.txt). Only the four tall narrow streams are here.
  The publisher lists third-party or unknown sources for Malamute, monarch, foreman and mm.
- The [jpylyzer inventory](catalog/sources/jpylyzer-tests.json) identifies the balloon illustration
  and credits it under [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/).
  The four images were checked against the subject. The OpenJPEG imports have unknown rights.
  Permission to include a broadcast example does not give us permission to redistribute it.
- The [imagecodecs collection](catalog/sources/imagecodecs-samples.json) consists of synthetic
  tests. The [JOSS articles](catalog/sources/joss.json) and [veraPDF suite](catalog/sources/verapdf.json)
  each give their own [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) notice.
- The [OpenEXR image collection](catalog/sources/openexr-images.json) has its own BSD terms.
  The [HDR+ publisher](https://hdrplusdata.org/dataset.html) covers both inputs and merged
  files under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/).
  Keep the original bytes unchanged. Files with GPS tags were excluded.
- The [USGS FAQ](https://pubs.usgs.gov/documentation/faq) covers USGS reports.
  Each Commons record links to its own public domain statement. The JBIG2 masks are unchanged
  byte ranges of two public domain volumes. Each mask records its parent and offset.

- The [SerenityOS test inputs](catalog/sources/serenity.json) are BSD-2-Clause. They stay external.
  `annex-h.jbig2` is the sample printed in ITU-T T.88 and is not listed.
- [Zenodo](catalog/sources/zenodo.json) records state a license for each upload. An uploader cannot
  license material taken from others, so each file was opened and looked at.
- The [Art Institute of Chicago](catalog/sources/art-institute-chicago.json) marks images of public
  domain works as CC0.
- The two PNG pages from the [FIPS 81 scan](recipes/independent/ordinary-look-alike-16-a.json) are
  renders of a public domain document. They are stored here because no publisher serves these bytes.

These files were collected and left out on 2026-12-22:

- Two ag-psd documents. The [ag-psd license](https://github.com/Agamnentzar/ag-psd/blob/2fb6ea811587bf2f3674936f293c0bdafc751fff/LICENSE)
  excludes image files.
- Nine OpenJPH HTJ2K pictures. The publisher's notes name third-party or unknown source pictures.
- Two Zenodo PSD files that hold figures or clip art from others.
- One qpdf PDF whose page pictures have no stated origin.
- Four DNG files with GPS tags or a person's name in the metadata. One of them also states CC-BY
  where its mirror states CC0.

The [reader guide](docs/reader-originals.md) lists the limits of the review.
