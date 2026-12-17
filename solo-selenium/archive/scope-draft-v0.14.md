# Rebuild scope

Draft v0.14, 2026-12-16. Author: Mark Scott. Status: proposal for iteration, nothing built yet.
Ownership (stated 2026-12-16): solo-selenium is Mark Scott's own work. He makes its decisions and holds its code, data, and license. Boaz and Libby are presented with the results; they are not co-authors of this folder and their sign-off is not required anywhere below. Where older text in this file says "the group" decides something, read "Mark."
Starts from `rebuild-handoff.md`. Finding IDs (A-01, H-03, ...) refer to `../audit-log/audit-log-2026-12-15.md`.

## 1. Goal

A measurable, documented, reproducible dataset of the whole DOJ Epstein Files Transparency Act (EFTA) release, parsed once in an analysis-neutral way, so that any later project (email network, other communication networks, topic models, temporal dynamics, redaction measures, image work) reads from the same validated tables instead of running its own extraction.

The standard for the parsing step: as much clean data as possible, and for every field a stated, measured error rate. A field with unknown accuracy is not "clean."

Parse once (decided 2026-12-15). PDF parsing must never be the limit on a future study, for Mark, Boaz, Libby, or anyone else. Studies already in mind include topic models, redaction as an outcome, networks, data quality, missing files, and missing topics, and the list grows daily. So the parse is not designed around a list of studies. It records everything the PDFs offer at the lowest level (section 3a), and studies derive what they need from that.

Audiences (stated 2026-12-15): the general public, researchers, reporters, and lawmakers, across several separate projects. Two consequences. Documentation has to be readable by non-specialists. And because public release is intended, the governance questions in section 6 are design constraints from the start, not a checklist for the end: what each audience may receive has to be decided before the tables are built (section 7a, item 6).

### What changed from the handoff

The handoff scopes an email dataset from sets 08 to 11. This scope covers all sets (01 to 12) and treats email as one product among several. Consequences:

- Extraction is split from analysis. Project-specific choices (do quoted messages count, weighted or unweighted constraint, estimation window, node boundary) move out of the parse and into the product layer. The data keeps every option; each analysis states which it used.
- Completeness has to be reported corpus-wide. The manifest shows 174,034 missing pages in 70 gaps, almost all in set 04 (40,650) and set 12 (125,663), not only the 51 pages in set 09.
- H-07 ("DOJ text layer beats re-OCR") was measured on email headers only. Sets 01 to 08 mostly have no text on page 1 (for example 2,822 of 3,145 files in set 01). Whether those are photographs or untexted scans is unmeasured.

### Non-goals

- No inference of redacted identities, and no recovery of text under redaction boxes (B-09, governance item 4). Redacted means missing.
- No identification of people in photographs.
- No model fitting in this scope. The network models are a downstream project that reads layer 5; see `../audit-log/methods-memo.md` first.
- No edits to `../Email Analysis/` or to the raw release.

## 2. Design principles

1. Raw data is read-only; every table is derived and can be rebuilt from the frozen file list plus pinned code.
2. One row, one stable ID. IDs are built from the EFTA number and page, never from row position (B-10, C-01).
3. Append, never overwrite. Each stage writes a new versioned output; resumable without corruption (B-10).
4. Record, do not decide. Where a choice is analytical, store the information needed for either choice.
5. Missing is typed. Every field distinguishes absent, unreadable, redacted (partial or all), and not applicable.
6. Predicted values are labeled as predicted, with the method and a confidence (C-04).
7. Every layer has an acceptance test against labeled data, and the test result ships with the data.
8. CPU-first. Everything except the isolated Mask R-CNN stage runs on CPU. Any model with weights has a recorded source, training record, and checksum before its output is used (E-03, E-04).
9. Pinned environments and one config file from day one (E-01, E-02).
10. Own work only (decided 2026-12-15). The rebuild relies on the raw DOJ release and on new code written by Mark. The earlier group pipeline (joint work of Mark, Boaz, and Libby) is preliminary work that is read for ideas and not copied. No code, data, name lists, or attributes from any other Epstein-files project. Open-source libraries (a PDF reader, DuckDB, Detectron2) are dependencies, not reliance, and are listed with versions and licenses.
11. Windows first (decided 2026-12-15). Everything runs on Windows from one entry point. The only Linux piece is the Mask R-CNN stage, which Windows code starts through `wsl.exe`; nobody has to open a Linux shell after the one-time environment setup.

