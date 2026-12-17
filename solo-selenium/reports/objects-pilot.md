# Objects pilot (phase 1 scoping)

Run `20261217T150325Z-objectsPilot-604a82`, started 2026-12-17T15:03:25Z, 15 workers. Libraries: duckdb 2.0.1, pyarrow 26.0.1, pymupdf 1.28.2, python 3.15.3, pyyaml 6.0.5.

Sample: the S-1 sample, 17,844 files; failed: 0. Long files were read to 300 pages. Counts and times only; no table was written. Image bytes were hashed without decoding. Rendering and image decoding were timed in memory on sets 6, 7, 8, 9, 10, 11, 12 only, first 5 pages of each file, and nothing rendered was stored or shown.

Rates per page use the files drawn at random (or all files, in small sets). Shares in the tables use every page read.

## Images

| Set | Pages read | Images per page | Pages with no image | Pages with one image | Largest image covers half the page or more | Encodings | Color and depth | Mean pixels, width x height | Mean placed width / page width, points | Mean dpi | Resolution |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Data_Set_01 | 2,455 | 1.00 | 0.0% | 100.0% | 100.0% | FlateDecode 100.0% | Indexed.8bit 100.0% | 947 x 974 | 710 / 716 | 96 | 90to99 100.0% |
| Data_Set_02 | 690 | 1.00 | 0.1% | 99.9% | 97.0% | FlateDecode 100.0% | Indexed.8bit 100.0% | 1,516 x 1,247 | 1,137 / 1,123 | 96 | 90to99 100.0% |
| Data_Set_03 | 1,411 | 1.00 | 0.0% | 100.0% | 90.1% | FlateDecode 100.0% | Indexed.8bit 85.5%, DeviceGray.8bit 14.5% | 841 x 997 | 631 / 667 | 96 | 90to99 100.0% |
| Data_Set_04 | 2,908 | 1.00 | 0.0% | 100.0% | 98.4% | FlateDecode 100.0% | DeviceGray.8bit 87.8%, Indexed.8bit 12.2% | 816 x 1,015 | 612 / 626 | 96 | 90to99 100.0% |
| Data_Set_05 | 118 | 1.00 | 0.0% | 100.0% | 100.0% | FlateDecode 100.0% | Indexed.8bit 100.0% | 1,123 x 796 | 842 / 832 | 96 | 90to99 100.0% |
| Data_Set_06 | 431 | 1.00 | 0.0% | 100.0% | 100.0% | FlateDecode 100.0% | DeviceGray.8bit 62.6%, Indexed.8bit 37.4% | 883 x 997 | 663 / 663 | 96 | 90to99 100.0% |
| Data_Set_07 | 660 | 1.00 | 0.0% | 100.0% | 100.0% | FlateDecode 100.0% | DeviceGray.8bit 77.1%, Indexed.8bit 22.9% | 816 x 1,056 | 612 / 612 | 96 | 90to99 100.0% |
| Data_Set_08 | 13,238 | 0.99 | 0.8% | 99.2% | 99.0% | FlateDecode 100.0% | DeviceGray.8bit 52.1%, Indexed.8bit 47.9% | 829 x 1,047 | 621 / 623 | 96 | 90to99 100.0% |
| Data_Set_09 | 20,056 | 1.00 | 0.1% | 99.9% | 97.5% | FlateDecode 100.0% | DeviceGray.8bit 50.5%, Indexed.8bit 49.5% | 870 x 1,027 | 652 / 665 | 96 | 90to99 100.0% |
| Data_Set_10 | 18,195 | 1.00 | 0.0% | 100.0% | 99.8% | FlateDecode 100.0% | DeviceGray.8bit 70.6%, Indexed.8bit 29.4% | 847 x 1,034 | 635 / 638 | 96 | 90to99 100.0% |
| Data_Set_11 | 16,970 | 1.00 | 0.0% | 100.0% | 99.9% | FlateDecode 100.0% | DeviceGray.8bit 95.6%, Indexed.8bit 4.4% | 822 x 1,068 | 617 / 617 | 96 | 90to99 100.0% |
| Data_Set_12 | 2,289 | 1.00 | 0.0% | 100.0% | 99.2% | FlateDecode 100.0% | DeviceGray.8bit 50.3%, Indexed.8bit 49.7% | 822 x 1,044 | 616 / 621 | 96 | 90to99 100.0% |

