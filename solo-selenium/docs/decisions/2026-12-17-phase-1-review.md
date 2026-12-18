# Decision record: phase 1 review and build, 2026-12-17

Owner: Mark Scott. Each entry gives the question, the options considered, and the ruling. Evidence for
the review findings (A1 to A7, B1 to B3, C1 to C5) is in the chat of 2026-12-17 and summarized here.
Pilot figures are from the provisional layer 1 pilot of 2026-12-17 (79,421 pages, 17,844 files).

## 1. Rulings on the review findings

| Item | Question | Ruling |
|---|---|---|
| A1 | Close the chain from raw file to table row | Accepted: hash each file as read; logic and reader version in the fingerprint; committed code required, with a provisional override for pilots and tests only; run records copied to `provenance/runs/` |
| A2 | Room for a second text source | Accepted: `textSource=` folder level; one writer per table path |
| A3 | Layer 0 rulings must not force a rebuild | Accepted: read every readable non-test PDF (1,380,873 files); apply `included` at query time |
| A4 | Page-image function must not return hidden pixels | Accepted: decode only when nothing but the stamp is drawn over the image; render otherwise |
| A5 | Protected-page definition | Accepted; the legal question goes to counsel or the university |
| A6 | Same numbers on every operating system | Accepted, with whole-number coordinates (hundredths of a point) and a golden set written byte by byte |
| A7 | Judgments out of the as-read tables | Accepted: a second stage that opens no PDF; the reader is pinned in the text-source register |
| Old run records | Bypass in the runner, or move aside and re-run | Move aside and re-run; no bypass |
| B1 | Redaction boxes before the header parser | Not split. Layer 3 fields store the keys of their words; the word flag is required before phase 5 and before any release |
| B2, B3 | Validation design; page-level errors | Accepted; D3 to be fixed before the phase 2 spec |
| E | Cheap as-read fields | Added now; word font size decided by the pilot (0.6 GB projected, under the 1 GB limit: kept) |
| Long files | Largest file has 9,824 pages | Files span parts |
| Drawings | `drawingExceptions` or a full table | Full `drawings` table |

## 2. Rulings on validation (scope-decisions.md D3)

| Question | Options | Ruling |
|---|---|---|
| Pass rule cannot be met by test halves of 200 to 300 | A: keep the rule, test halves of 400. B: drop the interval condition. C: 200 development and 400 test | A: keep both conditions (estimate at or above target; lower end of the 95% interval within 3 points), with test parts of 400. V3, V4, and V5 are 200 development and 400 test (600 each; 400 more items to label than before) |
| Who sees test-half disagreements | Accept exposure; blind adjudication; blind plus a sealed part | Blind adjudication (the two values unlabeled, in random order), and a quarter of each test half sealed until release |
| Errors the parser and the reference share | Stated limit; adjudicate a random 100 agreements | Adjudicate a random 100 agreements per sample |
| Intervals | Plain Wilson; weights by data set with resampling by file | Weights by data set, resampling by file; per-set figures reported; the pass rule applies to the weighted figure |

To state with every result: a parser whose true accuracy equals the target passes about half the time;
at 400 items a true 96% passes about 87% of the time and 97% about 99% (target 95%).

## 3. Other rulings

| Question | Options | Ruling |
|---|---|---|
| Message and segment IDs | Order within the segment; file, page, and position of the header | Position on the page |
| Hosted models | Rule written only in chat | Written into `scope.md` section 9, with a definition of "agentic". Claude is the one hosted model allowed: it may be sent the text and page images of pages that pass the protected-page gate, nothing until the protected-page definition is final (version 1), with model version and prompt recorded. A protected page is never sent |
| OCR | Run every engine on everything; benchmark first | Benchmark on the labeled sample first; a full run only if an engine beats DOJ's layer on a stated measure |
| Stamp words | Every stamp-shaped word; only the chosen one; those carrying the chosen number | Those carrying the chosen number (as built) |
| Path drawn over the image | Leave as a box; store its geometry | Store its geometry (pilot: a white two-rectangle path is painted after the image on every page). Built as the `drawingItems` table: every segment of every path |
| How much of each PDF the tables capture | Level A: text runs, path geometry, image paints, hash of each page's drawing instructions, position of each end-of-file marker. Level B: every character; every object of the PDF with every stream that is not a picture. Level C: the pixels | A and B, in one rebuild (`spans`, `chars`, `drawingItems`, `imagePaints`, `pdfObjects`). Not C: no stored page images, because the files are public and the stored hashes let anyone verify a copy. Goal stated by Mark: researchers in any field can use the tables, down to writing a PDF again |
| Decision log | Rows in `scope.md` only; a record per review | A record per review in `docs/decisions/`, with one row in `scope.md` section 13 pointing to it |

## 3b. Rulings after the second pilot

