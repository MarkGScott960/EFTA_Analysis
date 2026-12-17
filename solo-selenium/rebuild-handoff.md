# Rebuild hand-off from the audit

Written 2026-12-15 at audit close. This turns the audit's findings into requirements for the new pipeline. IDs refer to `../audit-log/audit-log-2026-12-15.md`. Nothing here is decided; it is the starting point for scoping.

## Facts about the raw data (measured)

- 1,381,152 files, 209 GB, in `Downloads\Data_Set_00` to `Data_Set_12`. Emails are concentrated in sets 09, 10, 11 (1.37M files); set 08 has some.
- EFTA numbers are per page: file number plus page count equals the next file number.
- Every email PDF is a page image with DOJ's invisible OCR text layer. There are no born-digital PDFs.
- Two main header layouts: "From: value" on one line (sets 08, 09), and label and value on separate lines (sets 10, 11). Seven more variants are listed under "H-02 AI-coder result" in the log.
- 8 files in set 08 are HTML saved as .pdf; 5 PDFs in set 09 have zero pages; set 09 is missing 51 pages in 32 gaps; 271 numbers appear in more than one folder (Data_Set_00 is a 266-file duplicate folder).
- Re-running OCR does not beat DOJ's text layer on headers (H-07). Do not re-OCR by default.
- Sender is fully redacted in roughly 23% to 42% of first emails depending on the set (H-03); 39% in the gold set.
- About 28% of header blocks are quoted or forwarded copies of other messages (H-01).
- A valid email address is visible for only 5% to 37% of senders (H-05), so addresses cannot be the only identity key.

## Requirements by stage

### 1. Inputs
- Build from a frozen file list: `../audit-log/outputs/manifest.csv` has dataset, filename, size, SHA-256, page count for every file (A-04).
- Exclude non-PDF files by signature, not by size (A-01). Exclude Data_Set_00 and resolve the 5 other cross-folder duplicates (A-03).
- Record known gaps in the dataset documentation (A-02, A-05).

### 2. Environment
- Pinned Python and R environments committed on day one (E-02 was fatal last time).
- No hard-coded paths, GPU, or core counts; one config file (E-01, E-03).
- Must run on CPU. Any GPU model needs a recorded source and checksum (E-04).
- Decide whether any third-party code is reused, and attribute it (F-04).

### 3. Extraction
- A layout-aware header parser covering every layout in the gold set (B-01, B-05, B-07).
- The top message and each quoted message are separate records with an explicit type, and a quoted header can never overwrite the top one (B-02, B-03).
- One record per message with a stable ID tied to the EFTA number and page; no in-place overwrite of output; resumable without corruption (B-10).
- Classify document type (email, automated, calendar, fax, other) instead of assuming everything is an email (H-08).
- Redaction recorded per field (none, partial, all) and never filled by inference (B-08, B-09).
- Deduplicate on content with a method that is tested (B-04, H-01).
- Not yet measured anywhere: body text accuracy, attachments, thread reconstruction.

### 4. Names and identity
- UTF-8 everywhere (C-08). Handle "Last, First" and multi-line recipient lists (C-06, B-05).
- Replace the 401 regex rules and the fuzzy pass with a documented, testable resolution method and a measured error rate (C-05, C-07, C-11).
- Keep bare addresses; drop self-loops deliberately, not by accident (C-09).
- Document where the node boundary comes from and who it excludes (H-04).
- Node attributes with real provenance; predicted values labeled as predicted (C-04).

### 5. Network and models
- Edge attributes set by edge ID, never by position (C-01). State whether constraint is weighted (C-02). Handle isolates (D-02).
- Text and code must agree on the estimation window (D-01). Unknown categories must not count as matches (D-03).
- Read `../audit-log/methods-memo.md` before choosing btergm again (H-09).

### 6. Publication
- Schema, codebook, version number, license, and a datasheet for the dataset.
- Work through `../audit-log/governance-checklist.md` before any release: victim pseudonyms, files DOJ later withdrew, the persons list with no license, IRB status.

## Acceptance tests the audit could not finish

- Parser accuracy against the gold set (`../audit-log/gold-set/`). Baselines on readable senders: old pipeline 31%, audit reference parser 86%. Human coding of the gold set is still to do; the AI-coded sheet is a provisional reference only.
- Cross-set duplicate rate (H-01); redaction rates by year including recipients (H-03); boundary exclusion (H-04); non-email share (H-08); redaction detection quality and full-run time (G-5, H-11).

## Open design questions (now Mark's to propose)

- Do quoted and forwarded messages count as emails? (B-03)
- Weighted or unweighted constraint? (C-02)
- Hand-code sex, or predict and report error? (C-04)
- Which estimation window is the headline model? (D-01)
- Is the product the email dataset, the network, or both, and which sets are in scope?

## Reusable audit assets

| Asset | Path |
|---|---|
| File manifest with hashes | `../audit-log/outputs/manifest.csv` (git-ignored, 176 MB) |
| Manifest scripts | `../audit-log/scripts/build_manifest.py`, `analyze_manifest.py` |
| Reference header parser | `../audit-log/scripts/refparse.py` (audit scratch code, not production quality) |
| Gold set, 200 PDFs | `../audit-log/gold-set/` |
| Governance checklist | `../audit-log/governance-checklist.md` |
| Methods memo | `../audit-log/methods-memo.md` |