## 3. Data layers

Storage proposal: Parquet files, partitioned by data set, queried with DuckDB. Reason: the page table is about 2.73 million rows with long text, which is slow and fragile as CSV (the old `headers.csv` problems in C-08 and C-12 were partly CSV problems). Parquet keeps column types and UTF-8, and is read natively by R (`arrow`, `duckdb`) and Python (`pyarrow`, `duckdb`, `pandas`), so nobody is locked into one language. Small reference tables (codebooks, canonical names) stay as CSV so they diff cleanly in git.

| Layer | Table | One row per | Key fields (camelCase) |
|---|---|---|---|
| 0 | files | file | dataSet, fileName, eftaStart, pageCount, sha256, isPdf, excludeReason, publicStatus, publicStatusCheckedOn |
| 0 | gaps | missing page range | dataSet, eftaFrom, eftaTo, pagesMissing |
| 1 | pages | page | pageId, fileId, pageNum, textLayer, charCount, textQuality, hasImage, imageCoverage |
| 1 | redactionBoxes | detected box | pageId, x0, y0, x1, y1, detector, confidence |
| 2 | documents | document | docId, firstPageId, lastPageId, docType, docTypeConfidence, docTypeMethod |
| 3 | messages | message (top or quoted) | messageId, docId, messageRole, parentMessageId, sentAtUtc, sentAtRaw, tzSource, subject, bodyText, headerLayout, dedupGroupId |
| 3 | messageParties | message x party | messageId, partyRole (from, to, cc, bcc), rawString, displayName, emailAddress, redactionStatus |
| 4 | mentions | name mention in body text | messageId or pageId, span, rawString, entityType |
| 4 | identities | resolved identity | identityId, canonicalName, resolutionMethod, source |
| 4 | identityLinks | raw string to identity | rawString, identityId, matchMethod, matchConfidence |
| 5 | products | see section 4 | |

Notes on specific layers:

- Layer 0. Built from `../audit-log/outputs/manifest.csv`. Excludes Data_Set_00 and non-PDFs by signature (A-01, A-03); resolves the 5 other cross-folder duplicates. `publicStatus` comes from the reconciliation in section 6.
- Layer 1. Text for every page of every set, straight from the DOJ text layer, no re-OCR by default (H-07). `textQuality` is a cheap score (dictionary-word share, symbol share) so low-quality pages can be found and counted. Pages with no text get flagged, not OCRed, until the page-type measurement below says what they are.
- Layer 1, redaction boxes. Two detectors write to the same table and are told apart by the `detector` column: an OpenCV detector (CPU, runs anywhere) and the Mask R-CNN detector from the old pipeline (detectron2, Linux only, so it runs in WSL). The Mask R-CNN stage is isolated: its own pinned environment, reads page images, writes boxes, and nothing else depends on that environment. It is called from Windows: the Windows runner writes a list of page IDs to `data/`, starts the stage with a `wsl.exe` subprocess call, and reads back a Parquet file of boxes plus an exit code and log. The WSL environment is created by one committed setup script. Known cost to measure: WSL reads Windows folders slowly, which matters at this page count. Both are scored on the same labeled box sample and the better one becomes the default. A missing detector fails loudly; no silent fallback (B-08). Detectron2 stays (decided 2026-12-15): it is the group's original approach and the one Boaz wants carried forward.
- Two separate comparisons, not one. Detectron2 Mask R-CNN is an object detector: it finds redaction boxes; it does not read text. So (a) redaction detection compares Mask R-CNN against OpenCV on labeled boxes, and (b) text compares the DOJ text layer against OCR engines (candidates: Tesseract, EasyOCR, which the old pipeline used) on a labeled text sample, extending H-07 beyond email headers. The `textSource` tag in section 3a lets more than one text version be stored.
- Layer 2. Document type is classified, not assumed (H-08): email, automated mail, calendar, fax, phone message, text log, legal filing, photo or image-only, form, other. The list is a starting guess. Which non-email channels exist is not known, so the coded document-type sample is what discovers and finalizes the categories.
- Layer 3. The top message and each quoted or forwarded message are separate records with `messageRole`; a quoted header can never overwrite the top one (B-02, B-03). Timestamps are parsed and normalized to UTC with the original string kept, which is also what content dedup needs (H-01). `bodyText` is the message's own text, not whole-page text cut at 5,000 characters (B-11, H-12).
- Layer 4. Replaces the 401 regex rules and fuzzy pass (C-05, C-07, C-11) with a resolution method that is documented, testable, and has a measured error rate. Email addresses are one key among several, since only 5% to 37% of senders show one (H-05). Placeholders ("minor victim-1", "mr. jones") never become identities (H-04).

