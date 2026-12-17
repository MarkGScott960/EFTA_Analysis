# Layer 1 summary

Generated from the layer 1 tables on disk. Counts, shares, hashes, and structural labels only; no text and no list of pages. The report carries no dates, so the same tables give the same report.

## Identity

- Read stage: run `20261217T182734Z-layer1Read-807323`, commit `9ea1d6e54d122ba8b84ff28d8266a099bf862cf9b0e643dbb69f8f9b4ff3384a`, code committed: yes, logic version 1, settings hash `84bf4cf507d49604`
- Derive stage: run `20261217T200834Z-layer1Derive-429ed5`, commit `9ea1d6e54d122ba8b84ff28d8266a099bf862cf9b0e643dbb69f8f9b4ff3384a`, code committed: yes, logic version 1, settings hash `5a74235246c07269`
- Protected-page stage: run `20261217T201108Z-protectedPages-302a23`, commit `9ea1d6e54d122ba8b84ff28d8266a099bf862cf9b0e643dbb69f8f9b4ff3384a`, code committed: yes, logic version 1, settings hash `f8e1936439828ae7`
- Reader: pymupdf 1.28.2, text flags 195; python 3.15.3, pyarrow 26.0.1, duckdb 2.0.1; 15 workers
- Input: layer 0 run `20261217T181457Z-layer0Files-98d32c`, readable-file list hash `93a617109e8950fd8bb4cc27f40b5672fedbcbce0bf228138e15fc4b302479a6`

| Table | Version | Rows | Parts | MB on disk | Content hash |
|---|---|---|---|---|---|
| `fileMetadata` | 1 | 1,380,873 | 1386 | 84.8 | `5a7cf1fe5797892025a261ed854148b4cf6773dc4163b113078090b69eca6529` |
| `pdfObjects` | 1 | 79,705,459 | 1386 | 5,592.4 | `0dba1addd811f00bd09987675eb70932a83346f7f134ce767923561121922c36` |
| `pages` | 1 | 2,733,143 | 1386 | 147.6 | `3ebac8d995e46194ae007874c2c73042f8ac0928de89fc1ac267a4a41cfcca2d` |
| `pageText` | 1 | 2,733,143 | 1386 | 714.2 | `853b3225f09ad3ab489af683774b5bf0843a8e8bb1fd872f8870cc400634c546` |
| `spans` | 1 | 480,308,635 | 1386 | 5,965.2 | `fed3dd173bdffe29d7ac15e75348a2f64e1d0cae594da184ceda4d994abbcf3d` |
| `words` | 1 | 472,705,076 | 1386 | 4,404.4 | `2e7f04ee40e3ed8fc262867fc3d44e6cd0e0df020fc8d4ee626776545c2b0587` |
| `chars` | 1 | 3,074,399,364 | 1386 | 21,860.3 | `fa0ec72bb8215b177a264ff666e701bbc847e7a5f277b082e2381d4d7fd0984e` |
| `images` | 1 | 2,729,292 | 1386 | 126.2 | `c3bc0f721811693cfae5e17c3340dda20636dc36d494c047feee3859cae47c24` |
| `imagePaints` | 1 | 2,729,291 | 1386 | 9.8 | `835a0b6b16b328c372931b11255057fc6e740181a384b7a3ee152a93772ad154` |
| `drawings` | 1 | 2,733,111 | 1386 | 13.3 | `fbf9d6290cbf9f4cbb1106763a3bce166f8ff4194e06029b12605af7ff4ed27e` |
| `drawingItems` | 1 | 5,564,310 | 1386 | 13.9 | `23f10a93ab558a6a5fe6a73dc1d099169430601bc5a65e5732e5ca191c8d46b9` |
| `annotations` | 1 | 0 | 1386 | 1.9 | `35968b9b231605e3953d76c14f0435759fe4d39d3afb4757728630191251ad0d` |
| `stamps` | 1 | 2,753,574 | 1386 | 19.2 | `d978fab8f61ef21138f64b1c9f69d586399d266cc97015f24823b9b365660a53` |
| `pageTextMeasures` | 1 | 2,733,143 | 1386 | 50.5 | `957c095019a1ffc8ca739f42301274a944d263848dd3dc4901e7a4fd97e7a2e4` |
| `pageObjectMeasures` | 1 | 2,733,143 | 1386 | 8.3 | `5c08f28b114af3f9f42029eeae892a0c7638ff64e5046ef10964653e006f5e2d` |
| `protectedPages` | 0 | 216,053 | 1386 | 2.4 | `4cb11718784ff4ae21627157ca6ab91bbb55eb3b219b314389ac4ea90c9136a7` |
| `layer1ReadErrors` | 1 | 0 | 1386 | 1.4 | `aeef6244881317f22604cde27bcb8fc4d6d7cf6bac6c16a06a453857836d1c87` |

## Files

The read stage opens every readable PDF outside the test folders, included in layer 0 or not. A file has a row in `fileMetadata` (it was opened) or a whole-file row in the errors table, never both.

