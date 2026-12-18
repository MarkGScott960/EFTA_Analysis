# Changelog

All notable changes to solo-selenium. Dates are year-month-day.

## Unreleased (phase 1, built and run on the release 2026-12-17)

### Added

- Layer 1 read stage (`layer1-read`): one pass over every readable PDF outside the test folders,
  included in layer 0 or not. Tables `fileMetadata`, `pdfObjects`, `pages`, `pageText`, `spans`, `words`,
  `chars`, `images`, `imagePaints`, `drawings`, `drawingItems`, `annotations`, and `layer1ReadErrors`.
  Each file is hashed as it is read and compared with layer 0. Together the tables hold everything a
  PDF offers except the pixels of its images (`pdfObjects`: every object, and every stream that is not
  a picture; `chars`: every character with its box).
- Layer 1 derive stage (`layer1-derive`), which opens no PDF: `stamps`, `pageTextMeasures`,
  `pageObjectMeasures`. Every threshold is in `config.yaml` (`layer1Derive`).
- The protected-page list (`protected-pages`, table `protectedPages` version 0), the gate
  `solo_selenium.protected`, and the shared page-image function `solo_selenium.page_image`.
- The text-source register `reference/text-sources.csv`. A stage refuses a text source that is not in it,
  or a reader version or settings other than the ones it records.
- Layer 1 pilot stages (the real stages on the S-1 sample) and the reports `layer1-pilot.md` and
  `layer1-summary.md`.
- Golden set: three PDFs written byte by byte, and `tests/fixtures/golden-hashes.json`, the table
  hashes they must give on every operating system.
- The review tool (`solo_selenium.review`; commands `review-sample` and `review`; launchers
  `review-sample.bat` and `review.bat`): a page beside its word boxes, for one person to label, on this
  machine only. Samples are drawn by data set from files with no listed page and frozen under
  `data/labels/samples`; labels are append-only logs under `data/labels`. Pages come from the shared
  page-image function, open as a coarse thumbnail, and are never stored; the text of a word on a mostly
  dark region is never sent to the browser. Settings: `review` in `config.yaml`. Rulings R1 to R8 are in
  `docs/decisions/2026-12-17-phase-1-review.md`, section 3c. Tool version 2 adds the page features
  `handwriting` and `formMarks`, the `notAllMarked` flag, and the written rules in `docs/review-guide.md`.
- Schema fields `partitionBy` (a `textSource` folder above `dataSet`) and `tableTier` (a cap on the
  release tier of a whole table). All layer 1 tables have `tableTier: 1`.

### Changed

- Runner: the fingerprint of a run now includes a per-stage `logicVersion` and the versions of the
  libraries a stage names, so parts made by other logic or another reader version are never mixed.
- Runner: stages that write layer tables refuse to run unless the code is committed. `--provisional`
  sends every output to `data/provisional` instead. Finished run records of those stages are copied
  to `provenance/runs/`.
- Runner: a table path has one writer (`_owner.json`); rows are stored in key order; a stage's errors
  table lives under `fingerprint=<12 characters>`, so a new table version never overwrites the errors
  of an old one; a part may hold page ranges of a file, so a long file spans parts.
- `git status` for the run record covers the code paths of this folder only, not the whole repository.
- Positions are whole numbers in hundredths of a point on the page as displayed. The phase 0 pilot
  stored points before rotation; its schema is now `pilotWords` (version 0) and `words` is version 1.
  Re-run the word pilot before regenerating its report.
- `words` no longer carries `isStamp`, and `pages` no longer carries judgments; they moved to the
  derive stage's tables. `drawings` is a full table again, replacing `drawingExceptions`.

- `scope.md` 1.1, `scope-decisions.md` (D1, D2, D3), and `phase-1-spec.md` 0.4 apply the rulings of the
  phase 1 review, recorded in `docs/decisions/2026-12-17-phase-1-review.md`.
- `check_table` finds repeated keys by comparing neighboring rows and sorts only when needed; with
  `chars` stored this halved a worker's peak memory. `layer1.pagesPerPart` is 2,000.
- `pages.cropDiffers` compares the two boxes by size and offset, within 0.01 point (comparing their
  coordinates flagged 99% of pages, because the reader reports them from different corners).
