# Phase 1 spec: pages

Version 0.6, 2026-12-17. Author and owner: Mark Scott. Status: built, tested on synthetic PDFs, and run once on the release on 2026-12-17 (findings in the decision record, section 7). That run showed a fault in one column, so the read stage was changed (logic version 2; `pages` and `fileMetadata` schema version 2) and the release is to be read a second time; the figures below marked as results are from the first run. Version 0.6 adds the page boxes, the counts of text outside the page, and the layer counts. Version 0.5 corrects three statements the full run showed to be wrong (the stamp prediction in sections 5 and 9, the cost, and the meaning of `cropDiffers`). Version 0.4 records the rulings of the phase 1 review (`docs/decisions/2026-12-17-phase-1-review.md`); where it differs from version 0.3, version 0.4 is what the code does.

Read first: `scope.md`, `scope-decisions.md` (D1, D2), `phase-0-spec.md` sections 2, 6, and 7 (conventions, runner, schemas), and the two pilot reports this spec rests on: `reports/word-pilot.md` and `reports/objects-pilot.md`.

Phase 1 reads every included PDF once and records what the PDF itself offers at page, word, and embedded-object level, so that no later phase opens a PDF for text again. It interprets nothing: no headers, no document types, no redaction detection, no OCR.

## 1. What the pilots established

