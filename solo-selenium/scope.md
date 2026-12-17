# Rebuild scope

Version 1.1, 2026-12-17. Author and owner: Mark Scott. Status: scope agreed; phase 0 closed 2026-12-17; phase 1 built, not yet run on the release. Version 1.1 applies the rulings of the phase 1 review (`docs/decisions/2026-12-17-phase-1-review.md`).

This file is the overview. The detailed decisions are in `scope-decisions.md` (D1 to D6), the evidence is in `scoping/s1-findings.md` and `scoping/s2-findings.md`, and the first build step is in `phase-0-spec.md`. Finding IDs such as A-01 or H-03 refer to `../audit-log/audit-log-2026-12-15.md`. Earlier drafts of this file are in `archive/`.

## 1. What this is

One careful parse of the whole DOJ Epstein Files Transparency Act (EFTA) release into shared, validated tables, so that every later study reads those tables and none has to parse a PDF again.

- Whole release: 1,380,886 files outside the test folder, about 2.73 million pages, data sets 01 to 12. Email is one product among several, not the frame.
- Parse once: the parse records everything the PDFs offer at the lowest level (section 4): every object of each PDF and every character of its text layer, and everything but the pixels of its images. With the tables and a copy of the DOJ file a PDF can be written again exactly (decided 2026-12-17). It is not designed around a list of studies, because the list grows daily: topic models, redaction as an outcome, networks, data quality, missing files, missing topics.
- Measured: a field is "clean" only when it ships with a measured error rate.
- Audiences: the general public, researchers, reporters, and lawmakers, across several separate projects. Documentation must be readable by non-specialists, and what each audience receives is fixed before the tables are built (section 9).

Ownership: solo-selenium is Mark Scott's own work. He makes its decisions and holds its code, data, and license. Boaz and Libby are presented with the results. The earlier group pipeline in `../Email Analysis/` is joint work of the three and is read for ideas only.

There is no deadline. Work is continuous, and Mark runs long jobs and all git commands himself.

## 2. Non-goals

- No inference, linking, or grouping of redacted identities, and no recovery of text under redaction boxes. Redacted means missing. (A proposal to label redacted authors "unknown 1, unknown 2" was dropped on 2026-12-16 for this reason.)
- No identification of people in photographs. Image-only pages, in any data set, are kept on a curated list and are never opened by a person or by an agentic LLM; local OCR engines and detectors may read them (decided 2026-12-17; `phase-1-spec.md` section 6).
- No model fitting. Network models and other analyses are downstream projects that read the product layer; see `../audit-log/methods-memo.md` first.
- No stored page images (confirmed 2026-12-17: the files are public, and the stored hashes let anyone verify a copy). Image studies re-render from the PDFs through one shared function.
- No edits to `../Email Analysis/` or to the raw release.

## 3. Principles

1. Raw data is read-only. Every table is derived and can be rebuilt from the frozen file list plus pinned code.
2. One row, one stable ID, built from the EFTA number and page, never from row position (B-10, C-01). Segment and message IDs are anchored to a page and a position on it, not to an order that a parser version can change (decided 2026-12-17).
3. Append, never overwrite. A new measurement is a new versioned table; existing tables are not edited in place. Stages are resumable without corruption (B-10).
4. Record, do not decide. Analytical choices (do quoted messages count, where a network boundary sits, which time zone to assume) belong to products. The layers keep what every choice needs.
5. Missing is typed: absent, unreadable, redacted (partial or all), not applicable.
6. Predicted values are labeled predicted, with method and confidence (C-04).
7. Every layer has an acceptance test against labeled data, and the result ships with the data.
8. Pinned environments and one config file from day one; no hard-coded paths, core counts, or GPU assumptions (E-01, E-02, E-03).
9. Own work only. The work relies on no other Epstein-files project: no code, data, name lists, or attributes from any of them. Open-source libraries are dependencies and are listed with versions and licenses. The limit on outside work applies to work that cannot be used freely or redone easily: such work may be tested as a comparison row, never used as the project's own (E-04). Freely licensed tools that anyone can re-run, such as open-source OCR engines, may be used, with version and license recorded.
10. Windows first. Everything runs on Windows from one entry point. The one Linux piece is the Detectron2 stage, which Windows code starts through `wsl.exe`.
11. Everything on CPU except that isolated stage.

## 4. Layers