- The page-image function always renders; `pageObjectMeasures.decodeSafe` is removed.
- Protected pages: `lowText` needs both thresholds (0.02 coverage, 0.3 word share), set from the pilot.

### Run on the release, 2026-12-17

- Layer 0 was rebuilt from committed code (content hashes `089f849a` and `8f5ab143`; check passed), then the
  three layer 1 stages ran with no error rows: 1,380,873 files, 2,733,143 pages, 39.0 GB, 216,053 protected pages
  (definition version 0). Results: `reports/layer1-summary.md`; findings:
  `docs/decisions/2026-12-17-phase-1-review.md`, section 7. `phase-1-spec.md` is version 0.5.
- The review sample draws several pages per clean file where a set has fewer clean files than pages wanted.

### Changed after the first run (the release is to be read a second time)

- Read stage, logic version 2. `pages` (schema version 2) stores the page boxes (`mediaX0`, `mediaY0`,
  `cropOffsetX`, `cropOffsetY`, `cropWidth`, `cropHeight`) and computes `cropDiffers` from them; in version 1
  the flag was true wherever the media box did not start at x = 0 (103,814 pages). It also counts text drawn
  across or outside the page's edge (`textPaintsPartlyOutside`, `textPaintsOutside`), which the reader cuts or
  leaves out. `fileMetadata` (schema version 2) counts layers and layers switched off (`layerCount`,
  `layersOffCount`). The summary report has a new table for these.
- No other table changes: on the golden set only the hashes of `pages` and `fileMetadata` moved.
- Rulings: `docs/decisions/2026-12-17-phase-1-review.md`, section 8. `phase-1-spec.md` is version 0.6.

### Still to do

- Delete `data/layer1` (keep `data/runs` and `provenance/runs`), commit, and run the three layer 1 stages
  again; compare the content hashes of the unchanged tables with the first run's.
- `launchers\check-layer1.bat` (acceptance 6; takes as long as the read stage) and `launchers\check-r-layer1.bat`.
- Draw the first real review sample (`wb-002`) after the second read.

## 0.1.0 (phase 0, closed 2026-12-17)

### Added

- Folder layout, AGPL-3.0 license file, this changelog.
- Pinned Python environment: `pyproject.toml`, `uv.lock`, `.python-version` (Python 3.15).
- `config.yaml` with a git-ignored `config.local.yaml` override, and a validating loader.
- Stage runner: partitioned Parquet output, atomic writes, resume, append-only versions,
  content hashes, run records, per-stage errors tables.
- Schema files for `files`, `gaps`, `errors`, and the draft `words` table; `docs/codebook.md`
  is generated from them.
- Layer 0 stage: the frozen file list (`files`) and the page-numbering breaks (`gaps`).
- Test harness with synthetic PDFs made by `tests/fixtures/make_fixtures.py`.
- Environment report generator and the word-extraction pilot.
- Design note for the withdrawn-file check (`docs/withdrawn-file-check.md`) and its 100-file pilot stage
  (`withdrawn-pilot`), with the draft `publicStatus` schema.
- A stage's resume and append-only checks now depend only on the `config.yaml` keys the stage declares
  (`configKeys`), so adding settings for a later stage does not block an earlier one.
- Launchers find R under Program Files when it is not on PATH.

### Open at close

- The layer 0 run records of 2026-12-17 were made before the first commit and before the runner's
  `configKeys` change. Until `data/layer0` and those three records are removed and layer 0 is run
  again, `run-layer0.bat` and `check-layer0.bat` stop with an append-only message. The tables
  themselves are correct (content hashes match an independent run).
- Withdrawn-file check: the method for a full check is not chosen (`docs/withdrawn-file-check.md`).
- EFTA00048963: the set 09 copy is included provisionally.
- Backup location: not decided.

### Decisions recorded during the build

- PyMuPDF is held below version 2.0. From 2.0 (October 2026) the `pymupdf` package requires
  `pymupdf-layout`, a trained layout model distributed under its own license terms, together
  with `onnxruntime`, `numpy`, and `networkx`. The 1.28 line is AGPL or commercial, has no
  bundled model, and installs on Python 3.15. Revisit when a later phase needs a 2.x feature.
- Python 3.15 is the newest release for which PyMuPDF (below 2.0), pyarrow, and duckdb all
  publish Windows wheels at build time.