| Set | Readable files in layer 0 | of which included | Opened | Could not be opened | SHA-256 differs from layer 0 | Size differs | Page count differs | Page-level error rows |
|---|---|---|---|---|---|---|---|---|
| Data_Set_01 | 3,145 | 3,145 | 3,145 | 0 | 0 | 0 | 0 | 0 |
| Data_Set_02 | 565 | 565 | 565 | 0 | 0 | 0 | 0 | 0 |
| Data_Set_03 | 62 | 62 | 62 | 0 | 0 | 0 | 0 | 0 |
| Data_Set_04 | 152 | 151 | 152 | 0 | 0 | 0 | 0 | 0 |
| Data_Set_05 | 118 | 118 | 118 | 0 | 0 | 0 | 0 | 0 |
| Data_Set_06 | 12 | 12 | 12 | 0 | 0 | 0 | 0 | 0 |
| Data_Set_07 | 17 | 17 | 17 | 0 | 0 | 0 | 0 | 0 |
| Data_Set_08 | 10,563 | 10,563 | 10,563 | 0 | 0 | 0 | 0 | 0 |
| Data_Set_09 | 531,251 | 531,251 | 531,251 | 0 | 0 | 0 | 0 | 0 |
| Data_Set_10 | 503,154 | 503,154 | 503,154 | 0 | 0 | 0 | 0 | 0 |
| Data_Set_11 | 331,659 | 331,655 | 331,659 | 0 | 0 | 0 | 0 | 0 |
| Data_Set_12 | 175 | 175 | 175 | 0 | 0 | 0 | 0 | 0 |
| Total | 1,380,873 | 1,380,868 | 1,380,873 | 0 | 0 | 0 | 0 | 0 |

| Set | Repaired to open | Encrypted | More than one end-of-file marker | Has a trailer ID | Has XMP metadata | Has embedded files | Has form fields | Has bookmarks | Producer or creator set | Title, author, subject, or keywords set | A date field set |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Data_Set_01 | 0 | 0 | 3,145 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| Data_Set_02 | 0 | 0 | 565 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| Data_Set_03 | 0 | 0 | 62 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| Data_Set_04 | 0 | 0 | 151 | 1 | 0 | 0 | 0 | 0 | 1 | 0 | 1 |
| Data_Set_05 | 0 | 0 | 118 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| Data_Set_06 | 0 | 0 | 12 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| Data_Set_07 | 0 | 0 | 17 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| Data_Set_08 | 1 | 0 | 10,562 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| Data_Set_09 | 4 | 0 | 531,251 | 5 | 5 | 0 | 0 | 0 | 3 | 0 | 3 |
| Data_Set_10 | 0 | 0 | 503,154 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| Data_Set_11 | 0 | 0 | 331,659 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| Data_Set_12 | 0 | 0 | 175 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |

End-of-file markers per file. A file laid out for fast web viewing has two without having been saved twice; otherwise each marker after the first is a later save of the file. Only the latest save is read.

| Set | One marker | Two | Three | More than three | Laid out for fast web viewing |
|---|---|---|---|---|---|
| Data_Set_01 | 0 | 58 | 3,087 | 0 | 0 |
| Data_Set_02 | 0 | 173 | 392 | 0 | 0 |
| Data_Set_03 | 0 | 60 | 2 | 0 | 0 |
| Data_Set_04 | 1 | 136 | 15 | 0 | 0 |
| Data_Set_05 | 0 | 8 | 110 | 0 | 0 |
| Data_Set_06 | 0 | 12 | 0 | 0 | 0 |
| Data_Set_07 | 0 | 17 | 0 | 0 | 0 |
| Data_Set_08 | 0 | 4,385 | 6,177 | 0 | 0 |
| Data_Set_09 | 0 | 175,636 | 355,615 | 0 | 5 |
| Data_Set_10 | 0 | 107,775 | 395,379 | 0 | 0 |
| Data_Set_11 | 0 | 88,496 | 243,163 | 0 | 0 |
| Data_Set_12 | 0 | 118 | 57 | 0 | 0 |

## Pages and text

| Set | Pages | in included files | Could not be read | Rotated | Crop box differs | No words besides the stamp | hasText false | Rows in words | Share of pages without text |
|---|---|---|---|---|---|---|---|---|---|
| Data_Set_01 | 3,145 | 3,145 | 0 | 58 | 1,695 | 1,894 | 2,797 | 26,926 | 88.93% |
| Data_Set_02 | 690 | 690 | 0 | 145 | 202 | 436 | 583 | 9,299 | 84.49% |
| Data_Set_03 | 1,411 | 1,411 | 0 | 0 | 174 | 268 | 579 | 30,967 | 41.03% |
| Data_Set_04 | 3,608 | 2,608 | 0 | 0 | 555 | 528 | 687 | 734,580 | 19.04% |
| Data_Set_05 | 118 | 118 | 0 | 8 | 10 | 34 | 55 | 11,535 | 46.61% |
| Data_Set_06 | 431 | 431 | 0 | 0 | 0 | 0 | 15 | 74,422 | 3.48% |
| Data_Set_07 | 660 | 660 | 0 | 1 | 0 | 0 | 10 | 136,904 | 1.52% |
| Data_Set_08 | 29,256 | 29,256 | 0 | 90 | 327 | 1,589 | 2,427 | 5,823,232 | 8.30% |
| Data_Set_09 | 1,223,733 | 1,223,733 | 0 | 8,115 | 77,067 | 75,826 | 108,677 | 237,859,176 | 8.88% |
| Data_Set_10 | 950,101 | 950,101 | 0 | 8,994 | 22,566 | 32,157 | 49,370 | 159,026,460 | 5.20% |
| Data_Set_11 | 517,419 | 517,382 | 0 | 162 | 1,073 | 430 | 9,124 | 68,431,566 | 1.76% |
| Data_Set_12 | 2,571 | 2,571 | 0 | 0 | 145 | 175 | 228 | 540,009 | 8.87% |
| Total | 2,733,143 | 2,732,106 | 0 | 17,573 | 103,814 | 113,337 | 174,552 | 472,705,076 | 6.39% |

