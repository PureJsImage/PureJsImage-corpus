# Adding cases

1. Add or reuse a pinned source record.
2. Measure every asset byte size and SHA-256. Never copy a registry hash without verifying bytes.
3. Decide storage from asset-level rights, privacy, and size. Unknown means external.
4. Add a stable slash-separated case ID, exact logical layout, bounded expected behavior, and a
   nonempty coverage reason.
5. Use only taxonomy feature claims. Add new claims deliberately.
6. For generated or mutated data, add a deterministic recipe and regenerate the content blob.
7. Run `npm run corpus -- validate`, `npm run corpus -- build-index`, and `npm run check`.
8. Report the coverage delta and vendored-byte delta in the change description.

Do not add redundant bytes solely to increase counts. Relate intentional shared blobs explicitly.

## Scientific acquisitions

Pick the smallest complete logical acquisition that exercises the intended
operation. Record the exact entrypoint and every required companion. For a
segmented detector acquisition, specify the selected segment and its limits.
For a directory store, list the metadata and every required chunk. Store explicit
URLs for each object. Check the downloaded bytes independently before admission.

An external file extracted during sync has two identities. Put the opened
file's size and SHA-256 on the asset and the upstream transport's size, SHA-256
and kind in `asset.archive`. The resolved URL and all mirrors serve the transport.
For ZIP add `member` with its exact safe relative path. Gzip and bzip2 select
one stream. Bound both input and output to 128 MiB for streamed ZIP, 32 MiB for gzip and 256 MiB
for bzip2. For an explicitly reviewed ZIP member over 128 MiB set
`archive.largeMember` to true. This allows at most 256 MiB of output
and keeps the 128 MiB transport cap. For example, the two EDAX SPD maps
expand to 204,801,068 and 256,001,068 bytes.
Keep compressed files intact when the reader opens them directly.
See the [preservation policy](PRESERVATION.md) before considering any mirror.

For a large remote ZIP, a complete local record can be the transport.
Check the central directory against the local header, member path and sizes.
Set `archive.range.offset` to the absolute offset of the local header and
`archive.range.objectBytes` to the size of the remote ZIP. In this case
`archive.bytes` and `archive.sha256` cover the selected record, including
its local header. The opened file still has its own size and digest. Sync
requires HTTP 206 with the exact range and total. If bit 3 of the flags in the local header is set, the
range must also include the 16 byte data descriptor behind the data. A full response is rejected.
Document how the record was found. Leave these objects external and retain
the ZIP review requirement.

For numerical cases follow [the region contract](ORACLES.md). Record the
independent version, selection, axes, sample representation, processing mode
and tolerance. Add cases with a replayable local measurement to `oracle-replay`
through the taxonomy. Keep personally identifying content out of case descriptions,
sample selections, reports and commits. Use local fixtures for offline tests.

## License confirmed, to be fetched by hand

These six files are not in the catalog. Their license was confirmed on their file page on
2026-12-22. Wikimedia refused the automatic download with status 429, and its policy asks for contact
details in the user agent. Fetch them in a browser. Compare the size and the SHA-1 that Commons
publishes, then measure the SHA-256 before adding a case. Review the people in the first photo
and the text of the receipt and the screenshot.

| File | Address | Bytes | License | SHA-1 from Commons | SHA-256 |
| --- | --- | --- | --- | --- | --- |
| 16-bit gray TIFF, 10072 by 8078 | [file page](https://commons.wikimedia.org/wiki/File:In_spotlight_at_newspaper_editors_convention._Washington%2C_D.C.%2C_April_21._The_sixteenth_annual_convention_of_the_American_Society_of_Newspaper_Editors_opened_in_Washington_today_at_the_LCCN2016873436.tif), [original](https://upload.wikimedia.org/wikipedia/commons/b/b6/In_spotlight_at_newspaper_editors_convention._Washington%2C_D.C.%2C_April_21._The_sixteenth_annual_convention_of_the_American_Society_of_Newspaper_Editors_opened_in_Washington_today_at_the_LCCN2016873436.tif) | 162,745,194 | Public domain | `2075c955d02c3f14f96e73997de35fa23395d355` | |
| JPEG panorama, 48931 by 5794 | [file page](https://commons.wikimedia.org/wiki/File:Dead_Vlei%2C_Sossusvlei%2C_Namibia%2C_2018-08-06%2C_DD_018-033_PAN.jpg), [original](https://upload.wikimedia.org/wikipedia/commons/e/e7/Dead_Vlei%2C_Sossusvlei%2C_Namibia%2C_2018-08-06%2C_DD_018-033_PAN.jpg) | 19,884,880 | CC BY-SA 4.0, Diego Delso | `eb272d33a93489ba17b1d78bac1a982fe9a0ca8e` | |
| Animated WebP, 1920 by 1080 | [file page](https://commons.wikimedia.org/wiki/File:AnimatedWebPSample.webp), [original](https://upload.wikimedia.org/wikipedia/commons/0/0b/AnimatedWebPSample.webp) | 2,930,820 | CC BY-SA 4.0, Hqwebsite | `5601ecb18435e71824e85b629492af75f8e1d204` | |
| Receipt photo with uneven light, 2558 by 3500 | [file page](https://commons.wikimedia.org/wiki/File:Receipt_taebaek_restaurant_IMG_2614_modified.jpg), [original](https://upload.wikimedia.org/wikipedia/commons/7/76/Receipt_taebaek_restaurant_IMG_2614_modified.jpg) | 618,826 | Public domain | `5986b28c087b81d4500bba855676247012b6cd13` | |
| Screenshot with small text, 3360 by 2100 | [file page](https://commons.wikimedia.org/wiki/File:Grafana_screenshot_(2018).png), [original](https://upload.wikimedia.org/wikipedia/commons/5/59/Grafana_screenshot_%282018%29.png) | 1,259,701 | Public domain, Joel Kennedy | `512c4cacd75f905ba694da85bcd736c2e7555d07` | |
| 16-bit RGB TIFF, 6000 by 4000 | [file page](https://commons.wikimedia.org/wiki/File:Natur_im_Neuenburger_Urwald_20200912_Dsc3801032521_00RAWb.tif), [original](https://upload.wikimedia.org/wikipedia/commons/a/ab/Natur_im_Neuenburger_Urwald_20200912_Dsc3801032521_00RAWb.tif) | 144,036,408 | CC BY 4.0, PantheraLeo1359531 | `6e8d6c0d6d07e1b87e224fdde37bb7b48a5fb9eb` | |
