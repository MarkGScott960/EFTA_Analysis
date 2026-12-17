# Proposed changes to the scope documents (not applied)

Status: decided and applied on 2026-12-17, with changes; kept for history. The rulings are in
`docs/decisions/2026-12-17-phase-1-review.md`, and that record wins where the two differ. As first written:
nothing in `phase-1-spec.md`, `scope.md`, or `scope-decisions.md` has been
edited. Each item below needs Mark's yes before it is applied. The code already follows the rulings of
2026-12-17 (A1 to A7, B1 to B3, section E, the old run records, files spanning parts, the full
`drawings` table, font size decided by the pilot, `--provisional` for pilots and tests only).

## phase-1-spec.md: version 0.4

1. Header: version 0.4; status "built and tested on synthetic PDFs; not yet run on the release".
2. Section 2 (deliverables): P1-4 becomes three stages: `layer1-read` (opens PDFs, as read),
   `layer1-derive` (opens no PDF), `protected-pages` (opens no PDF). Add P1-9: the golden set and
   `tests/fixtures/golden-hashes.json`.
3. Section 3 (tables), replace with the tables as built (definitions are in `docs/codebook.md`):
   - Read stage: `fileMetadata`, `pages`, `pageText`, `words`, `images`, `drawings`, `annotations`,
     `layer1ReadErrors`. Every readable PDF outside the test folders is read (1,380,873 files,
     2,733,143 pages); `included` is applied at query time by a join to `files`.
   - Derive stage: `stamps`, `pageTextMeasures`, `pageObjectMeasures`.
   - `fileMetadata` adds the hash as read and its match flags, `eofMarkerCount`, the trailer ID,
     `xmpBytes`, `embeddedFileCount`, `outlineCount`, `formFieldCount`, `xrefLength`, `isLinearized`.
   - `pages` is as read only: sizes, rotation, media box, character counts by visibility, image and
     paint counts, the box and paint position of the largest image paint, `paintOrder`, `readError`.
     The stamp columns, `largestImageCoverage`, `fullPageImage`, and `drawingsAreStandard` move to
     the derive stage's tables.
   - `pageText` holds `text` and `wordRows`; the counts, `hasText`, and `alphaWordShare` move to
     `pageTextMeasures`, which adds `wordBoxCoverage` and the visible-character counts.
   - `words` drops `isStamp` (stamp words are found by joining `stamps`) and adds `fontSize`.
   - `images` is one row per image object a page refers to, with no placement; `dpi` and coverage are
     in `pageObjectMeasures`. Where an image is painted is on `pages`.
   - `drawings` is a full table (decision 1 of section 10 reversed, 2026-12-17).
   - Positions are whole numbers in hundredths of a point on the page as displayed.
   - `words`, `pageText`, `stamps`, and `pageTextMeasures` sit under `textSource=<source>`.
   - Every layer 1 schema has `tableTier: 1`.
4. Section 4 (register): the `dojLayer` row names the reader (pymupdf 1.28.2) and its flags
   (`textpageFlags=195`); the read stage refuses another version or other flags, and the register's
   hash is an input of the run.
5. Section 5 (stamp rule): step 3 becomes "the words of every candidate that carries the chosen
   stamp's number are stamp words and are left out of the counts". Step 5's check is in the summary
   ("Visible text").
6. Section 6 (protected pages): the provisional definition adds `readError` (a page that could not be
   read is listed) and two thresholds that are off until set from the pilot report
   (`minWordBoxCoverage`, `minAlphaWordShare`). State that the list is tier 1 and that the gate fails
   closed: a page is shown only if it has a row in `pages` and none in `protectedPages`, and nothing
   is shown when the list is missing or older than its inputs. Remove the sentence that the
   text-coverage check needs OCR word positions.
7. Section 7 (runner): delete the bullet on old run records (ruling: move them aside and re-run).
   Add: page-range parts (a file longer than `pagesPerPart` spans parts); the fingerprint includes
   `logicVersion` and the reader version; one writer per table path; committed code or
   `--provisional`; run records copied to `provenance/runs/`; the input hash covers only the layer 0
   columns the stage uses.
8. Section 8 (page-image function): it decodes only when `pageObjectMeasures.decodeSafe` is true and
   the image is found upright, and renders at 96 dpi otherwise; a decoded image does not carry the
   stamp; an unknown page is refused like a protected one.
9. Section 9 (acceptance): 1 becomes "every readable file (1,380,873) has a row in `fileMetadata` or a
   whole-file row in `layer1ReadErrors`, never both"; 2 becomes 2,733,143 pages, of which 2,732,106
   are in included files; add "the SHA-256 as read equals layer 0 for every file opened" and "the
   golden hashes match on Windows". A page that cannot be read keeps its row in `pages`.
10. Section 11: correct "predate the first commit" (the records carry commit 6ebbe51 and an
    uncommitted tree); mark inconsistencies 1 to 3 as fixed once the edits below are applied.

## scope.md

1. Section 3, principle 2: add "Message and segment IDs are anchored to a page and a position on it,
   not to an order that a parser version can change."
2. Section 4, layer table: `files` loses "public status and check date" (it is the `publicStatus`
   table); layer 1 rows become the tables listed above.
3. Section 4, page identity and words under a redaction box: add the consequence of ruling B1:
   "Phase 3 runs before redaction boxes exist. Every layer 3 field stores the keys of the words it
   was built from, so phase 4 can blank flagged fields in a new version. The word flag is required
   before phase 5 and before any release."
4. Section 5: "Every page is one embedded image at 96 dpi" becomes "In the objects-pilot sample (3%
   of pages) nearly every page is one embedded image at 96 dpi: 0.8% of set 08 pages have no image,
   and the largest image covers half the page or more on 90% to 100% of pages by set." Add that the
   pilot sample included the excluded copy of EFTA00048963 in set 04, so set 04 figures from S-1 and
   the pilots are to be re-read from layer 1.
5. Section 8: "about 5,100 items" becomes "about 5,300"; page kind is validated on pages that are not
   protected, in every set.
6. Section 9: add "Nothing from the release is sent to a hosted model or service" as a rule, and
   define "agentic LLM" (a model that chooses its own actions or whose output a person reads; a local
   OCR engine or detector run in a fixed batch is not one).
7. Section 10: add the row "OCR comparison, after phase 1 and before the header parser"; note that it
   has no spec yet.
8. Section 13: log the rulings of 2026-12-17 on the phase 1 review.

## scope-decisions.md

1. D1: message ID anchored to page and position (as in scope.md item 1).
2. D2: rename `batesOnPage`, `batesMatches` to `stampNumber`, `stampMatches`; move the page text
   measures to "page x text source"; add the new columns; mark `pageKind` as phase 2;
   `publicStatus` is its own table.
3. D3 principle 4: the claim that a parser exactly at target passes is false for test halves of 200 to
   300 items (95% of 300 has a lower bound of 91.9%, of 200, 91.0%). Either raise V3, V4, and V5 to
   test halves of at least 400, or state the pass rule as "at or above target" with the interval
   reported. Mark's choice.
4. D3 principles 1 and 6: say who may see test-half disagreements, and add adjudication of a random
   100 agreements per field so shared errors are measured.
5. D3 principle 6 and the limit on V3: replace "image-only files from the photo sets" and "sets 06 to
   12" with "protected pages, in every set".
6. D3: intervals are computed with sampling weights by data set and clustering by file.