## 3a. Parse-once standard: what is captured

Rule: if PyMuPDF (or whichever PDF library is pinned) can read it from the file without interpretation, it is stored, whether or not any current product uses it. Interpretation (is this an email, who is this person) happens in later layers and can be redone without touching a PDF.

| Level | Captured | Why a future study might need it |
|---|---|---|
| File | size, SHA-256, PDF version, producer, creator, creation and modification dates, page count, encryption flag | data quality, production history, how DOJ processed each set |
| Page | width, height, rotation, full text, character and word counts, text-quality score, Bates number read from the page next to the number expected from the file name | completeness, missing pages, page-level anything |
| Word | every word with its box (x0, y0, x1, y1), block, line, and reading order | layout-aware header parsing, per-field redaction, tables and forms, any future parser |
| Image | every embedded image: position, pixel size, color space, content hash | photo inventory, duplicate images, scan quality |
| Annotation, link, vector drawing | type, position, fill | redactions drawn as shapes, stamps, markup |
| Page pixels (derived) | perceptual hash, dark-pixel share, redaction boxes from each detector | duplicate pages, redaction measures |
| Text source | each text row tagged `dojLayer` or the OCR engine that produced it | comparing or replacing text without losing the original |

Extending later: a new measurement is a new table keyed by `pageId` or `fileId`, with its own version. Existing tables are never edited in place, so earlier studies stay reproducible.

Honest limit: this removes the need to re-parse text and structure. It does not remove the need to look at pixels. A study that needs page images (a new redaction detector, image classification) renders them from the raw PDFs through one shared render function keyed by `pageId`, with fixed resolution settings. Storing every rendered page would roughly duplicate the 209 GB release. Decided 2026-12-15: reduced-size page images are not stored either; re-rendering for image work is acceptable.

Size: a word-level table is the big one. Scoping step S-1 measures words per page so it can be sized before it is built.

## 3b. Redaction detector benchmark

Decided 2026-12-16: every credible detector gets a test, on the same labeled pages (sample V4 in `scope-decisions.md`), with the same metrics (box precision and recall at IoU 0.5, error in redacted area share, seconds per page, hardware needed). The benchmark is a product in its own right and a possible paper.

| Candidate | Kind | Source | Status |
|---|---|---|---|
| Own Mask R-CNN (Detectron2), trained on own labels | trained here | this project | to build; the project's detector if it wins |
| Own OpenCV detector | rules | this project | to build; baseline and fallback |
| van Heusden, Meijer, Marx Mask R-CNN | published model | github.com/RubenvanHeusden/NeuralRedactedTextDetection | check for weights and license; probable origin of the old `model_final.pth` |
| Mask2Former from the same paper | published model | same | check for weights and license |
| Edact-Ray (Bland et al.) | rules | cited in that paper | locate code and license |
| strickvl redaction detector | published model | Hugging Face | check that it still runs, and its license |
| Zero-shot vision-language model | prompted model | approach from Ates and Graus (CEUR workshop paper) | optional; cost per page may rule out anything beyond the sample |

Rules: an outside model is tested only if its license allows; it is a comparison row, never the project's detector (principle 10); the labeled pages it is scored on are never used to train the project's own model; each row records the exact version or checksum tested.

## 4. Products (layer 5)

Each product is a script that reads layers 0 to 4 and writes a small, documented output. None of them changes the layers.