| Question | Options | Ruling |
|---|---|---|
| Page-image function | Always render; decode the image and pad it to the page | Always render. The `decodeSafe` column is removed |
| Protected-page rule, version 0 | Coverage under 0.01 and word share under 0.2; coverage under 0.02 and word share under 0.3; coverage under 0.01 or word share under 0.1 | The middle rule: an image, and text below both 0.02 coverage and 0.3 word share (`lowText`). A wider rule protects reviewers more and biases validation samples more; nobody can check which is right without looking |
| `chars` and `pdfObjects` at their real sizes | On; off | On: 25.4 GB and 6.8 GB projected, 46.3 GB for all of layer 1 |

Second pilot, recorded: the white path is a whole-page rectangle plus the image area, filled with the even-odd rule
and drawn after the image, on every upright page, so it fills only the band outside the image. Each page has a
second picture object besides its page image; all 72,694 of them in the fully read files are under 200 bytes
(median 9), share no hash with a page image, and so cannot be page pictures. Files with three end-of-file markers
are the one-page files; files with two are the longer ones. Reading projects to 0.9 hours on 15 workers; one worker
peaked at 728 MB.

## 3c. Rulings on the review tool

Mark asked for a tool that shows a PDF page beside its output, so a person can label outputs quickly.

| Question | Options | Ruling |
|---|---|---|
| What is reviewed first | The page with its word boxes drawn over it (does DOJ's text layer match the image); later outputs such as parsed headers | The page with its word boxes first. The tool is built so later outputs can be added as further review kinds |
| What a label holds | Good or bad only; good or bad with a reason | Good, bad, or skip, with a reason. Starting reason list, not yet ruled on item by item: wrong text, wrong position, missing text, other; plus a free note |
| When it is built | Now, in parallel with the full layer 1 run; after layer 1 is on disk | In parallel with the full run |

Constraints that hold for the tool, from rulings already made (not new decisions):

- It runs only on Mark's machine. No agentic LLM sees a page.
- Every page it shows passes the protected-page gate and comes from the shared page-image function, which always
  renders.
- Labels are written under `data/labels`, which is never committed.

Rulings on the design, 2026-12-17 (second session; options and reasons are in that chat):

| Item | Question | Options | Ruling |
|---|---|---|---|
| R1 | Form | A local browser page served by Python's standard library; a Tkinter window | The browser page, with guards: it listens on 127.0.0.1 only, the address carries a random token, page images are sent from memory and marked not to be cached or stored, and the launcher opens a private window with extensions off. No new dependencies. The assistant uses no screen or browser tool on Mark's machine in this project |
| R2 | Words whose box lies on a dark region (possible text under a redaction) | Show every word; withhold the text of such words | Withhold. The tool measures, locally, how dark the pixels inside each word box are; for a mostly dark box the word's text is never sent to the browser and the box is marked "withheld: dark region". Such boxes can still be labeled, and they are counted |
| R3 | Photographs that version 0 of the protected-page definition misses | Show each page at once; show a small thumbnail first | Thumbnail first, one key to reveal, on until definition version 1 is final. A second key, "should be protected", blanks the page at once, never shows it again, and logs its key for version 1 |
| R4 | What a label means | A page verdict only; a page verdict plus the individual wrong boxes | Both, the slower and more detailed form, so that word-level figures are available from the first sample. Good: every box sits on its word and no wrong word was seen. Bad: anything else, with reasons. The reviewer clicks each wrong box, and the label stores the keys of those words |
| R5 | Reason list | The four starting reasons; additions | Wrong text, wrong position, missing text, extra text (words where the image has none), text in dark region, not a document, other; several may be chosen; plus a free note |
| R6 | Sampling | Simple random; by data set; by data set and text-quality band | By data set, one random page per sampled file, only from files with no listed page; frozen under `data/labels` with its seed and inclusion probabilities; marked exploratory, not a D3 sample. First sample: 50 pages per set (600). Amended after the full run, which left few clean files in the small sets (17 in set 02, 2 in set 03, 36 in set 04, 43 in set 05, 7 in set 06, 8 in set 07; options: accept about 413 pages, draw several pages per clean file, or drop the clean-file rule there): where a set has fewer than 50 clean files, every clean file is used and the 50 pages are shared out evenly among them, with each page's probability recorded. Pages of one file are not independent, and in set 03 all 50 come from two files |
| R7 | Label storage | | An append-only log under `data/labels`, one line per decision: item key, verdict, reasons, wrong-word keys, note, time, tool version, sample ID, and the layer 1 run the item was drawn from. A relabel is a new line. About 5% of items are shown a second time, unannounced, to measure the reviewer's consistency |
| R8 | Wide use | Wait for definition version 1; build now and use narrowly | Build now; use only on the R6 samples with the R3 guards; wide use waits for version 1 |

Rulings after the first trial of the tool on real tables, 2026-12-17 (Mark found that handwriting is not in DOJ's
text layer and that checkboxes and form lines are read as stray characters):

| Item | Question | Options | Ruling |
|---|---|---|---|
| R9 | Handwriting | Judge the whole page (unread handwriting makes it bad); judge printed text only and record handwriting as a feature of the page | Printed text only. `handwriting` is a page feature, recorded whatever the verdict |
| R10 | Checkboxes, form lines, table rules | A page feature only; the feature plus each stray word marked as extra text | Both: the feature `formMarks`, and each stray word marked as extra text when there are few |
| R11 | Pages with too many errors to click | Click them all; a flag | A flag, `notAllMarked`, set past about 10 wrong words; counts from such a page are a lower bound |
| R12 | Wrong text | | Any difference in letters, digits, or punctuation a reader would notice; case counts; spacing and line breaks do not |
| R13 | Wrong position | | The box covers less than half of its word, or sits on another word |
| R14 | Reviewer reports ("should be protected") | Feed the gate as a second source; inform definition version 1 only | Inform version 1 only. The tool itself still never shows a reported page again (R3) |
| R15 | Dark-box threshold | | 0.5 stays: no ordinary word was withheld and no dark box showed text on the pages tried |

The rules are written out for the reviewer in `docs/review-guide.md`. The tool is version 2 from these rulings on;
labels made with version 1 (one line, on sample `wb-001`) are trial labels and are not used.

Not yet ruled on: where `data/labels` is backed up.

## 4. Pilot findings recorded

- No file or page failed; every hash as read matched layer 0; the stamp was found and matched on all 79,421 pages.
- The crop box and the media box have the same size on every page (within 0.01 point). The flag
  `cropDiffers` was true on 99% of pages because it compared them exactly; it is to compare within 0.01 point.
- The page image always starts at the top left of the page and never extends past it. Below it is a band of
  at least 18 points (15 to 20 points on 93% of pages) that holds the stamp. The white path's box is the
  whole page and it is painted directly after the image.
- No file is laid out for fast web view. 5,399 files have two end-of-file markers and 12,444 have three
  (one has one), so files were saved again once or twice after they were first written. What each save
  changed is not known. No stage reads objects that a later save replaced.
- 79,294 page images have 75,905 distinct hashes.
- The two text measures do not separate photographs from short or numeric documents; the protected-page
  thresholds stay off until a table of candidate rules is added to the report.

## 5. Open points

1. The protected-page thresholds (a table of candidate rules is now in the pilot report), and a pixel-based
   measure for definition version 1.
2. The review tool: built (rulings R1 to R15 in section 3c). Open: a backup for `data/labels`.
3. What each later save of a file changed (two or three end-of-file markers per file). `fileMetadata.eofOffsets`
   gives the size of each save.
4. Whether a GPU engine is ever allowed for OCR, and which phase compares DOJ's layer with OCR by position
   (`phase-1-spec.md` section 11, items 5 and 7).
5. The legal question on holding the copy: to counsel or the university.
6. Carried from the review and still open: the method for the withdrawn-file check, a backup of the raw release,
   the IRB determination, and the license for the datasets.
7. Not yet verified at the time of this record (since done, 2026-12-17: 88 tests passed on Windows, the launchers
   ran, and the memory and `cropDiffers` readings are in section 7; the R scripts are still unrun): the final 88 tests on Windows (the cross-system check of the
   regenerated golden hashes); the R scripts and the `.bat` launchers, which were written but never run by the
   assistant; the memory reading on Windows; and the corrected `cropDiffers` flag on real data.
8. Raised by the full run (section 7): whether to join the stamp table to the overlap files to settle F3 page by
   page. The second read (section 8) is still to run, and `check-layer1.bat` after it.

## 6. Where the rulings were applied

`phase-1-spec.md` version 0.4, `scope.md` version 1.1, and `scope-decisions.md` (D1, D2, D3), all on 2026-12-17.
The proposal that preceded them is `docs/phase-1-doc-changes-proposed.md`.

## 7. Full run of layer 1, 2026-12-17: findings

Runs: read `20261217T182734Z-layer1Read-807323`, derive `20261217T200834Z-layer1Derive-429ed5`, protected pages
`20261217T201108Z-protectedPages-302a23`, all from commit `9ea1d6e5`, on layer 0 run
`20261217T181457Z-layer0Files-98d32c` (content hashes `089f849a` and `8f5ab143`, check passed). Figures are from
`reports/layer1-summary.md` and from two count-only queries on `pages` and `fileMetadata` that Mark approved.

| # | Finding | Status |
|---|---|---|
| F1 | Every acceptance check with a pass rule passed: 1,380,873 files opened, none failed, every hash as read equals layer 0; 2,733,143 pages, none unreadable; no error rows in any stage. Characters counted from text runs and from words differ on 3,561 pages, which the report notes and does not count as a failure | Accepted as the result. `check-layer1.bat` (acceptance 6) is still to run |
| F2 | `pages.cropDiffers` is true on 103,814 pages (3.8%; 54% of set 01, 6.3% of set 09, 8,054 of the 8,067 pages rotated 270 degrees). On all of them the page and the media box have the same size. On a synthetic PDF the flag turns true when the media box starts at an x other than 0 with no crop box present, and stays false for an offset in y only. The flag is therefore still wrong: it reports a horizontal offset of the box as the reader gives it, not a crop. Word and drawing positions are measured from the top left of the displayed page and are not affected | Options: leave the column and document it, with a correct measure derived later from the boxes in `pdfObjects` (no PDF is read again); or fix the reader, which means a new logic version and a full re-read. Ruled 2026-12-17: fix the reader and read again (section 8) |
| F3 | The spec predicted stamp mismatches from the six overlap files. There are none. 38 pages have no stamp: 37 in set 09 and 1 in set 08. The five set 09 files whose page count runs past the next file number have exactly 37 pages; all five are laid out for fast web viewing and carry XMP metadata and a trailer ID, four needed repair to open, and 32 of their pages have no visible character and draw either nothing or only an image. In set 08 one page of one repaired file has no visible character. The stamp table itself was not joined to these files | `phase-1-spec.md` 0.5 corrected. These files were produced differently from the rest of the release and were given one number each |
| F4 | 3,842 pages have no image and visible text besides the stamp (1 in set 02, 438 in set 08, 2,523 in set 09, 876 in set 10, 4 in set 11), on average 16 to 25 visible characters. Having no image they cannot be listed by definition version 0, so they can appear in review samples | Noted. What they are is not known; nothing has been looked at |
| F5 | Peak memory of one worker: 1,321 MB (pilot: 728). The same figure in sets 09 to 11 is one process's lifetime peak carried forward, so it was reached once. 15 workers at that peak is 20 GB of 34.3 | Noted for later stages; no change |
| F6 | Size and time: 39.0 GB (projected 46.3), 17.05 worker-hours of reading. `words` 472.7 million rows (projected 431 million), `chars` 3.07 billion | Recorded in `phase-1-spec.md` section 9 |
| F7 | Protected pages, version 0: 216,053 pages (7.9%) in 127,611 files (9.2%); `noText` 170,885 and `lowText` 45,168. In sets 01, 02, and 03 over 92% of files hold a listed page | Led to the amendment of R6 |
| F8 | Smaller: one page in set 08 paints its image a different number of times than it refers to it (the one-row difference between `images` and `imagePaints`); 17 images in set 09 are JPEG in color, at up to 300 dpi; one box-shaped, mid-gray vector drawing exists in set 09, the only one in the release; no annotation, form field, or link anywhere | Noted |

## 8. The second read: rulings of 2026-12-17

| Question | Options | Ruling |
|---|---|---|
| `pages.cropDiffers` (F2) | Leave the column, document it, and derive a correct measure later from `pdfObjects`; fix the reader and read again | Fix the reader and read again |
| What the corrected `pages` records | The flag only; the flag and the boxes it is computed from | The flag and the boxes: `mediaX0`, `mediaY0`, `cropOffsetX`, `cropOffsetY`, `cropWidth`, `cropHeight`. The first flag was wrong twice because nothing in the table let anyone check it |
| The tables of the first run | Move `data/layer1` aside, read again, compare, then delete; raise the version of all 12 read tables and keep both (about 78 GB) | Delete `data/layer1`, then read again. The run records of the first run are kept (`data/runs`, `provenance/runs`), and the content hashes in them are compared with the second run's |
| Other additions to the as-read tables in the same read | None; text drawn outside the page; layers | Both added. `pages.textPaintsPartlyOutside` and `textPaintsOutside`: the reader cuts text at the page's edge and leaves out text off the page, and nothing recorded it. `fileMetadata.layerCount` and `layersOffCount`: text on a layer that is switched off is in no text table and in no rendering. Both were shown on synthetic PDFs before the ruling |
| Considered and left out | Pixel measures for protected-page definition version 1; the content of earlier saves of a file | Not added. Pixel measures get their own stage and table (the read stage decodes no image, and a decode pass is cheap). Earlier saves could hold replaced content, which touches the rule against recovering what was redacted and needs its own ruling |

Applied as: read stage logic version 2; `pages` and `fileMetadata` schema version 2; the other ten read tables, the derive
tables, and `protectedPages` unchanged, so their content hashes in the second run should equal the first run's (on
the golden set, only `pages` and `fileMetadata` changed). `phase-1-spec.md` is version 0.6. Sample `wb-001` was drawn
from the first run and is retired; the first real sample of the second run is `wb-002`.

