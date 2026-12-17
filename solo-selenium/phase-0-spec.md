# Phase 0 spec: foundations

Version 0.2, 2026-12-16. Author and owner: Mark Scott. Status: accepted for the build; version 0.2 holds the corrections agreed at the start of the build (section 15).

Read first: `scope.md` (overview), `scope-decisions.md` (D1 to D6). Phase 0 builds no parser. It builds the ground everything else stands on, and it ends with layer 0 (the frozen file list) on disk and a measured answer to how big and slow word extraction will be.

## 1. What phase 0 delivers

| # | Deliverable | Why |
|---|---|---|
| P0-1 | Folder layout and license file | one place for everything; AGPL-3.0 stated |
| P0-2 | Pinned Python environment | the old environment was lost with no record (E-02) |
| P0-3 | Pinned R environment (minimal) | proves R can read what Python writes |
| P0-4 | One config file plus a local override | no hard-coded paths, cores, or GPU (E-01, E-03) |
| P0-5 | Stage runner and output conventions | resumable, append-only, reproducible (B-10) |
| P0-6 | Schema files and a generated codebook | every column defined before it is written |
| P0-7 | Layer 0: `files` and `gaps` tables | the frozen input list (A-01, A-03, A-04) |
| P0-8 | Test harness with synthetic fixtures | no real data in git; standing tests run on every change |
| P0-9 | Environment report | what machine and software produced the data |
| P0-10 | Word-extraction pilot | sizes and times the largest table before phase 1 commits to it |
| P0-11 | Withdrawn-file check: design note and a 100-file pilot | it is slow and has to start early |

Not in phase 0: any text or header parsing, the WSL and Detectron2 environment (phase 4), labeling, products.

## 2. Conventions (apply to every phase)

- Names: variables, fields, YAML keys, and Parquet columns in camelCase; functions in snake_case; classes in PascalCase; constants in UPPER_CASE; folders and non-Python files in kebab-case; Python modules in snake_case because Python requires it.
- Text files are UTF-8 with LF line endings, except `.bat` launchers, which use CRLF because `cmd.exe` can misread LF-only batch files. Documents use only standard keyboard characters. American spelling and units.
- The raw release is opened read-only. No stage may write under the data root, and every stage checks this before it starts.
- Nothing under `data/` is ever committed. Outputs that are safe to commit (aggregate reports, checksums, counts) go under `reports/`.
- Mark runs all git commands and all long jobs. Every long job has a `.bat` launcher that checks its prerequisites, can be stopped and re-run, and says where its output went.
- No code is copied from `../Email Analysis/` or from any outside project. Scripts in `../audit-log/scripts/` and `scoping/` were written for this project and may be reused.

## 3. P0-1 Folder layout

```
solo-selenium/
  README.md                 what this is, how to run, reading order
  LICENSE                   AGPL-3.0 (this folder's code)
  CHANGELOG.md
  scope.md  scope-decisions.md  phase-0-spec.md  rebuild-handoff.md
  pyproject.toml            package metadata and dependencies
  uv.lock                   exact pinned versions (or requirements.lock, see section 4)
  config.yaml               committed defaults
  config.local.yaml         git-ignored machine settings (paths, workers)
  renv.lock  .Rprofile  renv/   R environment
  src/solo_selenium/        the package
    config.py               loads and validates config
    runner.py               stage runner (section 6)
    io.py                   Parquet read and write, atomic rename, hashing
    ids.py                  file and page ID helpers
    schemas.py              loads schema files, checks tables against them
    stages/
      layer0_files.py       P0-7
  schemas/                  one YAML file per table (section 7)
  launchers/                .bat files, one per long job
  tests/
    fixtures/               synthetic PDFs made by a script, never real ones
    test_*.py
  scoping/                  S-1 and S-2 scripts and findings (done)
  docs/
    codebook.md             generated from schemas/
    environment-report.md   generated (P0-9)
    datasheet.md            skeleton, filled in phase 7
    withdrawn-file-check.md design note (P0-11)
  reports/                  committed aggregate outputs
  archive/                  superseded drafts
  data/                     git-ignored; all layer outputs
    layer0/ layer1/ ... scoping/ labels/ runs/
```

Additions to the repo `.gitignore` (Mark applies): `config.local.yaml`, `.venv/`, `renv/library/`, `renv/staging/`. `data/` is already ignored.

## 4. P0-2 Python environment