| Product | Built from | Status of design |
|---|---|---|
| Corpus description: counts by set, document type, year; completeness and gap report | 0, 1, 2 | ready to specify |
| Email network: sender to recipient edge list, timestamped | 3, 4 | ready to specify |
| Quoted and forwarded chain network, as its own tie type | 3, 4 | needs timestamp-normalized matching (H-01) |
| CC and co-recipient networks, roles kept distinct | 3, 4 | ready to specify |
| Non-email channel networks: fax, calendar, phone message, text log | 2, 3, 4 | needs per-type parsers; size unknown until layer 2 exists |
| Mention network: people named in bodies | 3, 4 | needs entity extraction and its own error measure |
| Topic-model corpus: deduplicated bodies with quoted text stripped | 3 | needs body-text accuracy measured first |
| Temporal series: volume by actor, type, period | 2, 3 | ready to specify |
| Redaction measures: area and count per page; per-field redaction status | 1, 3 | needs detector validation |
| Image work | 1 | deferred, see section 8 |

## 5. Validation

Reference labels: the AI-coded gold sheet (`../audit-log/gold-set/coding-sheet-agent.csv`) is the only reference for now. Every accuracy number produced against it is labeled provisional until human coding exists. This is a known weakness: the reference has its own unmeasured error, and a parser tuned against it can inherit that error.

The existing gold set is 200 PDFs and covers header fields. The wider scope needs more labeled samples, each small and stratified by data set:

| Sample | Tests | Exists? |
|---|---|---|
| 200-PDF header gold set | sender, recipients, date, subject, layout, quoted blocks | yes, AI-coded |
| Document-type sample, all 12 sets | layer 2 classifier | no |
| Page-type sample for no-text pages | photo vs. untexted scan; decides whether any OCR is needed | no |
| Redaction-box sample | detector precision and recall | no |
| Body-text sample | body boundary and text accuracy | no |
| Identity-resolution sample | false merges and missed merges | no |

Proposed acceptance targets (to be argued, not decided): sender on readable senders at or above 95% (baselines: old pipeline 31%, audit reference parser 86%); zero cases of a quoted header overwriting a top header; every file in the frozen list accounted for in layer 1 (processed or excluded with a reason).

## 6. Governance built into the pipeline

- Withdrawn files (decided 2026-12-15): reconcile every file number against what DOJ currently publishes, record `publicStatus` and the check date per file, and exclude files no longer public from anything shared. The local copy was fetched February 12 to March 28, 2026, while takedowns were under way (governance item 2). Method is open: about 1.38 million status checks against the DOJ site need a polite, resumable, rate-limited design, and the result is only true as of its check date.
- Image-only files are never opened by a person in the course of this work; page-type handling is automated and aggregate (governance item 10).
- The third-party persons list (`epstein-persons-2026-04-23.csv`, and `NodeAttributes.csv` built on it) is excluded for good under principle 10, whatever its license. `CleanNames.csv` is excluded as an input too: 1,646 of its 2,016 names come from that list (H-04). It can still be read as a record of what the old project did.
- IRB (decided 2026-12-15): no review is being sought. This is a personal and portfolio project run on best practice and the authors' own ethical judgment. The cost of that choice is recorded in `scope-decisions.md` D6.
- Public release is a reduced tier (decided 2026-12-15); contents proposed in `scope-decisions.md` D6.
- Still to decide (Mark), not settled in this scope: IRB determination, naming rules for outputs, storage and sharing of extraction output, retention. See `../audit-log/governance-checklist.md`.

## 7. Phases

| Phase | Delivers | Depends on |
|---|---|---|
| S. Scoping | S-1 corpus profile; the six decisions in section 7a written down | nothing |
| 0. Foundations | pinned Python and R environments, config file, folder layout, frozen file list with exclusions, test folder seeded with the gold set | nothing |
| 1. Pages | layer 1 text and page features for all sets; completeness report | 0 |
| 2. Documents | coded document-type sample; classifier; layer 2 | 1 |
| 3. Messages | layout-aware header parser, quoted-message records, timestamps, bodies, dedup; layer 3 | 2 |
| 4. Redaction | labeled box sample; OpenCV and Mask R-CNN detectors compared on it; boxes; per-field redaction status | 1, 3 |
| 5. Entities | mention extraction; identity resolution with measured error; layer 4 | 3 |
| 6. Products | section 4 outputs, in the order Mark wants them | 3, 5 |
| 7. Publication | schema, codebook, datasheet, version, license | all, plus governance answers |

