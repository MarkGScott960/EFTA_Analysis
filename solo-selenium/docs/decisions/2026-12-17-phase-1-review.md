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

Proposed and not yet ruled on: a local page opened in the browser, with no new dependencies; keyboard keys for
good, bad, and skip; reviews start only from files with no listed page; wide use waits for protected-page
definition version 1, because version 0 is known to miss some photographs with noisy hidden text.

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
2. The review tool (rulings in section 3c): its design is not yet settled and nothing is built. Open: the form
   (a local browser page is proposed), the final reason list, how items are sampled, and whether wide use waits
   for protected-page definition version 1.
3. What each later save of a file changed (two or three end-of-file markers per file). `fileMetadata.eofOffsets`
   gives the size of each save.
4. Whether a GPU engine is ever allowed for OCR, and which phase compares DOJ's layer with OCR by position
   (`phase-1-spec.md` section 11, items 5 and 7).
5. The legal question on holding the copy: to counsel or the university.
6. Carried from the review and still open: the method for the withdrawn-file check, a backup of the raw release,
   the IRB determination, and the license for the datasets.
7. Not yet verified at the time of this record: the final 88 tests on Windows (the cross-system check of the
   regenerated golden hashes); the R scripts and the `.bat` launchers, which were written but never run by the
   assistant; the memory reading on Windows; and the corrected `cropDiffers` flag on real data.

## 6. Where the rulings were applied

`phase-1-spec.md` version 0.4, `scope.md` version 1.1, and `scope-decisions.md` (D1, D2, D3), all on 2026-12-17.
The proposal that preceded them is `docs/phase-1-doc-changes-proposed.md`.