- Tool: `uv`. It pins the Python version itself as well as every package, creates the environment in `.venv/`, and writes one lock file. Fallback if uv is unwanted: `python -m venv` plus `pip-tools` with hashed `requirements.lock`.
- Python version: the newest 3.x release that PyMuPDF, pyarrow, and duckdb all publish Windows wheels for at build time; recorded in `pyproject.toml` and in the environment report. The WSL stage in phase 4 gets its own separately pinned environment.
- Phase 0 dependencies only: `pymupdf`, `pyarrow`, `duckdb`, `pyyaml`, `pytest`. Each later phase adds what it needs through the lock file, never with an ad hoc install.
- Dependency licenses are listed in `docs/environment-report.md`. PyMuPDF is AGPL or commercial, which is why this folder's code is AGPL-3.0.

Acceptance: deleting `.venv/` and running one documented command rebuilds an identical environment; `pytest` passes in it.

## 5. P0-3 R environment and P0-4 config

R: `renv` with `arrow` and `duckdb` only. Acceptance: an R script reads `data/layer0/files` and returns the same row count and the same sum of `pageCount` as Python. The R version is recorded.

Config: `config.yaml` (committed) holds everything that defines a run. `config.local.yaml` (git-ignored) holds only what differs by machine. The loader merges them, validates types, and refuses to run if the `dataRoot` key is missing or if `dataDir` is inside `dataRoot`. The `dataRoot` path has to exist only for stages that open PDFs; layer 0 reads the manifest alone and runs without it.

```yaml
# config.yaml
excludedSets: [Data_Set_00]
manifestPath: ../audit-log/outputs/manifest.csv
manifestSha256: null          # null: the first layer 0 run prints the hash and stops; Mark pastes it here; enforced after that
numberingArtifacts:           # gaps that are numbering artifacts by decision, not by rule; each needs a reason
  - dataSet: Data_Set_12
    afterFileId: 2731852
    reason: jump to 20 late-numbered files
dataDir: data
maxPagesPerFile: null         # null means no cap
seed: 20261215

# config.local.yaml
dataRoot: C:\Users\markg\DOJ_Emails\Downloads
workers: 15
```

## 6. P0-5 Stage runner and output conventions

A stage is a function with declared input tables, output tables, and a schema version. The runner provides everything else:

- Output path: `data/<layer>/<table>/v<schemaVersion>/dataSet=<set>/part-<n>.parquet`.
- Atomic writes: each part is written to a temporary name and renamed when complete, so a stopped run never leaves a half-written file. Re-running skips parts that exist and are listed as complete in the run record.
- Append-only: a stage never rewrites an existing version. A change in logic or schema is a new `schemaVersion` beside the old one.
- Determinism: rows are sorted by ID before writing, the Parquet writer settings are fixed, and no timestamps go into table data. Acceptance is on a content hash of each table (hash of the sorted rows), not on file bytes.
- Run record: one JSON file per run in `data/runs/` with run ID, stage, start and end time, git commit hash and whether the tree was clean (read with `git rev-parse` and `git status --porcelain`, which change nothing), config hash, input table hashes, output row counts and content hashes, library versions, and error count.
- Errors: a file that fails is written to that stage's `errors` table with the exception text and the run continues. A stage ends non-zero only when the error rate passes a configured limit.
- Parallelism: by file across `workers` processes; one PDF is opened by one process only.
- Progress: one line per 1,000 files with rate and time remaining, the same as the audit and scoping scripts.

## 7. P0-6 Schemas and codebook

One YAML file per table in `schemas/`, written before the stage that fills it:

```yaml
table: files
layer: 0
schemaVersion: 1
primaryKey: [dataSet, fileId]
columns:
  - name: fileId
    type: int64
    kind: derived            # stored, derived, or predicted
    definition: First EFTA page number of the file, from the file name.
    tier: 3                  # lowest release tier that may contain this column
```

The runner refuses to write a table whose columns or types differ from its schema. `docs/codebook.md` is generated from these files, so the codebook cannot drift from the data. The `tier` field is how release rules (D6) are enforced by code later: a tier export selects columns by this field.

## 8. P0-7 Layer 0: the frozen file list

Input: `../audit-log/outputs/manifest.csv` (1,381,152 rows; columns `dataset`, `filename`, `sizeBytes`, `sha256`, `magicHex`, `isPdf`, `pages`, `firstPageChars`, `error`; `pages` is -1 for the non-PDF files). While `manifestSha256` in `config.yaml` is null, the stage prints the manifest's SHA-256 and stops without writing a table; Mark pastes the value into `config.yaml`. After that the stage refuses to run if the manifest's hash differs. The stage never edits a config file.

Key: the primary key of `files` is `dataSet` plus `fileId`, because 271 EFTA numbers appear in two folders (266 test copies, the four set 10 and 11 files, and EFTA00048963). `fileId` alone is unique among included files (acceptance 2). `pageCount` and `eftaEnd` are null for the 8 non-PDF files, and `eftaEnd` is null for the 5 zero-page files. `prevFileId` and `nextFileId` point to the neighboring included file in the same set.