Storage: Parquet files partitioned by data set, queried with DuckDB, readable from both R (`arrow`, `duckdb`) and Python. Small reference tables stay CSV so they diff in git. All layer outputs live in `data/`, which is git-ignored and never committed: they contain personal data, the files are too large for GitHub, and git history cannot be cleaned if DOJ later withdraws a file.

| Layer | Table | One row per | Holds |
|---|---|---|---|
| 0 | files | PDF | data set, file name, first EFTA number, page count, size, SHA-256, exclusion reason, neighbors |
| 0 | publicStatus | file per check of the DOJ site | status and check date (its own table since 2026-12-17) |
| 0 | gaps | break in page numbering | data set, range, pages missing, kind (gap, numbering artifact, overlap, consecutive-number overlap, between sets), reason for each numbering artifact |
| 1 | fileMetadata, pdfObjects | file; object of a PDF | hashes as read; every object and every stream that is not a picture |
| 1 | pages, pageText | page; page per text source | size, rotation, paint order, counts as read; the page's text |
| 1 | spans, words, chars | text run, word, character, per text source (DOJ layer or an OCR engine) | text, box, font, visibility |
| 1 | images, imagePaints, drawings, drawingItems, annotations | embedded object | position, size, type, hash, geometry |
| 1 | stamps, pageTextMeasures, pageObjectMeasures | derived, with thresholds from config | the EFTA stamp vs. expected, text counts and quality proxy, image coverage |
| 1 | protectedPages | page no person and no agentic LLM may see | reason, definition version |
| 1 | redactionBoxes | detected box | box, detector, confidence |
| 2 | segments | item inside a file | page span, document type, confidence, language |
| 3 | messages | email header block (top-level, quoted, or forwarded) | role, parent, raw and local time, zone-known flag, subject, own body text, layout, attachment names, dedup group |
| 3 | parties | message x sender or recipient | role, raw string, name, address, organization tag, content class, redaction status |
| 4 | mentions | name in body text | position, raw string, type |
| 4 | identities, identityLinks, linkCandidates | resolved identity; string-to-identity link | type, canonical name, match level and evidence, hand-review flag |
| 5 | products | varies | section 7 |

The full variable list with definitions is `scope-decisions.md` D2. Points that shape everything else:

- Units (D1): file, page, segment, message. A file is never split or merged. One file is one segment unless a tested rule says otherwise; the candidate rule (a later page that opens with an email header starts a new segment) waits on a 100-file coded sample. Attachments are stored as names only.
- Page identity: the key is file plus page number. The EFTA page number is stored and is expected to be unique, but six files have more pages than the distance to the next file number (G-2), so it is checked, not assumed. Five are in set 09, where the next file's number is exactly one higher although the file has several pages; one is in set 08, where the next number belongs to a non-PDF file.
- Time (D5): most header dates carry no time zone (62% to 98% outside set 09). Local time and a zone-known flag are stored; UTC only when an offset is printed. No zone is assumed in the layers.
- Quoted messages are separate records and can never overwrite a top-level header (B-02). They carry 64% of sender strings in set 08 and 79% in set 12, so every count is kept separately for top-level and quoted.
- Parties (D4): strings are cleaned by tested rules, linked by address and name in descending strength, and the identities carrying 80% of strings are reviewed by hand. Single-word strings, organization-tag-only strings, and blanks are never resolved. No network boundary is built in.
- Document type is discovered from a coded sample, not assumed. Formats already seen: calendar entries, travel itineraries, legal transcripts, police and phone records, financial statements, network logs, personnel-style forms.
- Words under a redaction box: news reports say some redactions in this release could be defeated by copying text. A word whose box overlaps a detected redaction box is flagged, kept out of message fields and bodies, excluded from tiers 2 and 3, and counted. Until redaction boxes exist, working-tier text is treated as possibly containing redacted content. Phase 3 runs before the boxes exist (ruled 2026-12-17): every layer 3 field stores the keys of the words it was built from, so phase 4 can blank flagged fields in a new version, and the word flag is required before phase 5 and before any release.

## 5. What is known about the raw data