There is no deadline. Phases are ordered by dependency, not by date, and each one ends at its acceptance test.

Public-status reconciliation runs alongside from phase 0 because it is slow. Run-time basis from H-11: text extraction for all pages is under 2 hours parallelized on Mark's machine; rendering plus OpenCV detection is a few hours for email pages. Mark runs long jobs himself.

## 7a. Decisions required before build

Decided 2026-12-15: all six are settled before phase 0 starts. Scoping may run read-only scripts; they live in `scoping/` and write to `data/scoping/`.

Update 2026-12-15: S-1 has run (`scoping/s1-findings.md`), and each decision now has a written proposal in `scope-decisions.md` (D1 to D6). The status column below is superseded by the table at the top of that file. Where `scope-decisions.md` and the layer table in section 3 differ (segments as the document unit, the time fields, attachment names), `scope-decisions.md` is the newer text; section 3 is brought into line once the proposals are accepted.

| # | Decision | What settles it | Status |
|---|---|---|---|
| 1 | The document unit: is a file one document, can a file hold several, are attachments separate files | S-1 sections 5 and 6, then a written rule | waiting on S-1 |
| 2 | The measures catalog: every variable per file, page, document, message, and actor, with definition and unit; whether reduced page images are stored | S-1 sections 2, 3, 9 for what is available; then drafting | waiting on S-1 |
| 3 | Validation design: sample sizes, strata, metrics, and the pass or fail rule for each labeled sample | drafting; S-1 gives the strata sizes | open |
| 4 | Identity and node boundary from the corpus alone | drafting; needs a look at real name strings after a first parse of a sample | open |
| 5 | Message internals: threads, attachments, signatures, body boundaries, time zones | S-1 sections 6 and 7, then drafting | waiting on S-1 |
| 6 | Release tiers: what is private working data, what collaborators get, what each public audience gets, and how quarantined files flow through each | discussion; touches IRB and the advisor | open |

Known from the manifest already (all files, not a sample): most files are short, but long files hold a large share of the pages.

| Set | Files | 1 page | 2 to 5 | 6 to 20 | 21 to 100 | Over 100 | Longest file (pages) | Share of pages in files over 20 pages |
|---|---|---|---|---|---|---|---|---|
| 08 | 10,563 | 62.5% | 30.7% | 5.4% | 1.2% | 0.12% | 1,060 | 27.8% |
| 09 | 531,251 | 67.6% | 28.6% | 2.9% | 0.8% | 0.12% | 3,927 | 26.2% |
| 10 | 503,154 | 79.3% | 18.2% | 2.0% | 0.5% | 0.06% | 9,824 | 24.2% |
| 11 | 331,659 | 73.3% | 25.0% | 1.6% | 0.1% | 0.02% | 688 | 5.0% |

Sets 01 and 05 are entirely one-page files; sets 03, 04, 06, 07, and 12 are few files with 80% to 91% of their pages in files over 20 pages. A file of several thousand pages is unlikely to be one document, so "one file, one document" cannot be assumed.

## 8. Open questions

