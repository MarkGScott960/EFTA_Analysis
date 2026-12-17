# solo-selenium

A rebuild, from the raw DOJ release, of the parsing behind the EFTA_Analysis projects. Started 2026-12-15. This folder is Mark Scott's own work; its results are presented to the rest of the group.

## Goal

One careful parse of the whole DOJ Epstein Files Transparency Act release (all 12 data sets, about 2.73 million pages) into shared, validated tables, so that every later study (networks, topic models, redaction measures, data quality) reads those tables and none has to parse a PDF again.

## Status

Scope agreed (2026-12-16). Phase 0 (foundations) closed 2026-12-17: pinned environments, config, stage runner, layer 0, test harness, word-extraction pilot, and the withdrawn-file design note. Phase 1 (pages) is built and tested on synthetic PDFs (2026-12-17); it has not yet run on the release. Next: the layer 1 pilot, then the full run. See `CHANGELOG.md`.

## Reading order

1. `scope.md`: the overview, rules, layers, phases, release tiers, decisions log. `docs/decisions/` holds one record per review, with the options considered.
2. `scope-decisions.md`: the six detailed decisions (units, measures, validation, identity, message internals, release tiers).
3. `phase-0-spec.md`: the first build step (closed). `phase-1-spec.md`: the next one.
4. `scoping/s1-findings.md` and `scoping/s2-findings.md`: what the raw data looks like.
5. `rebuild-handoff.md`: what the audit handed over (background).

## Setup

Two commands give working Python and R environments on a clean checkout:

1. `launchers\setup-python.bat` (runs `uv sync --locked`): builds `.venv` from `uv.lock`, with Python 3.15, and creates `config.local.yaml` from the example if it is missing. Needs [uv](https://docs.astral.sh/uv/); install it once with `winget install --id=astral-sh.uv -e`.
2. `launchers\setup-r.bat`: builds or restores the `renv` environment (arrow and duckdb). Needs R on PATH.

Deleting `.venv` and running the first command again rebuilds the same environment. Then check `config.local.yaml`: `dataRoot` is the raw release and `workers` is the number of processes.

## Running

Every job has a launcher in `launchers\` that checks what it needs, can be stopped and re-run, and says where its output went. The same commands work by hand as `uv run --locked python -m solo_selenium <command>`.

| Launcher | Does | Output |
|---|---|---|
| `run-tests.bat` | test suite on synthetic PDFs | screen |
| `run-layer0.bat` | layer 0: the frozen file list and the page-numbering breaks | `data\layer0\`, `reports\layer0-summary.md` |
| `check-layer0.bat` | recomputes layer 0 and compares content hashes | screen |
| `check-r-layer0.bat` | R reads layer 0 and must agree with Python | screen |
| `make-codebook.bat` | regenerates the codebook from `schemas\` | `docs\codebook.md` |
| `run-environment-report.bat` | machine and software report | `docs\environment-report.md` |
| `run-layer1-pilot.bat` | rehearsal: the layer 1 stages on the S-1 sample, with a report on time, size, and thresholds | `data\scoping\layer1-pilot\`, `reports\layer1-pilot.md` |
| `run-layer1.bat` | layer 1, read stage: one pass over every readable PDF (one to two hours) | `data\layer1\`, `provenance\runs\` |
| `run-layer1-derive.bat` | layer 1, derive stage: stamps and page measures; opens no PDF | `data\layer1\` |
| `run-protected-pages.bat` | the protected-page list, then the layer 1 summary | `data\layer1\protectedPages\`, `reports\layer1-summary.md` |
| `check-layer1.bat` | recomputes the three layer 1 stages and compares content hashes (as long as the full run) | screen |
| `check-r-layer1.bat` | R reads `pages` and `words` and must agree with Python | screen |
| `run-word-pilot.bat` | word-extraction pilot on the S-1 sample | `data\scoping\word-pilot\`, `reports\word-pilot.md` |
| `run-objects-pilot.bat` | phase 1 scoping: images, drawings, text layer, and render cost on the S-1 sample | `reports\objects-pilot.md` |
| `run-listing-probe.bat` | 2 listing-page requests to the live DOJ site; asks before sending anything | `data\scoping\listing-probe\`, `reports\listing-probe.md` |
| `run-withdrawn-pilot.bat` | 100 status requests to the live DOJ site; asks before sending anything | `data\scoping\withdrawn-pilot\`, `reports\withdrawn-pilot.md` |

Layer 1 order: `run-layer0.bat`, `run-layer1-pilot.bat` (read its report and set the thresholds in `config.yaml`), then `run-layer1.bat`, `run-layer1-derive.bat`, `run-protected-pages.bat`, `check-layer1.bat`.

Committed code. The stages that write layer tables (`layer0`, `layer1-read`, `layer1-derive`, `protected-pages`) run only when `src`, `schemas`, `reference`, `config.yaml`, `pyproject.toml`, and `uv.lock` match the current commit, so every table can be traced to the code that made it. Commit first, then run. For a trial that does not count, add `--provisional` before the command (`python -m solo_selenium --provisional run layer1-read`): every output then goes under `data\provisional` and is never a layer table. Pilots and tests are exempt.

On Linux or macOS the launchers do not apply; run the same commands by hand: `uv sync --locked`, `uv run --locked pytest`, `uv run --locked python -m solo_selenium run <stage>`.

The first run of `run-layer0.bat` prints the manifest's SHA-256 and stops. Paste it into `config.yaml` as `manifestSha256` and run again; from then on layer 0 refuses to run if the manifest changes.

## Layout

- `src/solo_selenium/`: the package. `config.py`, `runner.py`, `io.py`, `ids.py`, `schemas.py`, `register.py` (the text-source register), `protected.py` (the gate every sample passes through), `page_image.py` (the shared page-image function), and `stages/`.
- `reference/`: small committed reference tables. `text-sources.csv` lists every value of `textSource` with its reader, version, and settings.
- `provenance/runs/`: committed copies of the run records of layer stages (hashes and counts only).
- `schemas/`: one YAML file per table. A table is written only if it matches its schema; `docs/codebook.md` is generated from these files.
- `config.yaml`: committed settings that define a run. `config.local.yaml`: git-ignored machine settings.
- `tests/`: the tests and `fixtures/make_fixtures.py`, which makes the synthetic PDFs. No real file is ever placed here.
- `reports/`: committed aggregate outputs. `data/`: git-ignored layer outputs and run records.
- Tables live at `data/<layer>/<table>/v<schemaVersion>/dataSet=<set>/part-<n>.parquet`. Tables that can hold more than one text source (`words`, `pageText`, `stamps`, `pageTextMeasures`) add a folder above the data set: `.../v<schemaVersion>/textSource=<source>/dataSet=<set>/...`. A change in logic or schema is a new version beside the old one.
- Positions in the layer 1 tables are whole numbers in hundredths of a PDF point, on the page as displayed.
- Layer 1 holds everything a PDF offers except the pixels of its images: every object and non-image stream (`pdfObjects`), every text run, word, and character, and every path segment. Decisions and their reasons are in `docs/decisions/`.

## Rules

- The raw release in `C:\Users\markg\DOJ_Emails\Downloads` is read-only. Never modify it.
- Nothing under `data/` is ever committed.
- Redacted identities are never inferred, linked, or recovered.
- All code here is new. `../Email Analysis/` is the old pipeline and a frozen archive: read it, do not edit it or copy from it.
- Mark runs all git commands and all long jobs himself.
- No person and no agentic LLM opens, renders, or is shown a protected page. Every sample, labeling sheet, viewer, and export passes its pages through `solo_selenium.protected.exclude_protected`, and page pixels come only from `solo_selenium.page_image`.

## License

Code in this folder is released under AGPL-3.0 (see `LICENSE`), because PyMuPDF is AGPL or commercial. The MIT license at the repository root covers the rest of the repository. The dataset's license is not yet chosen.