- Emails are in sets 08 to 12 (set 12: 53% of its 175 files) with a few in set 04. Sets 01, 02, and 05 are mostly photographs; 82% to 87% of pages in sets 01 and 02 have no text.
- Every page read in the S-1 sample carries its expected EFTA number in the text layer.
- In the pilots (79,421 pages, 3% of the release) every page image is 96 dpi (about 816 by 1,056 pixels, 8-bit gray or indexed), and all but 127 pages have exactly one; any OCR run on this copy works from that resolution. The image sits at the top left of the page, above a band of at least 18 points that holds the stamp, and a white path is drawn after it. Figures for set 04 from S-1 and the pilots include the excluded copy of EFTA00048963 and are to be re-read from layer 1.
- No file is laid out for fast web viewing, yet nearly every file has two or three end-of-file markers: files were saved again once or twice after they were first written. What each save changed is not known. Only the latest save is read (layer 1 pilot).
- Pages are images with a hidden OCR text layer. There are no annotations and no redaction-shaped vector rectangles: redactions are in the pixels. PDF metadata is blank.
- Excluded inputs: Data_Set_00 (a 266-file test copy), 8 HTML files saved as .pdf in set 08, and 5 zero-page PDFs in set 09. Four files sit in both set 10 and set 11, and EFTA00048963 is in sets 04 and 09 with different sizes (A-03).
- Completeness. Correction to earlier drafts of this scope, which reported 174,034 missing pages: that manifest total includes numbering artifacts. Set 04's 40,650 is 40,554 from the misfiled EFTA00048963 plus a real 96-page gap, set 12's 125,663 is a jump to 20 late-numbered files, and set 11's 7,191 is the four files that belong to set 10's range. Real gaps are small: set 01 13 pages, set 02 9, set 03 436, set 04 96, set 05 2, set 08 19, set 09 51; sets 06, 07, 10, 11 are complete, and set 12 has no gap apart from the jump. Between sets, 56 numbers (EFTA00008529 to EFTA00008584, after set 05 and before set 06) are in no folder; every other set boundary is contiguous. Whether anything exists inside the set 12 jump cannot be told from this copy.
- The copy was downloaded February 12 to March 28, 2026, while DOJ was withdrawing and re-redacting files.
- Long files hold about a quarter of all pages in sets 08 to 10 and are mostly not email (77% to 80% have no header).

## 6. Redaction detector benchmark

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

Rules: an outside model is tested only if its license allows; one that cannot be used freely or redone easily is a comparison row only, while a freely licensed one may become the project's detector if it wins (principle 9, as clarified 2026-12-17); the labeled pages it is scored on are never used to train the project's own model; each row records the exact version or checksum tested.

## 7. Products

Each product is a script that reads the layers and writes a small documented output. None changes a layer.

| Product | Reads |
|---|---|
| Corpus description: counts by set, document type, year; completeness report | 0, 1, 2 |
| Email network: sender-to-recipient edges with local time | 3, 4 |
| Quoted and forwarded chain network, as its own tie type | 3, 4 |
| CC and co-recipient networks, roles kept distinct | 3, 4 |
| Non-email channel networks, per document type | 2, 3, 4 |
| Mention network: people named in bodies | 3, 4 |
| Topic-model corpus: deduplicated bodies, quoted text separated | 3 |
| Temporal series by actor, type, period | 2, 3 |
| Redaction measures: per page, per field, by organization tag; redaction as covariate and outcome (`../redaction-analysis/`) | 1, 3 |
| Redaction detector benchmark | 1 |
| Image work | deferred |

## 8. Validation

Detail in `scope-decisions.md` D3.

- Nine labeled samples, about 5,700 items, stratified by data set, each split into a development part and a test part before any parser work. Test parts hold at least 400 items; V3, V4, and V5 are 200 development and 400 test. The test part is scored, never tuned on, and a quarter of it stays sealed until release.
- Targets: sender and date 98%; recipients, subject, document type, redaction boxes, body boundaries 95%; identity merges and deduplication 99% precision; per-field redaction status 98%.
- Pass rule: measured rate at or above target, with the lower end of the 95% interval no more than 3 points below. Intervals use weights by data set and resampling by file. A field that misses still ships, flagged with its measured rate. A parser whose true accuracy equals the target passes about half the time.
- Reference labels are AI-coded for now and every figure says so. Mark adjudicates each disagreement between parser and reference against the page, blind to which value is whose, which also measures the reference's own error. A random 100 agreements per sample are adjudicated too, which measures the errors the two share.
- Page kind is validated only on pages that are not protected, in every set, and ships unvalidated for protected pages.
- Standing tests that need no sample: every file in the frozen list is processed or excluded with a reason; stamps match expected numbers; no quoted header overwrites a top header; re-running a stage on the same input gives the same output.

## 9. Governance and release

Detail in `scope-decisions.md` D6. No IRB review is being sought; this is a personal and portfolio project run on best practice and Mark's own ethical judgment. The cost of that choice: a university or journal may ask for a determination later, and it is easier to get before a release than after.