### Visible text (phase-1-spec.md section 5: is the visible text the stamp?)

| Set | Visible characters | Hidden characters | Visible share | Visible characters in stamp words | Visible characters in other words | Share of visible characters that are the stamp | Pages with visible text besides the stamp |
|---|---|---|---|---|---|---|---|
| Data_Set_01 | 37,740 | 91,910 | 29.11% | 37,740 | 0 | 100.00% | 0 |
| Data_Set_02 | 8,296 | 23,739 | 25.90% | 8,280 | 16 | 99.81% | 1 |
| Data_Set_03 | 16,932 | 156,714 | 9.75% | 16,932 | 0 | 100.00% | 0 |
| Data_Set_04 | 43,296 | 3,264,694 | 1.31% | 43,296 | 0 | 100.00% | 0 |
| Data_Set_05 | 1,416 | 23,202 | 5.75% | 1,416 | 0 | 100.00% | 0 |
| Data_Set_06 | 5,172 | 322,088 | 1.58% | 5,172 | 0 | 100.00% | 0 |
| Data_Set_07 | 7,920 | 538,953 | 1.45% | 7,920 | 0 | 100.00% | 0 |
| Data_Set_08 | 358,306 | 29,904,641 | 1.18% | 351,060 | 7,246 | 97.98% | 438 |
| Data_Set_09 | 14,747,084 | 1,259,903,994 | 1.16% | 14,684,292 | 62,738 | 99.57% | 2,523 |
| Data_Set_10 | 11,415,722 | 850,834,236 | 1.32% | 11,401,200 | 14,511 | 99.87% | 876 |
| Data_Set_11 | 6,209,160 | 425,546,459 | 1.44% | 6,209,028 | 132 | 100.00% | 4 |
| Data_Set_12 | 30,852 | 2,728,967 | 1.12% | 30,852 | 0 | 100.00% | 0 |

### Stamps

| Set | Pages read | Stamp found | Matches the expected number | Does not match | No stamp found | Found only in hidden text | More than one candidate |
|---|---|---|---|---|---|---|---|
| Data_Set_01 | 3,145 | 3,145 | 3,145 | 0 | 0 | 0 | 0 |
| Data_Set_02 | 690 | 690 | 690 | 0 | 0 | 0 | 0 |
| Data_Set_03 | 1,411 | 1,411 | 1,411 | 0 | 0 | 0 | 0 |
| Data_Set_04 | 3,608 | 3,608 | 3,608 | 0 | 0 | 0 | 0 |
| Data_Set_05 | 118 | 118 | 118 | 0 | 0 | 0 | 0 |
| Data_Set_06 | 431 | 431 | 431 | 0 | 0 | 0 | 0 |
| Data_Set_07 | 660 | 660 | 660 | 0 | 0 | 0 | 0 |
| Data_Set_08 | 29,256 | 29,255 | 29,255 | 0 | 1 | 0 | 0 |
| Data_Set_09 | 1,223,733 | 1,223,696 | 1,223,696 | 0 | 37 | 5 | 3,801 |
| Data_Set_10 | 950,101 | 950,101 | 950,101 | 0 | 0 | 1 | 16,109 |
| Data_Set_11 | 517,419 | 517,419 | 517,419 | 0 | 0 | 0 | 493 |
| Data_Set_12 | 2,571 | 2,571 | 2,571 | 0 | 0 | 0 | 66 |

## Images

| Set | Pages with no image | One image | More than one | Painted a different number of times | Full-page image | Share full-page | Share of single-image pages at 90 to 99 dpi | Dpi range |
|---|---|---|---|---|---|---|---|---|
| Data_Set_01 | 0 | 3,145 | 0 | 0 | 3,145 | 100.00% | 100.00% | 96 to 96 |
| Data_Set_02 | 1 | 689 | 0 | 0 | 504 | 73.04% | 100.00% | 96 to 96 |
| Data_Set_03 | 0 | 1,411 | 0 | 0 | 1,260 | 89.30% | 100.00% | 96 to 96 |
| Data_Set_04 | 0 | 3,608 | 0 | 0 | 3,157 | 87.50% | 100.00% | 96 to 96 |
| Data_Set_05 | 0 | 118 | 0 | 0 | 118 | 100.00% | 100.00% | 96 to 96 |
| Data_Set_06 | 0 | 431 | 0 | 0 | 431 | 100.00% | 100.00% | 96 to 96 |
| Data_Set_07 | 0 | 660 | 0 | 0 | 660 | 100.00% | 100.00% | 96 to 96 |
| Data_Set_08 | 438 | 28,818 | 0 | 1 | 28,743 | 98.25% | 100.00% | 96 to 96 |
| Data_Set_09 | 2,534 | 1,221,198 | 1 | 0 | 1,165,353 | 95.23% | 100.00% | 96 to 300 |
| Data_Set_10 | 875 | 949,226 | 0 | 0 | 941,571 | 99.10% | 100.00% | 96 to 96 |
| Data_Set_11 | 4 | 517,415 | 0 | 0 | 517,185 | 99.95% | 100.00% | 96 to 96 |
| Data_Set_12 | 0 | 2,571 | 0 | 0 | 2,547 | 99.07% | 100.00% | 96 to 96 |

