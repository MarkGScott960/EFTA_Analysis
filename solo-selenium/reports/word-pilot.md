# Word-extraction pilot (P0-10)

Run `20261217T134726Z-wordPilot-57d2a1`, started 2026-12-17T13:47:26Z, 15 workers. Libraries: duckdb 2.0.1, pyarrow 26.0.1, pymupdf 1.28.2, python 3.15.3, pyyaml 6.0.5.

Sample: 17,844 files drawn with the S-1 rules and seed 20261215 (expected 17,844; matches). Files read: 17,844; failed: 0. Long files were read to 300 pages.

Method: `page.get_text("words")` on every page read, written as Parquet (zstd) with the planned `words` schema, version 0. Seconds are extraction time inside one worker, excluding the Parquet write. Rates per page come from the files drawn at random (or all files, in small sets), so that the extra long files in the sample do not tilt them. Bytes per row is the size of the set's part files divided by their rows. Projections multiply these rates by the page count of every PDF in the set with at least one page (from the manifest).

| Set | Files read | Pages read | Words | Seconds per page | Words per page | Bytes per row | Pages in set | Projected rows | Projected GB | Projected hours, 1 worker |
|---|---|---|---|---|---|---|---|---|---|---|
| Data_Set_01 | 2,455 | 2,455 | 21,909 | 0.0128 | 8.7 | 24.14 | 3,145 | 27,244 | 0.00 | 0.01 |
| Data_Set_02 | 565 | 690 | 9,299 | 0.0119 | 13.5 | 23.06 | 690 | 9,299 | 0.00 | 0.00 |
| Data_Set_03 | 62 | 1,411 | 30,967 | 0.0029 | 21.9 | 21.25 | 1,411 | 30,967 | 0.00 | 0.00 |
| Data_Set_04 | 152 | 2,908 | 597,049 | 0.0036 | 205.3 | 15.46 | 3,608 | 740,768 | 0.01 | 0.00 |
| Data_Set_05 | 118 | 118 | 11,535 | 0.0142 | 97.8 | 21.34 | 118 | 11,535 | 0.00 | 0.00 |
| Data_Set_06 | 12 | 431 | 74,422 | 0.0033 | 172.7 | 12.20 | 431 | 74,422 | 0.00 | 0.00 |
| Data_Set_07 | 17 | 660 | 136,904 | 0.0033 | 207.4 | 20.41 | 660 | 136,904 | 0.00 | 0.00 |
| Data_Set_08 | 3,222 | 13,238 | 2,798,029 | 0.0065 | 207.8 | 11.47 | 29,256 | 6,079,617 | 0.07 | 0.05 |
| Data_Set_09 | 3,685 | 20,056 | 4,475,383 | 0.0076 | 172.4 | 11.68 | 1,223,733 | 210,984,207 | 2.46 | 2.60 |
| Data_Set_10 | 3,692 | 18,195 | 3,548,274 | 0.0097 | 149.9 | 11.22 | 950,101 | 142,441,856 | 1.60 | 2.55 |
| Data_Set_11 | 3,689 | 16,970 | 2,526,009 | 0.0095 | 135.2 | 12.02 | 517,419 | 69,952,318 | 0.84 | 1.37 |
| Data_Set_12 | 175 | 2,289 | 507,018 | 0.0032 | 221.5 | 10.25 | 2,571 | 569,482 | 0.01 | 0.00 |
| Total | 17,844 | 79,421 | 14,736,798 | | | | 2,733,143 | 431,058,618 | 4.99 | 6.59 |

- Pilot tables on disk: 174.3 MB for 14,736,798 rows.
- Projected `words` table for the whole release: about 431 million rows and 5.0 GB.
- Projected extraction time: about 6.6 worker-hours, or 0.4 hours on 15 workers if they scale evenly (disk reads may not).

## Limits

- The large sets are sampled, so their rates carry sampling error.
- Pages beyond page 300 of a long file were not read; the projection assumes they resemble the pages that were.
- Small sets have few rows, so fixed file overhead inflates their bytes per row.
- Time excludes sorting, hashing, and writing, which the full stage also pays.

## Decision this feeds (phase-0-spec.md section 10)

If the projection is under about 50 GB and a few hours, phase 1 stores `words` for every set as decided in D2. If it is far larger, Mark chooses between storing it anyway, storing it compressed by line with word offsets, or a two-pass design. The decision is recorded in `scope.md`.

Projection: 5.0 GB and 0.4 hours on 15 workers. Under 50 GB: yes.