Hosted models (decided 2026-12-17). Nothing from the release is sent to a hosted model or service, with one exception: Claude (Anthropic) may be sent the text and the page images of pages that pass the protected-page gate. Nothing is sent until the protected-page definition is final (version 1), and the model version and prompt are recorded for every use, as a text source is. A protected page is never sent to any model or shown to any person. An "agentic LLM" is any language model that a person converses with or that chooses its own actions, hosted or local, Claude included; a local OCR engine or detector run as a fixed batch is not one.

| Tier | Who | Contents |
|---|---|---|
| 0. Raw | Mark | the release as downloaded; the list of withdrawn files |
| 1. Working | Mark | all layers, including text, names, and addresses; local only |
| 2. Research | researchers and reporters, on request, under short terms of use | message tables with people as random index numbers, including who-sent-to-whom links; no names, addresses, or text |
| 3. Public | anyone | file and page measures, message counts, redaction metrics, aggregates, codebook, code; no links, names, addresses, or text |

- Withdrawn files: every file number is checked against what DOJ currently publishes; status and check date are stored; files no longer public are removed from tiers 2 and 3, and the check is repeated before each release.
- Naming: pseudonymous by default. An exception covers one product and requires all of: a public figure in a public role; the analysis cannot be reported without the name; the file is still published; the person is not a victim; the exception is logged before release.
- Never above tier 1: body text and subjects, text of non-email documents (some hold dates of birth, medical details, account numbers), victim placeholders, anything flagged as under a redaction box.
- Stated limits: index numbers in tables keyed by EFTA number are not anonymous, because the files are public. Unredacted victim names cannot be found automatically; the safeguard is a protected list of what a reviewer happens to see, plus the withdrawn-file check.
- Code license: PyMuPDF is AGPL or commercial, so the solo-selenium code is released under AGPL-3.0 with a license file in this folder. The dataset's license is a separate choice, still to make.
- Excluded for good: the third-party persons list, `NodeAttributes.csv`, and `CleanNames.csv` as inputs.

## 10. Phases

| Phase | Delivers | Needs |
|---|---|---|
| S. Scoping | done: S-1, S-2, D1 to D6 | |
| 0. Foundations | done 2026-12-17: pinned environments, config, folder layout, stage runner, frozen file list (layer 0), test harness, word-extraction pilot; see `phase-0-spec.md` | |
| 1. Pages | layer 1 for all sets except redaction boxes; completeness report; see `phase-1-spec.md` | 0 |
| 1b. OCR comparison | a benchmark of local OCR engines against DOJ's layer on the labeled sample; a full run only if an engine beats DOJ's layer on a stated measure (decided 2026-12-17). No spec yet | 1 |
| 2. Segments | open-coded document-type sample; classifier; layer 2 | 1 |
| 3. Messages | position-based header parser, quoted messages, dates, bodies, dedup; layer 3 | 2 |
| 4. Redaction | labeled boxes; own Detectron2 model; the benchmark; boxes; per-field redaction status; words-under-redaction check | 1, 3 |
| 5. Identities | cleaning, linking, hand review; layer 4 | 3 |
| 6. Products | section 7, in the order Mark wants | 3, 5 |
| 7. Publication | codebook, datasheet, version, licenses, the three tiers | all |

The withdrawn-file check runs alongside from phase 0. Each phase closes when its acceptance test has a result.

## 11. Known weak points

1. Reference labels are machine-made (section 8).
2. No time zone on most dates; ordering across senders is approximate outside set 09.
3. Unredacted victim names cannot be detected automatically.
4. Real hand work: adjudication, about 300 or more labeled redaction pages, review of a few thousand identities.
5. Word positions were timed and sized by the phase 0 pilot (`reports/word-pilot.md`): about 431 million rows, 5.0 GB, and under an hour on 15 workers. No longer a weak point; the figures are projections from a sample.
6. The raw release and the labeled samples exist on one machine with no backup.

## 12. Still open

1. Image scope: page-kind classification is in; anything beyond it is deferred.
2. Outside detectors: confirm which publish weights and under what license (section 6).
3. Backup location for the raw release and the labeled samples.
4. Dataset license.
5. Whether a later page that opens with a header starts a new segment (sample V8).
6. Sex or any other predicted attribute belongs to a product, not the parse, and is decided there.