| Set | Encoding, color space, depth | Image rows | Without a hash | With a mask | Reached through a form |
|---|---|---|---|---|---|
| Data_Set_01 | FlateDecode, Indexed, 8 bit | 3,145 | 0 | 0 | 0 |
| Data_Set_02 | FlateDecode, Indexed, 8 bit | 689 | 0 | 0 | 0 |
| Data_Set_03 | FlateDecode, Indexed, 8 bit | 1,206 | 0 | 0 | 0 |
| Data_Set_03 | FlateDecode, DeviceGray, 8 bit | 205 | 0 | 0 | 0 |
| Data_Set_04 | FlateDecode, DeviceGray, 8 bit | 3,253 | 0 | 0 | 0 |
| Data_Set_04 | FlateDecode, Indexed, 8 bit | 355 | 0 | 0 | 0 |
| Data_Set_05 | FlateDecode, Indexed, 8 bit | 118 | 0 | 0 | 0 |
| Data_Set_06 | FlateDecode, DeviceGray, 8 bit | 270 | 0 | 0 | 0 |
| Data_Set_06 | FlateDecode, Indexed, 8 bit | 161 | 0 | 0 | 0 |
| Data_Set_07 | FlateDecode, DeviceGray, 8 bit | 509 | 0 | 0 | 0 |
| Data_Set_07 | FlateDecode, Indexed, 8 bit | 151 | 0 | 0 | 0 |
| Data_Set_08 | FlateDecode, Indexed, 8 bit | 15,060 | 0 | 0 | 0 |
| Data_Set_08 | FlateDecode, DeviceGray, 8 bit | 13,757 | 0 | 0 | 0 |
| Data_Set_08 | FlateDecode, none, 8 bit | 1 | 0 | 0 | 0 |
| Data_Set_09 | FlateDecode, Indexed, 8 bit | 741,670 | 0 | 0 | 3 |
| Data_Set_09 | FlateDecode, DeviceGray, 8 bit | 479,513 | 0 | 0 | 0 |
| Data_Set_09 | DCTDecode, DeviceRGB, 8 bit | 16 | 0 | 0 | 0 |
| Data_Set_09 | DCTDecode, ICCBased, 8 bit | 1 | 0 | 0 | 0 |
| Data_Set_10 | FlateDecode, DeviceGray, 8 bit | 802,100 | 0 | 0 | 0 |
| Data_Set_10 | FlateDecode, Indexed, 8 bit | 147,126 | 0 | 0 | 0 |
| Data_Set_11 | FlateDecode, DeviceGray, 8 bit | 514,222 | 0 | 0 | 0 |
| Data_Set_11 | FlateDecode, Indexed, 8 bit | 3,193 | 0 | 0 | 0 |
| Data_Set_12 | FlateDecode, Indexed, 8 bit | 1,322 | 0 | 0 | 0 |
| Data_Set_12 | FlateDecode, DeviceGray, 8 bit | 1,249 | 0 | 0 | 0 |

## Vector drawings

| Set | Pages with no drawing | One drawing | More than one | Drawings are standard | Share standard |
|---|---|---|---|---|---|
| Data_Set_01 | 0 | 3,145 | 0 | 3,145 | 100.00% |
| Data_Set_02 | 0 | 690 | 0 | 690 | 100.00% |
| Data_Set_03 | 0 | 1,411 | 0 | 1,411 | 100.00% |
| Data_Set_04 | 0 | 3,608 | 0 | 3,608 | 100.00% |
| Data_Set_05 | 0 | 118 | 0 | 118 | 100.00% |
| Data_Set_06 | 0 | 431 | 0 | 431 | 100.00% |
| Data_Set_07 | 0 | 660 | 0 | 660 | 100.00% |
| Data_Set_08 | 1 | 29,255 | 0 | 29,255 | 100.00% |
| Data_Set_09 | 32 | 1,223,700 | 1 | 1,223,696 | 100.00% |
| Data_Set_10 | 0 | 950,101 | 0 | 950,101 | 100.00% |
| Data_Set_11 | 0 | 517,419 | 0 | 517,419 | 100.00% |
| Data_Set_12 | 0 | 2,571 | 0 | 2,571 | 100.00% |

Fill brightness is in thousandths (0 black, 1000 white). The last column counts single rectangles at least 20 by 6 points and under half the page: the shape a vector redaction box would have.