| Finding | Source | Consequence for this spec |
|---|---|---|
| About 431 million words, 5.0 GB, under an hour of extraction on 15 workers | word pilot | `words` is stored for every set (D2) |
| Every page image is 96 dpi, about 816 by 1,056 pixels, 8-bit gray or indexed, one per page, covering the page | objects pilot | the embedded image is the page; a shared function decodes it at its own resolution (section 8). Any OCR run on this copy works from 96 dpi, far below what OCR engines expect |
| One vector drawing per page: a light fill the size of the page. No dark filled rectangle of redaction size in 79,421 pages | objects pilot | no full `drawings` table; a count and a flag per page, and only the exceptions are stored |
| No annotations and no links anywhere | objects pilot | the `annotations` table is written and expected to be empty |
| About 99% of characters in the email sets are invisible (DOJ's OCR layer) and about 1% are visible | objects pilot | the visible text is probably the EFTA stamp; the stamp rule (section 5) uses visibility and is checked against that |
| All per-page reads together: about 10 worker-hours; with words, one to two hours on 15 workers | both | one stage, one pass; no need to split the run |

## 2. What phase 1 delivers

| # | Deliverable |
|---|---|
| P1-1 | Runner changes: parts sized by pages, input taken from layer 0, old run records handled (section 7) |
| P1-2 | Schema files for every table below, and the regenerated codebook |
| P1-3 | The text-source register (`reference/text-sources.csv`) with its first row, `dojLayer` |
| P1-4 | Three stages: `layer1-read` (one pass over every readable file, as read), `layer1-derive` (judgments; opens no PDF), `protected-pages` (the list; opens no PDF) |
| P1-5 | The shared page-image function (section 8), with tests; used by later phases, not by phase 1's tables |
| P1-6 | The provisional protected-page list and the one function every sample must pass through (section 6) |
| P1-7 | `reports/layer1-summary.md`: the completeness report |
| P1-8 | Acceptance tests (section 9) with results |
| P1-9 | The golden set: PDFs written byte by byte, and the table hashes they must give on every operating system (`tests/fixtures/golden-hashes.json`) |
| P1-10 | The layer 1 pilot: the same stages on the S-1 sample, with a report on time, size, and the distributions the thresholds are set from |

Not in phase 1: OCR of any kind (a separate comparison, after phase 1 and before the header parser); `pageKind` (phase 2, with document type); redaction boxes and the words-under-redaction flag (phase 4); segments and messages.

## 3. Tables

Every table is written under `data/layer1/`, partitioned by `dataSet`, and has `tableTier: 1` in its schema: layer 1 is working tier as a whole until redaction boxes exist. The column tier in each schema file is the lowest tier the column may ever reach. Column definitions are in `docs/codebook.md`, which is generated from `schemas/`; this section says what each table is for.

Positions and sizes are whole numbers in hundredths of a PDF point on the page as displayed, measured from its top left corner (decided 2026-12-17, so that the tables are identical across operating systems). The reader reports text, drawings, and annotations on the page before rotation; the read stage puts everything on the displayed page.

The read stage opens every readable PDF outside the test folders, included in layer 0 or not: 1,380,873 files and 2,733,143 pages, of which 1,380,868 files and 2,732,106 pages are included. `included` is applied when the tables are queried, by a join to `files`, so a layer 0 ruling never forces layer 1 to be rebuilt.

Read stage (`layer1-read`), as read from the PDF, with no judgment:

| Table | One row per | Holds |
|---|---|---|
| `fileMetadata` | file opened | SHA-256, size, and page count as read, each compared with layer 0; document information fields; encryption and repair flags; trailer ID; the byte position of every end-of-file marker; XMP size; counts of embedded files, bookmarks, form fields, objects, and layers (and layers switched off) |
| `pdfObjects` | object of the PDF, in its latest saved state | the object's description as text, and the content of every stream that is not a picture, an embedded file, or the PDF's own packing; for those, length and hash only |
| `pages` | page | size, rotation, media box and crop box, crop flag, counts of text drawn across or outside the page's edge, length and SHA-256 of the page's drawing instructions, visible and hidden character counts, image and paint counts, the box and paint position of the largest image paint, `paintOrder`, and `readError` |
| `pageText` | page per text source | the page's text as the source gives it, and `wordRows` |
| `spans` | text run per text source | text, box, starting point, font name and size, flags, color, opacity, writing direction, visibility |
| `words` | word per text source | text, box, the run it belongs to, visibility, font size |
| `chars` | character per text source | the character, its box, and its starting point |
| `images` | image object a page refers to | pixel size, depth, color space, encoding, mask flag, stored size, SHA-256 of the stored bytes |
| `imagePaints` | time an image is painted | paint position and the box it fills |
| `drawings` | vector drawing | box, paint position, fill and stroke color, opacity, fill rule |
| `drawingItems` | segment of a drawing | kind and points |
| `annotations` | annotation, form field, or link | kind and box |
| `layer1ReadErrors` | file or page that could not be read | error type and text; page 0 means the whole file |

Derive stage (`layer1-derive`), computed from the tables above with the thresholds in `config.yaml`; opens no PDF:

| Table | One row per | Holds |
|---|---|---|
| `stamps` | stamp candidate per text source | the number, visibility, and whether it is the page's stamp |
| `pageTextMeasures` | page per text source | `wordCount`, `charCount`, `hasText`, `alphaWordShare`, `wordBoxCoverage`, the stamp result, and the visible-character counts |
| `pageObjectMeasures` | page | `largestImageCoverage`, `fullPageImage`, `imageDpi`, `drawingsAreStandard` |

`words`, `pageText`, `spans`, `chars`, `stamps`, and `pageTextMeasures` sit under a `textSource=<source>` folder above `dataSet`, so a later text source adds folders and rewrites nothing.

What the tables capture (decided 2026-12-17). The aim is everything a PDF offers except the pixels of its images, which stay unstored because the files are public and `files.sha256` and `images.sha256` let anyone verify a copy. With the tables and a copy of the DOJ file, the PDF can be written again exactly; with the tables alone, it can be written with its text layer, paths, and stamp, and a blank where each image was. `chars` and `pdfObjects` are the two large tables; `layer1.storeChars` and `layer1.storePdfObjects` in `config.yaml` leave them empty. No stage reads an object that a later save of the file replaced.

What the reader leaves out, and how the tables say so (added 2026-12-17, with the second read). The reader gives words only for text on the page: text that crosses an edge of the page is cut there, and text wholly outside the page, or on a layer that is switched off when the file opens, is in no text table. `pages.textPaintsPartlyOutside` and `pages.textPaintsOutside` count the text-drawing operations concerned, from the paint log, and `fileMetadata.layerCount` and `layersOffCount` count the layers. All such content is still in `pdfObjects`.

Page boxes (corrected 2026-12-17). In `pages` version 1 the flag `cropDiffers` was wrong: it was true on 103,814 pages of the first full run, all with a page and a media box of the same size, because it compared the crop box's corner as the reader reports it with zero, and that corner carries the media box's own left edge. Version 2 stores the boxes (`mediaX0`, `mediaY0`, `cropOffsetX`, `cropOffsetY`, `cropWidth`, `cropHeight`) and computes the flag from them, so it can be checked by a query. Ruled: fix the reader and read the release again, not leave the column and derive a correct one. Positions of words and drawings were never affected.

A page that cannot be read keeps its row in `pages`, with `readError` set and the other columns null, and has a row in `layer1ReadErrors`. A file that cannot be opened has a row in `layer1ReadErrors` with page 0 and no row in `fileMetadata`.

## 4. The text-source register

`reference/text-sources.csv`, committed (small reference tables stay CSV). One row per value of `textSource`: `textSource`, `engine`, `engineVersion`, `model`, `settings`, `renderDpi`, `license`, `addedOn`, `notes`. First row: `dojLayer`, the text layer in the PDFs as DOJ released them, read with pymupdf 1.28.2 and `textpageFlags=195`. A stage refuses to write a `textSource` that is not in the register, or to run with another reader version or other settings than the row records, and the register's hash is an input of the run. Later OCR engines add rows here and rows in `pageText` and `words`; nothing existing is rewritten.

## 5. The stamp rule

1. A stamp candidate is a word, or two adjacent words on one line, that reads `EFTA` followed by 8 digits.
2. The page's stamp is the candidate that is drawn visibly. If several are visible, the one nearest the bottom of the page. If none is visible, the candidate nearest the bottom of the page, and the page is counted in the summary as "stamp found only in invisible text".
3. Every candidate is a row of `stamps`. The words of the candidates that carry the chosen stamp's number are the page's stamp words: they keep their rows in `words`, and the counts in `pageTextMeasures` leave them out. A stamp-shaped word with another number is ordinary text.
4. A missing stamp or a mismatch is recorded in `pageTextMeasures`, never treated as an error. Corrected after the full run: versions up to 0.4 said the six overlap files of layer 0 would produce mismatches. They do not. No page of the release has a stamp that differs from its expected number; 38 pages have no stamp at all (37 in set 09, 1 in set 08). The five set 09 overlap files have 37 pages between them and differ from every other file in the set (laid out for fast web viewing, with XMP metadata and a trailer ID; four needed repair to open), so the count agrees with those files being unstamped; the stamp table has not been joined to them page by page.
5. The assumption behind step 2 (visible text is the stamp) is tested, not trusted: the summary reports, per set, the share of visible characters that belong to stamp words, and what the rest is.

## 6. Protected pages (provisional in phase 1)

Decided 2026-12-17: OCR runs on all files; a curated list of image-only pages is kept; a human or an agentic LLM never opens a listed page.

- Scope: every data set.
- Unit: the page. A file list is derived from it: every file with at least one listed page.
- Definition, to be made final once OCR has run: a page that has an image and no usable text from any text source, meaning a picture and not a document.
- Provisional definition for phase 1 (version 0): a page that could not be read (`readError`); or a page with an image and `hasText` false under `dojLayer` (`noText`); or a page with an image and text below both of two thresholds (`lowText`): `protectedPages.minWordBoxCoverage` 0.02 and `protectedPages.minAlphaWordShare` 0.3 (ruled 2026-12-17 from the pilot report, the middle of three candidate rules). In the pilot that rule adds 32% to 74% of the text pages in the photo sets 01, 02, and 05, about 1% to 2% in sets 08 to 10 and 12, and 11.6% in set 11. The two measures do not cleanly separate photographs from short or numeric documents, so version 0 both misses some photographs whose hidden text is OCR noise and keeps some short documents out of samples; a measure computed from the pixels by a local tool is planned for version 1.
- Table `protectedPages` (key `dataSet`, `fileId`, `pageNo`; columns `reason`, `definitionVersion`), version 0 in phase 1, built by its own stage so the definition can change without touching layer 1. The list is working tier only; reports give counts.
- Enforcement: one function, `exclude_protected`, that every sample, labeling sheet, viewer, and export must pass its rows through. It fails closed: a page is kept only if it has a row in `pages` and none in `protectedPages`, and nothing is returned when the list is missing or older than the tables or settings it was built from. Files on the derived file list are left out of verification samples unless a sample cannot reach its planned size without them; when such a file is used, people and LLMs skip its listed pages. A test fails if a listed page reaches a sample.
- Local, non-agentic tools (OCR engines, detectors, hashing) may read listed pages. Their output stays in the working tier.

Known limit: the definition catches pages that are only a picture. A page with both text and a photograph (an email with an inline image, say) is not listed, and nothing in phase 1 can tell such a page apart. Until a later phase can flag them, anyone reviewing pages from the email sets should expect that this can happen.

Which sets are affected: the press coverage of unredacted explicit images concerns the release of January 30, 2026, which is data sets 09 to 12. The coverage found does not name set numbers for the images, and this copy was downloaded while DOJ was still removing and re-redacting files. So no set can be treated as free of such material, and the email sets least of all.

Decided 2026-12-17: page kind is validated only on pages that are not protected, which by definition have usable text, and ships unvalidated for protected pages in every set. Sample V3 in `scope-decisions.md` is read that way. `wordBoxCoverage` gives a first machine-only measure of how much of a page its text covers, from DOJ's own word boxes.

## 7. Runner changes (P1-1)

- Parts by pages: files are taken in `fileId` order within a set and a part closes when it reaches `pagesPerPart` (config; 2,000). A file longer than that is cut into page ranges that span parts (the longest file has 9,824 pages), so one very long file cannot exhaust memory and the plan is the same on every run.
- Input: the stage reads the `files` table of layer 0 (every readable row outside the test folders), not the manifest, and records as its input hash the hash of the columns it uses, so a new version of `files` that leaves those columns alone does not invalidate layer 1.
- Old run records: no bypass (ruled 2026-12-17). The old layer 0 output is moved aside and layer 0 is run again from committed code; its content hashes must again start `089f849a` and `8f5ab143`.
- Provenance: the fingerprint of a run includes the stage's `logicVersion` and the reader's version; a table path has one writer; stages that write layer tables run only from committed code, or with `--provisional`, which sends every output to `data/provisional` (pilots and tests only); finished run records are copied to `provenance/runs/`.
- `maxPagesPerFile` stays null for the real run. A page count that differs from the manifest is recorded in `fileMetadata`, and the pages actually present are read.

## 8. The shared page-image function (P1-5)

`scope.md` stores no page images; image studies re-create them through one function. The function returns the page as displayed: it always renders the page, at 96 dpi, the resolution of the page images (ruled 2026-12-17). The embedded image is never decoded on its own, so nothing the page does not show can be returned. The pilot showed that the white path drawn after the image fills only the band outside it, so decoding would have been possible; rendering was kept because it is simple, includes the stamp, and costs about 10 worker-hours for a pass over the release. The pilot timed decoding at under 1 millisecond a page and rendering at about 14. The function returns pixels in memory to a caller that is a program; it has no option to save or display, and it refuses a protected page, or a page with no row in `pages`, unless the caller declares itself a local non-agentic tool.

## 9. Acceptance

1. Every readable file in layer 0 (1,380,873) has a row in `fileMetadata` or a whole-file row in `layer1ReadErrors`, and never both. For every file opened, the SHA-256 as read equals layer 0.
2. `pages` has one row for every page of every file opened; with no errors that is 2,733,143, of which 2,732,106 are in included files.
3. For every page, `pageTextMeasures.wordCount` plus the stamp words equals the page's rows in `words`; the rows of `chars` equal the characters the text runs report; no row of `pdfObjects` stores the content of a picture.
4. Stamps: the summary reports found, matched, mismatched, and missing by set. Expected from S-1: found and matched on essentially every page. Result of the full run: 2,733,105 of 2,733,143 found and matched, none mismatched, 38 not found (section 5, item 4).
5. `images.sha256` is present for every image row, and `images` rows per page match `pages.imageCount`.
6. `launchers\check-layer1.bat` recomputes the stage and gets the recorded content hashes.
7. `reports/layer1-summary.md` exists: counts by set, pages without text, the stamp figures, image and drawing figures, the visible-text check of section 5, protected-page counts, and the layer 0 gaps.
8. `pytest` passes on Windows and Linux, including the standing tests (every readable file opened or in the errors table; no write under the data root; no protected page in any sample) and the golden hashes.

Cost of the full run (2026-12-17, 15 workers): 17.05 worker-hours of reading, 39.0 GB under `data/layer1` (`chars` 21.9, `spans` 6.0, `pdfObjects` 5.6, `words` 4.4), and a peak of 1,321 MB in one worker. The pilot had projected 46 GB and 728 MB; `words` has 472.7 million rows against 431 million projected.

## 10. Decisions

Decided 2026-12-17:

1. `drawingExceptions` replaces a full `drawings` table.
2. The stamp is found by visibility (section 5).
3. `images.sha256` is working tier for now.
4. `fileMetadata` is kept as a table.
5. `scope.md` section 6 is brought in line with the clarified principle 9.

6. Page kind is validated only on pages that are not protected, and ships unvalidated for protected pages in every set (section 6).

Decided 2026-12-17, in the phase 1 review (`docs/decisions/2026-12-17-phase-1-review.md`): decision 1 above is reversed (`drawings` is a full table, with `drawingItems`); judgments move to a derive stage; every readable file is read; positions are whole numbers; the tables capture everything but the pixels; `fontSize` is kept (0.6 GB projected).

## 11. Handoff notes for the build chat

State of the folder at handoff:

- Phase 0 is closed. Its code, tests (55 passing), launchers, and reports are in this folder. `CHANGELOG.md` lists what was open at close.
- The layer 0 tables in `data/layer0/` were correct, but their run records were made from uncommitted code (they carry commit 6ebbe51 and an uncommitted tree) and before the runner's `configKeys` change, so `run-layer0.bat` and `check-layer0.bat` stop with an append-only message until section 7's fix for old run records is built. Build that fix first.
- Pilot stages exist and stay: `word-pilot`, `objects-pilot`, `withdrawn-pilot`, and the `listing-probe` command. Their tables under `data/scoping/` are throwaway.
- `words` exists as schema version 0 (pilot). Phase 1 writes version 1 with `textSource`, `isVisible`, and `isStamp`.

Working pattern that held in phase 0:

- Connected folder: `C:\Users\markg\Documents\EFTA_Analysis`. The raw release at `C:\Users\markg\DOJ_Emails\Downloads` is not connected; scripts read it on Mark's machine when he runs them.
- Write the code, test it on the synthetic PDFs from `tests/fixtures/make_fixtures.py`, hand Mark a `.bat` launcher (CRLF line endings), then read the aggregate report he produces.
- Mark runs all git commands and all long jobs. Layer 0 was once dry-run against the real manifest into a scratch folder; ask before doing anything like that again.
- Tests were run in a throwaway Linux environment built from `uv.lock`, kept outside the connected folder. Nothing but project files may be written into the connected folder.
- Check a file's current contents before editing it.
- Documents use standard keyboard characters only, American spelling, and the naming rules in `phase-0-spec.md` section 2.

Rules that must not be broken:

- The raw release is read-only. Nothing under `data/` is committed.
- No person and no agentic LLM, the build assistant included, opens, renders, or is shown a protected page (section 6), and no set is assumed free of explicit material. Reports hold counts only.
- Redacted identities are never inferred, and text under a redaction is never recovered.
- Ask Mark before anything contacts the DOJ site.

Still open outside phase 1 (do not reopen without cause): which copy of EFTA00048963 is canonical; the method for the full withdrawn-file check (`docs/withdrawn-file-check.md`); whether to fetch real PDFs for the 8 saved age-gate pages in set 08; the backup location; the dataset license.

Known inconsistencies between the scope documents and this spec, as listed at handoff. Items 1 to 4 were fixed in the scope documents on 2026-12-17. Items 5, 6, and 7 stay open until the OCR comparison has a spec:

1. `scope.md` section 4 (the layer table) still lists `images, annotations, drawings` and puts text and counts on `pages`. This spec uses `pageText`, `drawingExceptions`, and `fileMetadata`.
2. `scope-decisions.md` D2 (the measures catalog) lacks the columns this spec adds (`isVisible`, `isStamp`, the stamp columns, the visible and invisible character counts, the image columns) and still lists `pageKind` under Page with no phase.
3. `scope-decisions.md` D3 (the limit on V3) and `scope.md` section 8 still say page kind is validated on sets 06 to 12 and unvalidated on sets 01 to 05. The rule is now by protected page, in every set.
4. `scope.md` section 10 (the phase table) has no row for the OCR comparison, which is decided to run after phase 1 and before the header parser. It has no spec, no sample, and no stopping rule.
5. `scope.md` principle 11 says everything runs on CPU except the Detectron2 stage. Mark prefers CPU for OCR because it is deterministic; whether a GPU engine is ever allowed is not written down.
6. Every page image is 96 dpi. No document states what OCR is then expected to deliver, or how a transcribed reference for scoring it is obtained (V5 has 50 pages).
7. Comparing DOJ's layer with OCR by position is a second way to find words under a redaction; no document assigns it to a phase.

Traps found while building phase 0:

- A stage that writes no table (the objects pilot) is skipped on a second run unless its folder under `data/scoping/` is deleted first.
- The Linux side of the connected folder cannot delete files and its session disk was full; the test environment and temporary files were kept under `/tmp`.
- One report bug reached Mark (a total reused under two names in the objects pilot report). Check each report against a hand calculation on the synthetic fixtures before a real run.
- Python's patch version was not pinned at first (`.python-version` now says 3.15.3, the version on Mark's machine).

What was verified, and what was not:

- Verified by running: the layer 0 rules against the real manifest; the S-1 sample redraw (17,844 files, 79,421 pages); every stage on synthetic PDFs; the withdrawn-file pilot and listing probe against a local stand-in for the site.
- Not run by the assistant: anything on Windows, every `.bat` launcher, and all R code. Mark ran them. His last full test run on Windows was at 53 tests; the suite now has 55.
- Read as summaries, not verbatim: the DOJ site's robots.txt and sitemap index, and the press coverage behind section 6.