## Vector drawings

| Set | Drawings per page | Pages with none | Pages with over 20 | Shapes (path type:items) | Size as share of page | Fill | Dark filled rectangles of redaction size |
|---|---|---|---|---|---|---|---|
| Data_Set_01 | 1.00 | 0.0% | 0.0% | f:re+re 98.2%, f:l+l+l+more 1.8% | 50pctOrMore 100.0% | lightFill 100.0% | 0 |
| Data_Set_02 | 1.00 | 0.0% | 0.0% | f:re+re 79.0%, f:l+l+l+more 21.0% | 50pctOrMore 100.0% | lightFill 100.0% | 0 |
| Data_Set_03 | 1.00 | 0.0% | 0.0% | f:re+re 100.0% | 50pctOrMore 100.0% | lightFill 100.0% | 0 |
| Data_Set_04 | 1.00 | 0.0% | 0.0% | f:re+re 100.0% | 50pctOrMore 100.0% | lightFill 100.0% | 0 |
| Data_Set_05 | 1.00 | 0.0% | 0.0% | f:re+re 94.1%, f:l+l+l+more 5.9% | 50pctOrMore 100.0% | lightFill 100.0% | 0 |
| Data_Set_06 | 1.00 | 0.0% | 0.0% | f:re+re 100.0% | 50pctOrMore 100.0% | lightFill 100.0% | 0 |
| Data_Set_07 | 1.00 | 0.0% | 0.0% | f:re+re 99.8%, f:l+l+l+more 0.2% | 50pctOrMore 100.0% | lightFill 100.0% | 0 |
| Data_Set_08 | 1.00 | 0.0% | 0.0% | f:re+re 99.8%, f:l+l+l+more 0.2% | 50pctOrMore 100.0% | lightFill 100.0% | 0 |
| Data_Set_09 | 1.00 | 0.0% | 0.0% | f:re+re 99.5%, f:l+l+l+more 0.5% | 50pctOrMore 100.0% | lightFill 100.0% | 0 |
| Data_Set_10 | 1.00 | 0.0% | 0.0% | f:re+re 98.5%, f:l+l+l+more 1.5% | 50pctOrMore 100.0% | lightFill 100.0% | 0 |
| Data_Set_11 | 1.00 | 0.0% | 0.0% | f:re+re 100.0% | 50pctOrMore 100.0% | lightFill 100.0% | 0 |
| Data_Set_12 | 1.00 | 0.0% | 0.0% | f:re+re 100.0% | 50pctOrMore 100.0% | lightFill 100.0% | 0 |

## Annotations, links, and the text layer

| Set | Annotations | Links | Characters by render mode | Page text, bytes per page |
|---|---|---|---|---|
| Data_Set_01 | 0 | 0 | invisible 76.7%, filled 23.3% | 60 |
| Data_Set_02 | 0 | 0 | invisible 78.9%, filled 21.1% | 76 |
| Data_Set_03 | 0 | 0 | invisible 91.7%, filled 8.3% | 157 |
| Data_Set_04 | 0 | 0 | invisible 98.9%, filled 1.1% | 1,206 |
| Data_Set_05 | 0 | 0 | invisible 96.0%, filled 4.0% | 460 |
| Data_Set_06 | 0 | 0 | invisible 98.7%, filled 1.3% | 993 |
| Data_Set_07 | 0 | 0 | invisible 98.8%, filled 1.2% | 1,092 |
| Data_Set_08 | 0 | 0 | invisible 99.1%, filled 0.9% | 1,357 |
| Data_Set_09 | 0 | 0 | invisible 99.1%, filled 0.9% | 1,421 |
| Data_Set_10 | 0 | 0 | invisible 99.1%, filled 0.9% | 1,332 |
| Data_Set_11 | 0 | 0 | invisible 99.0%, filled 1.0% | 1,196 |
| Data_Set_12 | 0 | 0 | invisible 99.1%, filled 0.9% | 1,388 |