| Set | Fill brightness | Drawings | Covering half the page or more | Box-shaped and smaller |
|---|---|---|---|---|
| Data_Set_01 | 1000 (white) | 3,145 | 3,145 | 0 |
| Data_Set_02 | 1000 (white) | 690 | 690 | 0 |
| Data_Set_03 | 1000 (white) | 1,411 | 1,411 | 0 |
| Data_Set_04 | 1000 (white) | 3,608 | 3,608 | 0 |
| Data_Set_05 | 1000 (white) | 118 | 118 | 0 |
| Data_Set_06 | 1000 (white) | 431 | 431 | 0 |
| Data_Set_07 | 1000 (white) | 660 | 660 | 0 |
| Data_Set_08 | 1000 (white) | 29,255 | 29,255 | 0 |
| Data_Set_09 | 1000 (white) | 1,223,696 | 1,223,696 | 0 |
| Data_Set_09 | 500 to 749 | 1 | 0 | 1 |
| Data_Set_09 | no fill | 5 | 0 | 0 |
| Data_Set_10 | 1000 (white) | 950,101 | 950,101 | 0 |
| Data_Set_11 | 1000 (white) | 517,419 | 517,419 | 0 |
| Data_Set_12 | 1000 (white) | 2,571 | 2,571 | 0 |

### Rectangles of each drawing, relative to the page image

For pages with one image paint: where each rectangle of a drawing lies (within 1 point). With the even-odd rule, a whole-page rectangle and the image area together fill only what lies outside the image. A rectangle overlapping the image, drawn after it, covers part of the picture.

| Set | Rectangles | Even-odd fill | Drawn after the image | Drawings |
|---|---|---|---|---|
| Data_Set_01 | the whole page + the image area | yes | yes | 3,091 |
| Data_Set_02 | the whole page + the image area | yes | yes | 544 |
| Data_Set_03 | the whole page + the image area | yes | yes | 1,411 |
| Data_Set_04 | the whole page + the image area | yes | yes | 3,608 |
| Data_Set_05 | the whole page + the image area | yes | yes | 111 |
| Data_Set_06 | the whole page + the image area | yes | yes | 431 |
| Data_Set_07 | the whole page + the image area | yes | yes | 659 |
| Data_Set_08 | the whole page + the image area | yes | yes | 28,746 |
| Data_Set_09 | the whole page + the image area | yes | yes | 1,213,671 |
| Data_Set_10 | the whole page + the image area | yes | yes | 940,814 |
| Data_Set_11 | the whole page + the image area | yes | yes | 517,265 |
| Data_Set_12 | the whole page + the image area | yes | yes | 2,571 |

## Paint order

What a page draws, in order; later steps cover earlier ones.

| Set | Paint order | Pages | Share | Distinct orders in the set |
|---|---|---|---|---|
| Data_Set_01 | `fill-image>fill-path>fill-text` | 1,849 | 58.79% | 2 |
| Data_Set_01 | `ignore-text>fill-image>fill-path>fill-text` | 1,296 | 41.21% | 2 |
| Data_Set_02 | `fill-image>fill-path>fill-text` | 429 | 62.17% | 3 |
| Data_Set_02 | `ignore-text>fill-image>fill-path>fill-text` | 260 | 37.68% | 3 |
| Data_Set_02 | `fill-text>fill-path>fill-text` | 1 | 0.14% | 3 |
| Data_Set_03 | `ignore-text>fill-image>fill-path>fill-text` | 1,152 | 81.64% | 2 |
| Data_Set_03 | `fill-image>fill-path>fill-text` | 259 | 18.36% | 2 |
| Data_Set_04 | `ignore-text>fill-image>fill-path>fill-text` | 3,083 | 85.45% | 2 |
| Data_Set_04 | `fill-image>fill-path>fill-text` | 525 | 14.55% | 2 |
| Data_Set_05 | `ignore-text>fill-image>fill-path>fill-text` | 85 | 72.03% | 2 |
| Data_Set_05 | `fill-image>fill-path>fill-text` | 33 | 27.97% | 2 |
| Data_Set_06 | `ignore-text>fill-image>fill-path>fill-text` | 431 | 100.00% | 1 |
| Data_Set_07 | `ignore-text>fill-image>fill-path>fill-text` | 660 | 100.00% | 1 |
| Data_Set_08 | `ignore-text>fill-image>fill-path>fill-text` | 27,234 | 93.09% | 4 |
| Data_Set_08 | `fill-image>fill-path>fill-text` | 1,583 | 5.41% | 4 |
| Data_Set_08 | `fill-text>fill-path>fill-text` | 438 | 1.50% | 4 |
| Data_Set_08 | `` | 1 | 0.00% | 4 |
| Data_Set_09 | `ignore-text>fill-image>fill-path>fill-text` | 1,146,265 | 93.67% | 8 |
| Data_Set_09 | `fill-image>fill-path>fill-text` | 74,915 | 6.12% | 8 |
| Data_Set_09 | `fill-text>fill-path>fill-text` | 2,516 | 0.21% | 8 |
| Data_Set_09 | `` | 16 | 0.00% | 8 |
| Data_Set_09 | `fill-image` | 16 | 0.00% | 8 |
| Data_Set_10 | `ignore-text>fill-image>fill-path>fill-text` | 917,339 | 96.55% | 3 |
| Data_Set_10 | `fill-image>fill-path>fill-text` | 31,887 | 3.36% | 3 |
| Data_Set_10 | `fill-text>fill-path>fill-text` | 875 | 0.09% | 3 |
| Data_Set_11 | `ignore-text>fill-image>fill-path>fill-text` | 516,986 | 99.92% | 3 |
| Data_Set_11 | `fill-image>fill-path>fill-text` | 429 | 0.08% | 3 |
| Data_Set_11 | `fill-text>fill-path>fill-text` | 4 | 0.00% | 3 |
| Data_Set_12 | `ignore-text>fill-image>fill-path>fill-text` | 2,397 | 93.23% | 2 |
| Data_Set_12 | `fill-image>fill-path>fill-text` | 174 | 6.77% | 2 |