1. Image scope (deferred 2026-12-15). Candidates: page-type classification, embedded-image inventory, coarse scene or object tags. Page-type classification is needed anyway for the no-text pages in section 5.
2. Mask R-CNN provenance. Decided 2026-12-16: train a new Detectron2 model on boxes labeled in this project, and test published weights against it. Probable source of the old file, found 2026-12-16: van Heusden, Meijer, and Marx, "Redacted text detection using neural image segmentation methods" (IJDAR, 2025; article CC BY 4.0), code and data at github.com/RubenvanHeusden/NeuralRedactedTextDetection. Their model is a Detectron2 Mask R-CNN with a ResNeXt-101-32x8d FPN backbone and one class, which is exactly how `core.py` loads `model_final.pth`. SHA-256 of our `model_final.pth`, recorded 2026-12-16: 8e57593393c68bab5080bf8d5f7948d1951e3a74b892b768d9d5fcda3739817f. Not confirmed: whether that repository distributes a weights file, whether its checksum matches ours, and the license of the code and data (not stated on the article page). Their training data is Dutch FOIA scans with black, gray, colored, and border-only redactions, so expect a domain gap. Other public candidate for comparison: strickvl/redaction-detector on Hugging Face (an object detector trained on US FOIA pages; a personal project, its demo was not running when checked). Any outside model is a comparison row in the results, never the project's detector, and is used only if its license allows. Earlier notes follow. Update 2026-12-16: Mark reports the weights were downloaded from online; the exact source, author, license, and training data are not recorded. Under principle 10 they are therefore someone else's work and cannot be the project's detector or be described as the group's method. Proposal: keep Detectron2, train a new model on redaction boxes labeled in this project, and use the downloaded weights at most as a comparison if their source and license can be found. Earlier note follows. Mask R-CNN provenance: unknown as of 2026-12-15. `weights/model_final.pth` (430 MB) has no source, checksum, or training record (E-04), and the environment that ran it is gone (G-5). `core.py` loads it as a detectron2 `mask_rcnn_X_101_32x8d_FPN_3x` model with one class. To ask Boaz and Libby: who trained it, on what labeled pages, and do the labels exist? Until answered it cannot be called the group's own work under principle 10. Fallback that satisfies principle 10 either way: label redaction boxes in this project and train a new model from the standard pretrained Detectron2 backbone, which also makes the method reproducible. Detectron2 is kept by decision (2026-12-15), so the WSL stage stays. For the record only: torchvision's Mask R-CNN installs on native Windows and would be the route if the Linux stage ever became a blocker.
3. Third-party code: closed by principle 10. Background: `Epstein-Pipeline-main` in WSL was a copy of the public project stonesalltheway1/Epstein-Pipeline, which Boaz looked at but says he did not use. However, the header of `core.py` states that the file combines the group's pipeline with "Epstein Pipeline enhancements" (multi-backend OCR, hybrid NER, 3-pass dedup, redaction recovery), so `core.py` cannot be assumed to be purely group work (F-04). Rule for the rebuild: all code is written new. From the old files, only the parts the header marks as the group's own (email parsing, redaction detection) are consulted, and for ideas, not copied text. None of the listed enhancements carry over.
3a. License of the group's own code. The earlier pipeline (`epstein_pipeline`, `epstein_v2`, `epstein_v3`) is joint work of three people with no license chosen, while the repo LICENSE is MIT in Mark's name only (F-03). No obstacle while the repo is private and group-only; before anything is published the three authors agree on a license and copyright line.
4. Backup for `data/`. Layer outputs now exist on one machine only (governance item 7). Where does a second copy live?
5. Identity resolution and node boundary, now built from the corpus alone (principle 10). Likely shape: identities resolved from the strings and addresses in layer 3, a volume-based boundary (every identity with at least k messages, H-04 option 2), and attributes only from documented sources. Needs its own design pass.
5a. PDF library license. Decided 2026-12-16: keep PyMuPDF. It is offered under the AGPL or a commercial license, so the solo-selenium code is to be released under AGPL-3.0; the dataset's license is a separate choice. Because all solo-selenium code is written new by Mark, the license is his alone to set, in a LICENSE file inside this folder. The repo-root LICENSE and the older `Email Analysis/` code are a separate matter (3a) and do not block this folder. Earlier note: PyMuPDF, used by the old pipeline and the audit scripts, is AGPL-licensed as far as I know, which can constrain the license of a published pipeline that depends on it. Check before phase 0 pins it; pypdfium2 is a permissively licensed alternative to test for speed and text-layer parity.
6. Sex coding: hand-code or predict and report error (C-04)? Belongs to the network product, not the parse.
7. Folder name. Decided 2026-12-16: `solo-selenium` stays.
8. Text under redactions. News reports on this release say some redactions could be defeated by selecting and copying text, meaning the hidden text layer can hold words that sit under a redaction box. Not measured for our sets. Because the parse reads that text layer, a word whose box overlaps a detected redaction box must be flagged (`underRedaction`), kept out of message fields, bodies, and every tier above 1, and counted. This needs the redaction boxes first, so it is a phase 4 acceptance check; until then text in tier 1 is treated as possibly containing redacted content.