`files` columns: `fileId`, `dataSet`, `fileName`, `eftaStart`, `eftaEnd` (start plus page count minus 1), `pageCount`, `sizeBytes`, `sha256`, `isPdf`, `included`, `excludeReason`, `duplicateOf`, `prevFileId`, `nextFileId`, `gapBefore`, `overlapsNext`, `publicStatus`, `publicStatusCheckedOn` (the last two null until P0-11 runs for real).

Exclusion and duplicate rules, each producing `included = false` with a reason rather than a dropped row:

| Case | Count | Rule |
|---|---|---|
| Data_Set_00 | 266 files | `excludeReason = testCopy` |
| Not a PDF by signature | 8 in set 08 | `notPdf` |
| Zero pages | 5 in set 09 | `zeroPages` |
| Same number, same hash, two sets | 4 files in sets 10 and 11 | keep the copy in set 10 (its number range); the other gets `duplicateOf` and `crossSetDuplicate` |
| Same number, different content | EFTA00048963 in sets 04 and 09 | keep both rows; the set 09 copy is included provisionally; the set 04 copy is `misfiledConflict`. The stage reports both page counts and sizes for Mark to confirm |

`gaps` columns: `dataSet`, `afterFileId`, `eftaFrom`, `eftaTo`, `pagesMissing`, `kind`, `kindReason`.

How gaps are computed: continuity is checked the way the audit checked it, over every row of a folder except the test folder, in EFTA order, whether or not the row is included. After a file whose page count is unknown (the 8 non-PDF and 5 zero-page files) no row is written and the next file's `gapBefore` is null, because the distance cannot be judged. Computing over included files only would turn those 13 file numbers into false gaps.

| `kind` | Meaning | Expected in this copy |
|---|---|---|
| `gap` | numbers missing inside a set | acceptance 3 |
| `numberingArtifact` | a jump that is not missing pages. Assigned automatically when either side of the jump is a row excluded as `crossSetDuplicate` or `misfiledConflict`, and by the `numberingArtifacts` list in `config.yaml` otherwise. `kindReason` holds a short reason for every such row and is null for other kinds | set 04: 1 row, 40,554 pages; set 11: 4 rows, 7,191 pages; set 12: 1 row, 125,663 pages |
| `overlap` | a file has more pages than the distance to the next file number | 1 in set 08 (EFTA00031450, 3 pages; the next number, 31452, is a non-PDF file) |
| `consecutiveNumberOverlap` | an overlap where the next file number is exactly one higher although the file has more than one page | 5 in set 09 |
| `betweenSets` | numbers that fall between the last included page of one set and the first included page of the next set | 1 row: 56 numbers, EFTA00008529 to EFTA00008584, after set 05 |

For the two overlap kinds, `eftaFrom` to `eftaTo` is the range of numbers claimed twice and `pagesMissing` is 0. For `betweenSets`, `dataSet` and `afterFileId` are those of the earlier set's last included file.

Acceptance:
1. Row count of `files` equals the manifest row count (1,381,152). Expected `included` count: 1,381,152 minus 266 test copies, 8 non-PDFs, 5 zero-page files, 4 cross-set duplicates, and 1 misfiled copy, which is 1,380,868. The stage prints this reconciliation by reason; a different total is a finding to explain, not to force.
2. `fileId` is unique among included files.
3. Real gaps (`kind = gap`) match the audit: set 01 13 pages, set 02 9, set 03 436, set 04 96, set 05 2, set 08 19, set 09 51; sets 06, 07, 10, 11, 12 none. The other kinds match the "Expected in this copy" column above.
4. `reports/layer0-summary.md` (committed) gives counts by set and reason, total pages, and the table content hashes.
5. Running the stage twice gives the same content hashes.

Layer 0 needs only the manifest, not the PDFs, so it runs in seconds.

## 9. P0-8 Tests

- `tests/fixtures/make_fixtures.py` generates small synthetic PDFs with PyMuPDF: both header layouts, a quoted message, a page with no text, a file with an image, a non-PDF with a .pdf name, a zero-page PDF, and a tiny manifest describing them. Nothing from the real release is ever placed in `tests/`.
- Phase 0 tests: config validation (including the refuse-to-write-in-data-root check), atomic write and resume (kill mid-run, re-run, same hashes), schema enforcement, layer 0 rules on the fixture manifest, determinism.
- Standing tests added now and extended each phase: every included file is either processed or in an errors table; no stage writes under the data root.
- The 200-PDF gold set stays where it is (`../audit-log/gold-set/`); phase 3 reads it by path from config. Its coding sheets contain header values and are not copied into this folder's tracked files.