| Set | Annotations and form fields | Links |
|---|---|---|
| Data_Set_01 | 0 | 0 |
| Data_Set_02 | 0 | 0 |
| Data_Set_03 | 0 | 0 |
| Data_Set_04 | 0 | 0 |
| Data_Set_05 | 0 | 0 |
| Data_Set_06 | 0 | 0 |
| Data_Set_07 | 0 | 0 |
| Data_Set_08 | 0 | 0 |
| Data_Set_09 | 0 | 0 |
| Data_Set_10 | 0 | 0 |
| Data_Set_11 | 0 | 0 |
| Data_Set_12 | 0 | 0 |

## Protected pages

Definition version 0: minWordBoxCoverage 0.02, minAlphaWordShare 0.3 (lowText needs both; null means not asked for). Counts only; the list itself never leaves the working tier.

| Set | Reason | Pages | Files |
|---|---|---|---|
| Data_Set_01 | lowText | 124 | 124 |
| Data_Set_01 | noText | 2,797 | 2,797 |
| Data_Set_02 | lowText | 79 | 70 |
| Data_Set_02 | noText | 582 | 488 |
| Data_Set_03 | lowText | 153 | 17 |
| Data_Set_03 | noText | 579 | 60 |
| Data_Set_04 | lowText | 37 | 22 |
| Data_Set_04 | noText | 687 | 113 |
| Data_Set_05 | lowText | 20 | 20 |
| Data_Set_05 | noText | 55 | 55 |
| Data_Set_06 | lowText | 3 | 2 |
| Data_Set_06 | noText | 15 | 5 |
| Data_Set_07 | noText | 10 | 9 |
| Data_Set_08 | lowText | 245 | 155 |
| Data_Set_08 | noText | 2,003 | 468 |
| Data_Set_09 | lowText | 15,101 | 10,354 |
| Data_Set_09 | noText | 106,280 | 71,282 |
| Data_Set_10 | lowText | 16,956 | 11,457 |
| Data_Set_10 | noText | 48,525 | 17,110 |
| Data_Set_11 | lowText | 12,410 | 7,804 |
| Data_Set_11 | noText | 9,124 | 7,344 |
| Data_Set_12 | lowText | 40 | 14 |
| Data_Set_12 | noText | 228 | 48 |

| Set | Protected pages | Share of pages | Files with a protected page | Share of files opened |
|---|---|---|---|---|
| Data_Set_01 | 2,921 | 92.88% | 2,921 | 92.88% |
| Data_Set_02 | 661 | 95.80% | 548 | 96.99% |
| Data_Set_03 | 732 | 51.88% | 60 | 96.77% |
| Data_Set_04 | 724 | 20.07% | 116 | 76.32% |
| Data_Set_05 | 75 | 63.56% | 75 | 63.56% |
| Data_Set_06 | 18 | 4.18% | 5 | 41.67% |
| Data_Set_07 | 10 | 1.52% | 9 | 52.94% |
| Data_Set_08 | 2,248 | 7.68% | 608 | 5.76% |
| Data_Set_09 | 121,381 | 9.92% | 80,513 | 15.16% |
| Data_Set_10 | 65,481 | 6.89% | 27,707 | 5.51% |
| Data_Set_11 | 21,534 | 4.16% | 14,997 | 4.52% |
| Data_Set_12 | 268 | 10.42% | 52 | 29.71% |

### Pages with an image and text: how much text?

For setting the two thresholds. Each cell is the value below which that share of such pages falls. A photograph whose hidden text is OCR noise sits at the low end of both measures.

Word-box coverage:

| Set | Pages | 1% | 5% | 10% | 25% | 50% | 75% |
|---|---|---|---|---|---|---|---|
| Data_Set_01 | 348 | 0.001 | 0.002 | 0.003 | 0.006 | 0.016 | 0.056 |
| Data_Set_02 | 107 | 0.000 | 0.001 | 0.001 | 0.003 | 0.005 | 0.010 |
| Data_Set_03 | 832 | 0.004 | 0.007 | 0.009 | 0.018 | 0.041 | 0.075 |
| Data_Set_04 | 2,921 | 0.009 | 0.027 | 0.043 | 0.092 | 0.149 | 0.193 |
| Data_Set_05 | 63 | 0.002 | 0.003 | 0.003 | 0.007 | 0.021 | 0.060 |
| Data_Set_06 | 416 | 0.016 | 0.043 | 0.057 | 0.131 | 0.156 | 0.173 |
| Data_Set_07 | 650 | 0.037 | 0.079 | 0.108 | 0.130 | 0.149 | 0.166 |
| Data_Set_08 | 26,815 | 0.007 | 0.020 | 0.034 | 0.075 | 0.150 | 0.242 |
| Data_Set_09 | 1,114,919 | 0.007 | 0.021 | 0.034 | 0.084 | 0.140 | 0.229 |
| Data_Set_10 | 900,701 | 0.007 | 0.017 | 0.024 | 0.057 | 0.110 | 0.166 |
| Data_Set_11 | 508,291 | 0.006 | 0.017 | 0.028 | 0.072 | 0.106 | 0.147 |
| Data_Set_12 | 2,343 | 0.003 | 0.013 | 0.029 | 0.076 | 0.153 | 0.313 |

Share of words that are words:

| Set | Pages | 1% | 5% | 10% | 25% | 50% | 75% |
|---|---|---|---|---|---|---|---|
| Data_Set_01 | 348 | 0.000 | 0.000 | 0.000 | 0.110 | 0.250 | 0.455 |
| Data_Set_02 | 107 | 0.000 | 0.000 | 0.000 | 0.026 | 0.099 | 0.172 |
| Data_Set_03 | 832 | 0.000 | 0.000 | 0.000 | 0.050 | 0.200 | 0.459 |
| Data_Set_04 | 2,921 | 0.040 | 0.102 | 0.158 | 0.333 | 0.486 | 0.708 |
| Data_Set_05 | 63 | 0.000 | 0.001 | 0.020 | 0.046 | 0.100 | 0.370 |
| Data_Set_06 | 416 | 0.182 | 0.361 | 0.479 | 0.554 | 0.609 | 0.650 |
| Data_Set_07 | 650 | 0.113 | 0.460 | 0.515 | 0.582 | 0.630 | 0.672 |
| Data_Set_08 | 26,815 | 0.103 | 0.268 | 0.400 | 0.561 | 0.687 | 0.774 |
| Data_Set_09 | 1,114,919 | 0.039 | 0.306 | 0.432 | 0.585 | 0.710 | 0.780 |
| Data_Set_10 | 900,701 | 0.000 | 0.280 | 0.391 | 0.556 | 0.674 | 0.764 |
| Data_Set_11 | 508,291 | 0.000 | 0.231 | 0.323 | 0.476 | 0.621 | 0.706 |
| Data_Set_12 | 2,343 | 0.000 | 0.035 | 0.225 | 0.500 | 0.676 | 0.783 |

### What each candidate rule would add to the list

Pages with an image and text (not listed by noText) that each rule would list, by set. The first column is the number of such pages.

| Set | Pages | word-box coverage under 0.005 | word-box coverage under 0.01 | word-box coverage under 0.02 | word share under 0.1 | word share under 0.2 | coverage under 0.01 and word share under 0.2 | coverage under 0.02 and word share under 0.3 | coverage under 0.01 or word share under 0.1 |
|---|---|---|---|---|---|---|---|---|---|
| Data_Set_01 | 348 | 73 (20.98%) | 123 (35.34%) | 187 (53.74%) | 79 (22.70%) | 136 (39.08%) | 64 (18.39%) | 124 (35.63%) | 157 (45.11%) |
| Data_Set_02 | 107 | 51 (47.66%) | 75 (70.09%) | 90 (84.11%) | 54 (50.47%) | 84 (78.50%) | 58 (54.21%) | 79 (73.83%) | 94 (87.85%) |
| Data_Set_03 | 832 | 24 (2.88%) | 98 (11.78%) | 221 (26.56%) | 298 (35.82%) | 414 (49.76%) | 42 (5.05%) | 153 (18.39%) | 370 (44.47%) |
| Data_Set_04 | 2,921 | 16 (0.55%) | 36 (1.23%) | 93 (3.18%) | 138 (4.72%) | 401 (13.73%) | 15 (0.51%) | 37 (1.27%) | 165 (5.65%) |
| Data_Set_05 | 63 | 13 (20.63%) | 21 (33.33%) | 30 (47.62%) | 31 (49.21%) | 38 (60.32%) | 13 (20.63%) | 20 (31.75%) | 45 (71.43%) |
| Data_Set_06 | 416 | 2 (0.48%) | 3 (0.72%) | 6 (1.44%) | 3 (0.72%) | 6 (1.44%) | 3 (0.72%) | 3 (0.72%) | 3 (0.72%) |
| Data_Set_07 | 650 | 0 (0.00%) | 0 (0.00%) | 0 (0.00%) | 4 (0.62%) | 13 (2.00%) | 0 (0.00%) | 0 (0.00%) | 4 (0.62%) |
| Data_Set_08 | 26,815 | 155 (0.58%) | 458 (1.71%) | 1,311 (4.89%) | 260 (0.97%) | 717 (2.67%) | 68 (0.25%) | 245 (0.91%) | 660 (2.46%) |
| Data_Set_09 | 1,114,919 | 6,388 (0.57%) | 19,171 (1.72%) | 50,849 (4.56%) | 16,471 (1.48%) | 29,182 (2.62%) | 5,912 (0.53%) | 15,101 (1.35%) | 31,610 (2.84%) |
| Data_Set_10 | 900,701 | 4,817 (0.53%) | 15,590 (1.73%) | 65,773 (7.30%) | 17,286 (1.92%) | 28,707 (3.19%) | 5,395 (0.60%) | 16,956 (1.88%) | 28,402 (3.15%) |
| Data_Set_11 | 508,291 | 3,568 (0.70%) | 9,299 (1.83%) | 32,592 (6.41%) | 13,848 (2.72%) | 20,708 (4.07%) | 5,187 (1.02%) | 12,410 (2.44%) | 18,703 (3.68%) |
| Data_Set_12 | 2,343 | 43 (1.84%) | 80 (3.41%) | 157 (6.70%) | 153 (6.53%) | 219 (9.35%) | 15 (0.64%) | 40 (1.71%) | 229 (9.77%) |