## Cost: seconds per page, one worker

| Set | Page text | List images | Hash image bytes | Read drawings | Annotations and links | Text render modes | Image MB per page |
|---|---|---|---|---|---|---|---|
| Data_Set_01 | 0.0021 | 0.0171 | 0.0018 | 0.0002 | 0.0000 | 0.0007 | 0.416 |
| Data_Set_02 | 0.0027 | 0.0386 | 0.0043 | 0.0002 | 0.0000 | 0.0007 | 0.940 |
| Data_Set_03 | 0.0019 | 0.0147 | 0.0014 | 0.0002 | 0.0000 | 0.0007 | 0.318 |
| Data_Set_04 | 0.0023 | 0.0070 | 0.0006 | 0.0006 | 0.0000 | 0.0027 | 0.127 |
| Data_Set_05 | 0.0033 | 0.0180 | 0.0024 | 0.0004 | 0.0000 | 0.0016 | 0.535 |
| Data_Set_06 | 0.0023 | 0.0093 | 0.0006 | 0.0005 | 0.0000 | 0.0022 | 0.118 |
| Data_Set_07 | 0.0024 | 0.0081 | 0.0007 | 0.0006 | 0.0000 | 0.0024 | 0.151 |
| Data_Set_08 | 0.0027 | 0.0104 | 0.0003 | 0.0006 | 0.0000 | 0.0030 | 0.057 |
| Data_Set_09 | 0.0024 | 0.0106 | 0.0003 | 0.0005 | 0.0000 | 0.0025 | 0.061 |
| Data_Set_10 | 0.0026 | 0.0062 | 0.0003 | 0.0005 | 0.0000 | 0.0023 | 0.061 |
| Data_Set_11 | 0.0023 | 0.0053 | 0.0003 | 0.0005 | 0.0000 | 0.0021 | 0.051 |
| Data_Set_12 | 0.0020 | 0.0092 | 0.0004 | 0.0005 | 0.0000 | 0.0025 | 0.083 |

## Projection for the whole release

| Operation | Worker-hours | Hours on 15 workers |
|---|---|---|
| Page text | 1.85 | 0.12 |
| List images | 6.15 | 0.41 |
| Hash image bytes | 0.24 | 0.02 |
| Read drawings | 0.38 | 0.03 |
| Annotations and links | 0.02 | 0.00 |
| Text render modes | 1.80 | 0.12 |

- Projected rows: `images` about 2.73 million; drawings about 2.73 million if every drawing were stored.
- Image bytes to read for hashing: about 163 GB.
- Page text, uncompressed: about 2.88 GB.

## Rendering and decoding (in memory)

| Set | Pages timed | Render at 100 dpi, seconds per page | Megapixels per page at 100 dpi | Render at 300 dpi, seconds per page | Megapixels per page at 300 dpi | Decode the page's first embedded image, seconds per page | Megapixels decoded per page |
|---|---|---|---|---|---|---|---|
| Data_Set_06 | 59 | 0.0168 | 0.97 | 0.0300 | 8.76 | 0.0009 | 0.87 |
| Data_Set_07 | 84 | 0.0161 | 0.96 | 0.0303 | 8.61 | 0.0008 | 0.86 |
| Data_Set_08 | 6,081 | 0.0142 | 0.97 | 0.0284 | 8.72 | 0.0008 | 0.86 |
| Data_Set_09 | 6,466 | 0.0145 | 1.00 | 0.0283 | 9.00 | 0.0008 | 0.86 |
| Data_Set_10 | 5,796 | 0.0125 | 0.99 | 0.0263 | 8.92 | 0.0004 | 0.89 |
| Data_Set_11 | 6,037 | 0.0112 | 0.97 | 0.0244 | 8.77 | 0.0003 | 0.88 |
| Data_Set_12 | 473 | 0.0122 | 1.00 | 0.0232 | 8.99 | 0.0006 | 0.87 |

Limits: the large sets are sampled; pages beyond the cap of a long file were not read; times are for this machine and exclude writing tables.