## 10. P0-9 Environment report and P0-10 word-extraction pilot

Environment report (`docs/environment-report.md`, generated): OS version, CPU and core count, RAM, free disk on the data and repo drives, Python and R versions, every package with version and license, whether a GPU is visible, and the WSL distributions listed by `wsl -l -v`.

Pilot: on the S-1 sample (same seed, 17,844 files), extract word positions with `page.get_text("words")`, write them to Parquet with the planned `words` schema, and report per data set: seconds per page, rows per page, bytes per row on disk after compression, and the projected run time and disk size for the whole release. The pilot writes to `data/scoping/` and its tables are thrown away; only the report (`reports/word-pilot.md`) is kept.

Decision the pilot feeds: if the projected `words` table is under about 50 GB and a few hours, phase 1 stores it for every set as decided (D2). If it is far larger, Mark chooses between storing it anyway, storing it compressed by line with word offsets, or a two-pass design. The decision is recorded in `scope.md`.

## 11. P0-11 Withdrawn-file check

Phase 0 produces a design note and a pilot, not the full run.

- Find the URL pattern from the download notes in `C:\Users\markg\DOJ_Emails\wget\` (outside the repo; Mark grants read access or pastes the relevant lines). The cookie file in that folder is not copied or committed.
- Pilot: 100 files, one request at a time with a pause, using a request that does not download the file body if the site allows it. Record status code, content length, and whether the site needs the age-gate cookie.
- The note answers: what "still public" means in terms of the response (present and same size; present and different size, which suggests re-redaction; absent); request rate that is polite for 1.38 million checks and how many days that takes; how the run resumes; how results are written to `files.publicStatus` as a new versioned table, not an edit.
- Nothing is sent to the DOJ site beyond these status requests, and no file is re-downloaded in phase 0. Replacing a changed file with the current version is a separate decision for Mark.

## 12. Done when

1. A clean checkout plus the two documented setup commands gives working Python and R environments.
2. `pytest` passes.
3. `data/layer0/` holds `files` and `gaps`; `reports/layer0-summary.md` reconciles every file; R and Python agree on the counts.
4. A killed and resumed run produces the same content hashes as an uninterrupted one.
5. `docs/codebook.md` is generated and lists every layer 0 column with its release tier.
6. `docs/environment-report.md` and `reports/word-pilot.md` exist, and the word-table decision is recorded.
7. `docs/withdrawn-file-check.md` exists with pilot results and a recommended rate.
8. `LICENSE` (AGPL-3.0) and `CHANGELOG.md` are in the folder; the README gives the reading order and the run commands.

## 13. Choices for Mark before or during the build

1. Environment tool: `uv` (recommended) or `venv` with `pip-tools`.
2. Package name: `solo_selenium` is assumed.
3. Whether `reports/layer0-summary.md` may be committed (it holds counts and hashes, no file contents).
4. EFTA00048963: which copy is canonical, once the stage reports both.
5. Backup location for the raw release and for `data/labels/` once labeling starts.

## 14. Handoff notes for the build chat

- Connected folder: `C:\Users\markg\Documents\EFTA_Analysis`. The raw release is at `C:\Users\markg\DOJ_Emails\Downloads` and is not a connected folder; scripts read it on Mark's machine when he runs them.
- Work pattern that has held so far: write the script, test it on synthetic PDFs, hand Mark a `.bat` launcher, read the aggregate output he produces. Outputs that could contain personal data stay in `data/`.
- Check a file's current contents before editing it; `scope.md` has been edited from more than one place.
- Do not open, render, or send to any model the image-only files in sets 01 to 05.
- Ask Mark before anything that contacts the DOJ site.

## 15. Changes in version 0.2

Agreed 2026-12-16 after the documents were checked against the manifest and the audit outputs.

1. `files` is keyed on `dataSet` plus `fileId` (section 7 example, section 8).
2. Gaps are computed over every non-test row per folder, as the audit did (section 8).
3. Acceptance 3 now includes set 04's real 96-page gap; the set 04 artifact is 40,554 pages.
4. Six overlaps, not five; the five in set 09 get their own kind, `consecutiveNumberOverlap`.
5. Set 12 has 20 late-numbered files, not 23.
6. New kind `betweenSets` for the 56 numbers between sets 05 and 06.
7. New column `gaps.kindReason`; `numberingArtifacts` list added to `config.yaml`.
8. The stage prints the manifest hash and stops; it never writes to `config.yaml` (sections 5 and 8).
9. The `dataRoot` key is required, but its path only for stages that open PDFs (section 5).
10. `.bat` launchers use CRLF (section 2).