Note on data location (decided 2026-12-15). Layer outputs live in `solo-selenium/data/`, which is git-ignored by a `data/` rule in the repo `.gitignore` (the rule matches a `data/` folder at any level, so it survives renaming `solo-selenium`). Only code, codebooks, reports, and aggregate metrics are committed. Reasons this matters even in a private repo: GitHub rejects files over 100 MB and the page table is a few GB (H-11); and git history is permanent, so text from a file DOJ later withdrew could not be removed from history or from collaborators' clones once committed. Sharing data with the group is a separate, deliberate step.

## 9. Decisions log

| Date | Decision |
|---|---|
| 2026-12-15 | Scope is the whole release, parsed analysis-neutrally; email is one product. |
| 2026-12-15 | Networks to support: sender to recipient, quoted and forwarded chains, CC and co-recipient, non-email channels, mentions. |
| 2026-12-15 | Withdrawn files: reconcile against the live DOJ site and quarantine. |
| 2026-12-15 | Reference labels: AI-coded only for now; all accuracy figures provisional. |
| 2026-12-15 | Image recognition: deferred. |
| 2026-12-15 | No deadline; phases ordered by dependency. |
| 2026-12-15 | Non-email channels are discovered from the document-type sample, not assumed. |
| 2026-12-15 | Mask R-CNN redaction detection stays in scope as an isolated WSL stage, compared against OpenCV on labeled boxes. |
| 2026-12-15 | (Superseded same day) Reuse of earlier pipeline code is acceptable with attribution. |
| 2026-12-15 | Layer outputs live in `solo-selenium/data/`, git-ignored; never committed. |
| 2026-12-15 | Own work only: no code or data from other Epstein-files projects; persons list and CleanNames.csv excluded as inputs; all code written new. |
| 2026-12-15 | Windows first; the Mask R-CNN stage runs in WSL and is called from Windows code. |
| 2026-12-15 | Detectron2 Mask R-CNN is kept; redaction detectors and text sources are compared as two separate tests. |
| 2026-12-15 | Parse once: capture everything the PDFs offer at word and page level so no study has to re-parse. |
| 2026-12-15 | Audiences include the general public, researchers, reporters, and lawmakers; release tiers are designed up front. |
| 2026-12-15 | All six scope decisions (section 7a) are settled before building; scoping may run read-only scripts. |
| 2026-12-15 | The general public gets a reduced version of the data. |
| 2026-12-15 | No IRB review sought; best practice and the authors' judgment govern. |
| 2026-12-15 | Rendered page images are not stored; image studies re-render from the PDFs. |
| 2026-12-16 | A research tier exists: people are index numbers, re-identification with effort is an accepted and stated limit. |
| 2026-12-16 | Naming is pseudonymous by default with case-by-case exceptions, each logged. |
| 2026-12-16 | Validation targets raised (see `scope-decisions.md` D3); disagreements with the AI-coded reference are adjudicated by a person. |
| 2026-12-16 | Scoping step S-2 (name-string shapes, aggregate output only) approved. |
| 2026-12-16 | Who-sent-to-whom links are in the research tier only. No message text in the research tier at first. |
| 2026-12-16 | Mark adjudicates disagreements between the parser and the AI-coded reference. |
| 2026-12-16 | S-2 run; identity resolution (D4) proposed in `scope-decisions.md`. |
| 2026-12-16 | Hand review of the identities carrying 80% of party strings is accepted (D4 step 3). |
| 2026-12-16 | New downstream project folder `../redaction-analysis/` (redaction as covariate and outcome). |
| 2026-12-16 | Redacted-author detection dropped; redacted identities are never inferred or linked. |
| 2026-12-16 | D1 to D5 accepted as written in `scope-decisions.md`. |
| 2026-12-16 | Train a new Detectron2 redaction model on own labels; compare against published weights. |
| 2026-12-16 | Keep PyMuPDF; pipeline code to be AGPL-3.0. Folder name `solo-selenium` stays. |
| 2026-12-16 | Redaction detection becomes a benchmark: every credible published detector gets a test on the same labeled pages, not only Mask R-CNN and OpenCV. |
| 2026-12-16 | Ownership: solo-selenium is Mark's own work; Boaz and Libby are presented with results and do not sign off on its decisions. The working tier is Mark only. |