## 13. Decisions log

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
| 2026-12-15 | All six scope decisions (D1 to D6, now in `scope-decisions.md`) are settled before building; scoping may run read-only scripts. |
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
| 2026-12-16 | Scope consolidated as version 1.0. Completeness figures corrected: most of the manifest's 174,034 "missing pages" are numbering artifacts. |
| 2026-12-16 | Corrections from the phase 0 document check against the manifest: set 04 has a real 96-page gap (its artifact is 40,554 pages, not 40,650); six files overlap the next number, not five (five in set 09, one in set 08); set 12 has 20 late-numbered files, not 23; 56 numbers between sets 05 and 06 are in no folder. |
| 2026-12-16 | Layer 0 decisions: the `files` key is data set plus file ID, with file ID unique among included files; gaps are computed over every non-test row per folder; gap kinds add `betweenSets` and a separate kind for the five set 09 consecutive-number overlaps; each numbering artifact stores a short reason. |
| 2026-12-16 | Determinism is tested on a content hash of each table (hash of the sorted rows), not on file bytes. |
| 2026-12-16 | Principle 9 reworded: the work relies on no other Epstein-files project. The AGPL-3.0 license in this folder beside the MIT license at the repository root is intended. |
| 2026-12-17 | Environment: uv; package name `solo_selenium`; Python 3.15 on Windows; PyMuPDF held below 2.0 (2.x requires a separately licensed layout model); license identifier AGPL-3.0-only. The WSL stage of phase 4 keeps its own environment (Ubuntu, an older Python as Detectron2 needs). |
| 2026-12-17 | `reports/layer0-summary.md` may be committed. Backup location: not decided yet. |
| 2026-12-17 | Word table: the pilot projects about 431 million rows and 5.0 GB, under the 50 GB line, so phase 1 stores `words` for every set as decided in D2. |
| 2026-12-17 | Withdrawn-file check results go in a separate `publicStatus` table, one row per file per check. The 100-file pilot is approved. |
| 2026-12-17 | Withdrawn-file pilot: the site's age gate redirects every status request without a cookie, and robots.txt (Crawl-delay 10) rules out listing pages; the full-check method stays open (`docs/withdrawn-file-check.md`). The 8 non-PDF files in set 08 are saved age-gate pages, a download artifact. |
| 2026-12-17 | Phase 0 closed. |
| 2026-12-17 | Phase 1 scoping. Page text is stored as well as words, so it never has to be rebuilt. Image bytes are hashed without decoding, in every set including the photo sets. Stamp words are flagged, not deleted. `pageKind` is predicted in phase 2; phase 1 stores its inputs. An objects pilot measures images, drawings, the text layer, and render cost before the schemas are fixed. |
| 2026-12-17 | Text sources. Phase 1 reads DOJ's text layer only, but its tables take any number of sources: `textSource` is part of the key of `words`, page text and text counts sit in a table with one row per page per source, and each source is recorded with engine, version, and settings. An OCR comparison at benchmark scale runs after phase 1 and before the header parser. Full-release runs of several engines are acceptable even at days each. CPU is preferred because it is deterministic. Local engines only. |
| 2026-12-17 | Principle 9 clarified: its limit on outside work covers only work that cannot be used freely or redone easily. |
| 2026-12-17 | OCR is to be run on all files, the photo sets included, by local engines. A curated list of image-only files is to be kept; a file on it cannot be opened by a human or by an agentic LLM. The list's exact definition and scope are still to be settled. |
| 2026-12-17 | Protected list settled in outline: it spans every data set; the unit is the page, with a derived list of files holding at least one such page; the definition (an image and no usable text from any source) is made final after OCR runs. Listed files stay out of verification samples unless a sample cannot reach its size without them, and then people and LLMs skip the listed pages. |
| 2026-12-17 | Phase 1 spec choices: `drawingExceptions` replaces a full `drawings` table; the stamp is found by visibility; the image hash stays in the working tier for now; `fileMetadata` is kept as a table. Section 6 brought in line with the clarified principle 9: a freely licensed outside detector may become the project's detector if it wins. |
| 2026-12-17 | Page kind is validated only on pages that are not protected and ships unvalidated for protected pages in every set; no set is assumed free of explicit material. `phase-1-spec.md` version 0.3 accepted for the build. |
| 2026-12-17 | Phase 1 review, build, and pilot: rulings on provenance, table layout, validation, hosted models, OCR, and what the tables capture are recorded in `docs/decisions/2026-12-17-phase-1-review.md`. |
| 2026-12-17 | Objects pilot: every page image is 96 dpi; one page-size light drawing per page and no redaction-shaped drawing; no annotations; about 99% of text is invisible. `phase-1-spec.md` drafted from it. |
