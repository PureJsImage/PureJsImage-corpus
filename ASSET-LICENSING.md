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

The [reader guide](docs/reader-originals.md) lists the limits of the review.
