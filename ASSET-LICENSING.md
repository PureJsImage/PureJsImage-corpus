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