## Completeness: breaks in page numbering (layer 0)

| Kind | Rows | Numbers |
|---|---|---|
| gap | 64 | 626 |
| numberingArtifact | 6 | 173,408 |
| overlap | 1 | 1 |
| consecutiveNumberOverlap | 5 | 32 |
| betweenSets | 1 | 56 |

A gap means pages are absent from this copy; it does not say whether DOJ withheld them or the download missed them. Detail is in `reports/layer0-summary.md`.

## Cost and size

| Set | Pages read | Text, seconds per page | Objects, seconds per page | File hash, seconds per page | GB read | Words whose text run was not found | Peak memory of one worker, MB |
|---|---|---|---|---|---|---|---|
| Data_Set_01 | 3,145 | 0.0026 | 0.0028 | 0.0050 | 1.32 | 32 | 143 |
| Data_Set_02 | 690 | 0.0034 | 0.0054 | 0.0044 | 0.65 | 14 | 121 |
| Data_Set_03 | 1,411 | 0.0029 | 0.0025 | 0.0014 | 0.45 | 10 | 238 |
| Data_Set_04 | 3,608 | 0.0129 | 0.0027 | 0.0006 | 0.50 | 125 | 719 |
| Data_Set_05 | 118 | 0.0061 | 0.0039 | 0.0027 | 0.06 | 10 | 115 |
| Data_Set_06 | 431 | 0.0101 | 0.0024 | 0.0005 | 0.05 | 5 | 254 |
| Data_Set_07 | 660 | 0.0115 | 0.0028 | 0.0007 | 0.10 | 3 | 307 |
| Data_Set_08 | 29,256 | 0.0133 | 0.0024 | 0.0033 | 1.90 | 328 | 719 |
| Data_Set_09 | 1,223,733 | 0.0136 | 0.0025 | 0.0053 | 102.75 | 11,571 | 1,321 |
| Data_Set_10 | 950,101 | 0.0118 | 0.0023 | 0.0061 | 79.17 | 13,707 | 1,321 |
| Data_Set_11 | 517,419 | 0.0096 | 0.0021 | 0.0071 | 28.73 | 1,258 | 1,321 |
| Data_Set_12 | 2,571 | 0.0095 | 0.0020 | 0.0008 | 0.22 | 19 | 1,075 |

- Reading time inside the workers: 17.05 worker-hours, of which 1.53 for pdfObjects (excludes sorting, hashing, and writing tables).
- `words` on disk by column, in bytes per row: text 1.94, x1 1.91, x0 1.88, fontSize 1.11, y1 0.87, y0 0.87, spanNo 0.20, wordNo 0.18, lineNo 0.18, blockNo 0.13, fileId 0.02, isVisible 0.02, pageNo 0.01.

## Acceptance checks (phase-1-spec.md section 9)

- 1. Files planned: 1,380,873; opened: 1,380,873; could not be opened: 0; in both: 0. PASS
- 2. Rows in pages: 2,733,143; pages the opened files report: 2,733,143. PASS
- 2. Rows in pageTextMeasures and pageObjectMeasures: 2,733,143 and 2,733,143. PASS
- 3. Pages whose pageText.wordRows differs from their rows in words: 0. PASS
- 3. Pages where wordCount plus stamp words differs from wordRows: 0. PASS
- 3. Pages where visible plus hidden characters differ from the characters in words: 3,561. Noted: the two counts come from text runs and from words, and can differ where a run holds characters the reader does not form into a word.
- 4. Stamps: see the table above.
- 5. Image rows without a hash: 0; pages whose image rows differ from imageCount: 0. PASS
- 5. Rows in chars: 3,074,399,364; characters the text runs report: 3,074,399,364. PASS
- 5. Files with rows in pdfObjects: 1,380,873 of 1,380,873 opened. PASS
- 5. pdfObjects by stream kind (objects, of which with stored content): image 5,458,568, 0; internal 3,011,855, 0; no stream 57,333,069, 0; stored 13,901,967, 13,901,967. PASS
- 6. Same content hashes on a second computation: run `launchers\check-layer1.bat`.
- 7. This file.
- 8. `pytest` passes: run `launchers\run-tests.bat`.
