# Scope decisions D1 to D6

Version 1.0, 2026-12-16. Accepted. These are the six decisions settled before building. `scope.md` is the overview; this file is the detail. Evidence IDs: S-1 is `scoping/s1-findings.md`; letter-number IDs are audit findings.

| # | Decision | Status |
|---|---|---|
| D1 | Document unit | accepted 2026-12-16; rule 3 (splitting) waits on sample V8 |
| D2 | Measures catalog | accepted 2026-12-16 as the starting catalog; additions allowed, each as a new versioned table |
| D3 | Validation design | accepted 2026-12-16; revised 2026-12-17 (`docs/decisions/2026-12-17-phase-1-review.md`) |
| D4 | Identity and node boundary | accepted 2026-12-16, including hand review of the head |
| D5 | Message internals | accepted 2026-12-16 |
| D6 | Release tiers | decided 2026-12-16; one point open (victim names) |

## D1. Document unit

Proposal: four nested units, all stored, none replacing another.

| Unit | Definition | ID |
|---|---|---|
| File | one PDF as DOJ produced it; never split or merged | EFTA number of its first page |
| Page | one page of a file | file ID plus page number; its EFTA page number is stored and checked for uniqueness (the stamp is on 100% of sampled pages, but six files overlap the next file's number: five in set 09 and one in set 08, G-2) |
| Segment | a run of consecutive pages inside one file that forms one item (one email printout, one form, one photo) | file ID plus first page |
| Message | one email header block with its body, top-level or quoted | file ID, page, and the position of the header on the page (changed 2026-12-17: an order within the segment shifts every later ID when one header is missed). The order is kept as an attribute |

Rules:

1. A segment never crosses a file boundary. Nothing in S-1 shows items split across files, and DOJ's file cut is the only boundary known for certain.
2. Default: one file is one segment. S-1 finding 5: among files with an email, only 3% to 5% (sets 09 to 11) show a new top-of-page header on a later page; set 08 is 14.5% and set 12 is 31.5%.
3. A file is split into several segments only by an explicit, tested rule. The first candidate rule: a later page that begins with an email header starts a new segment. Whether that is right (separate emails bound together) or wrong (one thread printed across pages) is settled by sample V8 before the rule is adopted. Until then both readings are kept: the page is flagged `startsWithHeader`, and segments are not split.
4. Attachments: the names listed on an Attachments line are stored on the message. No link to attachment content is made (S-1 finding 6). Each file also records the previous and next file by EFTA number, so a later study can test adjacency ideas without re-parsing.
5. "Document type" is a property of the segment, not the file.

## D2. Measures catalog (first draft)

Every variable has a definition and a unit. "Stored" means read directly; "derived" means computed by pinned code; "predicted" means a model or heuristic output with a confidence.

| Unit | Variable | Definition | Kind |
|---|---|---|---|
| File | pageCount, sizeBytes, sha256 | as read | stored |
| File per check | publicStatus, checkedOn | on the live DOJ site as of the check date: public, changed, absent, gated, unknown; its own table, one row per file per check | derived |
| File | prevFileId, nextFileId | neighbors by EFTA number within the set | derived |
| File | gapBefore | pages missing between the previous file's last page and this file's first | derived |
| Page | widthPt, heightPt, rotation | PDF points and degrees | stored |
| Page x text source | stampNumber, stampMatches | stamp read from text; equals expected number | derived |
| Page x text source | charCount, wordCount | text-layer counts excluding the stamp | derived |
| Page x text source | hasText | charCount above 20 | derived |
| Page x text source | alphaWordShare, wordBoxCoverage | share of words that are 2 to 15 letters only, a text-quality proxy; share of the page its word boxes cover | derived |
| Page | visibleCharCount, invisibleCharCount, paintOrder, contentSha256 | characters by how they are drawn; what the page draws, in order; hash of its drawing instructions | stored |
| Page | imageCount, fullPageImage | embedded images; one covers at least 80% of the page | stored, derived |
| Page | redactionBoxCount, redactionAreaShare | per detector: boxes found, and their summed area over page area | predicted |
| Page | pageKind | photo, text scan, form, blank, other; predicted in phase 2, from inputs phase 1 stores | predicted |
| Word | text, x0, y0, x1, y1, blockNo, lineNo, wordNo, spanNo, isVisible, fontSize, textSource | as read; positions in hundredths of a point on the page as displayed; textSource is dojLayer or an OCR engine name | stored |
| Text run, character | text, box, starting point, font, color, direction | as read | stored |
| PDF object | objectText, streamBytes | every object, and every stream that is not a picture | stored |
| Segment | docType, docTypeConfidence | category from the coded scheme | predicted |
| Segment | pageSpan, language | pages covered; detected language | derived, predicted |
| Message | messageRole | top, quoted, forwarded | derived |
| Message | sentAtRaw, sentAtLocal, utcOffsetMinutes, tzKnown, sentAtUtc | see D5 | stored, derived |
| Message | subjectRaw, subjectNormalized | as printed; with Re and Fwd prefixes removed | stored, derived |
| Message | bodyText, bodyCharCount, quotedTextCharCount | own text only; counts | derived |
| Message | attachmentCount, attachmentNames, attachmentExtensions | from the Attachments line | stored |
| Message | headerLayout, labelOcrDamaged | layout code; a label matched only by fuzzy rule | derived |
| Message | isAutomated | machine-sent mail (itineraries, alerts) | predicted |
| Message | dedupGroupId | messages judged the same email | predicted |
| Party | partyRole, rawString, displayName, emailAddress | as printed, split | stored, derived |
| Party | redactionStatus | none, partial, all, per field; from blank value or overlapping redaction box | derived |
| Identity | identityId, canonicalName, matchMethod, matchConfidence | see D4 | predicted |
| Set | filesPresent, pagesPresent, pagesMissing, gapCount, filesWithdrawn | completeness | derived |

Dropped as a source of information: PDF metadata (S-1 finding 4: blank everywhere). Stored anyway.
The full current list of layer 0 and layer 1 columns, table by table, is `docs/codebook.md`, generated from `schemas/`; this catalog is the starting list.
Not stored: rendered page images (decided 2026-12-15; image studies re-render from the PDFs).

## D3. Validation design

### Principles

1. Development and test are separate. Each labeled sample is split at random before any parser work (in half, except where the samples table says otherwise). A quarter of every test part is sealed and used once, for the figures of a release. The parser is tuned on the development half only; the test half is scored once per release and never inspected to fix individual cases. Without this, accuracy figures measure memorization of the sample.
2. Reference labels are AI-coded for now (decided). Every figure is labeled "provisional, AI-coded reference." When people code later, they code the same items, and agreement between coders is reported (Cohen's kappa for categories, percent exact match for strings).
3. Targets are tested with a confidence interval. A field passes when its measured rate is at or above the target and the lower end of the 95% Wilson interval is no more than 3 points below it. A field that fails is not hidden or dropped: it ships with its measured rate and a `belowTarget` mark in the codebook.
4. Sample size logic. The targets were raised on 2026-12-16 (the first set was judged a little too loose), and tight targets need larger samples: at a measured 98%, 400 items give a lower bound near 96.1% and 800 give 96.8%. Each sample below is the total; the test part is half of it, except V1, where the existing 200 are development and the new 800 are test, and V3, V4, and V5, which are 200 development and 400 test (revised 2026-12-17: 95% of 300 has a lower bound of 91.9% and of 200, 91.0%, so a test part under about 320 items cannot pass rule 3 at a 95% target). At these sizes a parser measured exactly at target passes rule 3 (95% on 400 items has a lower bound of 92.4%). A parser whose true accuracy equals the target still passes only about half the time; at 400 items a true 96% passes about 87% of the time and 97% about 99%. Per-set figures rest on roughly 150 to 200 items each and are reported with their intervals, not judged pass or fail.
5. Stratify by data set always, and by layout, year, and document type where the sample allows. Seeds are recorded. Because the samples are stratified and items cluster within files, intervals are computed with weights by data set and resampling by file (revised 2026-12-17); per-set figures are reported, and rule 3 applies to the weighted figure.
6. Adjudication (agreed 2026-12-16: Mark reviews the disagreements). At 98% targets the AI-coded reference is the weak link: its own error rate is unknown and may exceed 2%, so a correct parser could fail against it, and a parser that copies its mistakes could pass. So every disagreement between the parser and the reference on the test part is looked at against the page by a person (Mark), who is shown the two values unlabeled and in random order and records which one was right (blind adjudication, 2026-12-17). Only disagreements are reviewed, which keeps the work small, and it yields two numbers: the parser's adjudicated accuracy and the reference's error rate. Cases where both are wrong in the same way are measured by adjudicating a random 100 agreements per sample the same way (2026-12-17). Adjudication is never done on a protected page, in any set.

### Samples

| ID | Sample | Size | Unit | Metric | Proposed target |
|---|---|---|---|---|---|
| V1 | Header fields: the existing 200-PDF gold set (development) plus a new test sample from sets 08 to 12 | 200 + 800 | message | exact match after normalization, per field; block detection precision and recall | sender 98%, recipients 95%, date 98%, subject 95% on readable fields; block recall 98%, precision 99% |
| V2 | Document type, all sets; the first 300 are open-coded to build the category list | 1,200 | segment | accuracy, per-class precision and recall, confusion table | 95% overall; no class below 85% recall; email vs. not-email 99% |
| V3 | Page kind for no-text pages | 600 | page | accuracy | 95%; see the limit below |
| V4 | Redaction boxes, email sets, half drawn from pages where a detector fired and half at random | 600 | page | box precision and recall at IoU 0.5; error in area share | recall 95%, precision 95%; mean absolute error in area share under 1 point |
| V5 | Body text | 600 | message | body start and end line correct; character error rate against the page image on 50 | boundaries 95%; error rate reported, no target yet |
| V6 | Identity resolution: pairs the method merged and near-miss pairs it kept apart | 1,000 | pair | pairwise precision and recall | precision 99%, recall 90% |
| V7 | Deduplication | 600 | pair | pairwise precision and recall | precision 99%, recall reported |
| V8 | Files with a top-of-page header on two or more pages | 100 | file | share that are separate items vs. one thread | none; this decides D1 rule 3 |
| V9 | Per-field redaction status, coded on the V1 items | with V1 | field | agreement with reference | 98% |

Training data for the redaction detector is separate from V4. A new Detectron2 Mask R-CNN is trained on boxes labeled in this project (decided 2026-12-16). Sizing guide from the published literature: van Heusden, Meijer, and Marx (2025) trained the same architecture on about 1,000 annotated pages and report results close to final with a fifth of that. Plan: label about 300 pages first, train, measure on the V4 development half, and add pages only while the score still rises. No page is ever in both the training set and V4.

Limit on V3: nobody opens a protected page, in any set (`scope.md` section 2, `phase-1-spec.md` section 6), and none is sent to an AI coder either. Page kind is validated on pages that are not protected; for protected pages the automated label is published as unvalidated. The AI coder is a local model or, for pages that pass the gate, Claude (`scope.md` section 9); its model version and prompt are recorded.

Standing acceptance tests that need no sample: every file in the frozen list is processed or excluded with a reason; every page's stamp matches its expected number; no quoted header overwrites a top header; re-running a stage on the same input gives the same content hash for every table (hash of the sorted rows, not file bytes; `phase-0-spec.md` section 6).

## D4. Identity and node boundary

Evidence: `scoping/s2-findings.md`. Constraints carried over: corpus only, no outside name list (scope principle 9); raw strings kept forever; resolution is a separate table that can be redone; redacted is missing and never resolved.

### Step 1. Clean each party string (deterministic, every rule tested)

Split the raw string into `displayName`, `emailAddress`, and `orgTag` (an all-caps tag in parentheses), and assign one content class:

| contentClass | Meaning | Resolved? |
|---|---|---|
| nameAndAddress, nameOnly, addressOnly | usable | yes |
| singleWord | one word, no address | no; kept as its own unresolved class |
| nameNoAddress | name present, address cut off or redacted | by name only |
| orgTagOnly | name redacted, organization tag visible | never; `orgTag` is kept as an attribute |
| punctuationOnly, blank | nothing usable | never |
| multiParty, contaminated | several names in one field, or another field bled in | sent back to the parser as an error, not resolved |
| protectedPlaceholder | "minor victim", "jane doe", juror and inmate numbers, title-plus-surname placeholders | never |

Address repair is a closed list, not fuzzy matching: a symbol misread for the at sign, and domain misspellings that are one edit from a domain at least 50 times more frequent. Every repair is recorded in `emailAddressRaw` and `emailRepairRule`.

Name normalization: case-folded, "Last, First" reordered, quotes and brackets stripped, initials kept as initials. The normalized form is stored next to the raw one.

### Step 2. Link strings to identities, in descending strength

| Level | Rule | Merged automatically? |
|---|---|---|
| A | same repaired address, and the names with it are compatible (equal, or one is a variant or shortening of the other) | yes |
| B | same normalized full name of two or more words | yes |
| C | names within one letter edit, corroborated by a shared address or a shared organization tag | yes |
| D | names within two edits with no corroboration; or the same address with incompatible names (S-2: 15.6% of addresses) | no; written to a candidates table |
| E | singleWord, orgTagOnly, blank | no |

Each link stores `matchLevel` and the evidence used. Two people who share a full name will be merged at level B; that error is accepted, measured by V6, and split when addresses or organization tags conflict.

### Step 3. Review the head by hand

S-2 finding 4: the 1,000 most frequent keys carry about 79% of strings in the sample. So after the automatic pass, the most frequent identities and their level-D candidates are reviewed by a person in the working tier, and each accept or reject is written to a decisions file kept in `data/` and never committed, because it contains names. The tail is left to the automatic rules. The review cutoff is set by coverage (identities carrying 80% of party strings), not by a fixed count, because the full corpus is about 75 times the sample.

### Identity record

`identityId` (random, D6), `identityType` (person, organization or shared mailbox, automated sender, unknown), `canonicalName`, `orgTags` seen, counts by role, counts in top-level and quoted headers separately, first and last local date seen, `reviewedByHand`.

### Boundary

No boundary is built into the data. Every identity is offered with its counts, and each analysis states its rule (for example: persons with at least k top-level messages). Because quoted headers carry most party data in sets 08 and 12 (S-2 finding 1), every count is kept separately for top-level and quoted messages so an analysis can include or exclude them.

### Attributes

Only what the corpus itself shows: organization tags and email domains. Anything predicted (for example sex from a first name) belongs to a product, is labeled predicted, and reports its error (C-04).

### Known limits

- Single-word strings stay unresolved: 6% to 34% of non-blank strings depending on the set.
- Recall will be lower in the tail than in the head; V6 reports both a per-identity and a volume-weighted figure.
- Unredacted names of victims cannot be detected automatically. Process: any found during review or adjudication go on a protected list in the working tier; identities on it are removed, with their links, from tiers 2 and 3. This catches what a person happens to see, not everything.

## D5. Message internals

1. Time. Store four things: `sentAtRaw` (as printed), `sentAtLocal` (parsed wall-clock time), `utcOffsetMinutes` with `tzKnown`, and `sentAtUtc` only when the offset is printed. S-1 finding 2: most dates outside set 09 carry no zone. No zone is ever assumed. Analyses that need ordering use local time and say that same-day ordering across senders is unreliable.
2. Quoted-copy matching (for chains and dedup) uses normalized subject, sender and recipient strings, and local time within a tolerance window, not exact timestamps. The tolerance is a parameter recorded with the output. Its error is measured by V7.
3. Threads. Thread membership is predicted from quoted-header chains and normalized subjects, and stored as a separate table. It is a product-layer convenience, not part of the parse.
4. Body. `bodyText` is the text between the end of a message's header block and the next header block or quoted-text marker ("wrote:", "Begin forwarded message", "Original Message"). Signatures and legal footers stay in the body, with a predicted `signatureStart` offset so they can be cut later. Nothing is deleted.
5. Labels. Matching tolerates OCR damage seen in S-1 ("fran", "rote") through an explicit variant list built from the label inventory, each variant tested. No open-ended fuzzy matching (the old pipeline's failure mode, C-07).
6. Layout. The parser works from word positions, not from the data set, because layouts are mixed within every set (S-1 finding 9).
7. Attachments: names only (D1 rule 4).
8. Language is detected per segment; non-English mail exists (S-1 finding 11).

## D6. Release tiers

Basis (Mark, 2026-12-15): the general public gets a reduced version; no IRB review is being sought; the project follows best practice and its authors' own ethical judgment as a personal and portfolio project.

| Tier | Who | Contains | Where |
|---|---|---|---|
| 0. Raw | Mark | the DOJ release as downloaded; the list of withdrawn files | local disk only |
| 1. Working | Mark | all layers, including text, names, and addresses | local only, in the git-ignored `data/` folder; never GitHub. Anyone else, including Boaz and Libby, receives results, and data only through tier 2 or 3 unless Mark decides otherwise case by case |
| 2. Research | researchers and reporters, on request | tier 3 plus the message-level tables with parties as index numbers, including who-sent-to-whom links; no names, no addresses | sent on request under short terms of use |
| 3. Public | anyone | reduced, as below | public repository or archive, with the code |

Public tier, proposed contents:

- File and page measures keyed by EFTA number: counts, page kind, document type, text-quality score, redaction measures, completeness and gaps.
- Message measures with no content: local date, message role, counts of recipients, attachment count and extensions, per-field redaction status, automated flag.
- Parties as index numbers with message counts, not linked to individual messages. No names, no addresses.
- Aggregates: topic-model outputs at topic level, time series, network statistics.
- Codebook, datasheet, validation results, and all code.

Never in the public tier: body text or subjects; names or addresses of anyone; anything from a withdrawn file; text of non-email documents (S-1 finding 12: forms with dates of birth, medical details, account numbers); victim placeholders or anyone identified as a victim.

Rules that apply to every tier above 0:

1. Withdrawn files are re-checked against the DOJ site before each release, and removed from tiers 2 and 3.
2. Redacted identities are never inferred.
3. Every release has a version number, a changelog, and a contact for corrections and removal requests.
4. Appearing in the data is not evidence of wrongdoing; the datasheet says so.

Honest limits of this design:

- Pseudonymous IDs in a table keyed by EFTA number are not anonymous. The DOJ files are public, so anyone can open a file and read the sender. The pseudonyms keep the public dataset from being a ready-made name index; they do not prevent re-identification.
- Skipping IRB review is a choice with a cost: if any of this later becomes a thesis, a course product, or a journal submission, the university or the journal may ask for a determination, and it is easier to obtain before data is released than after.

Decided 2026-12-16:

- Tier 2 exists. People appear as index numbers, not names. It is accepted and stated openly that someone working hard could rebuild some identities from it. The proposed difference from tier 3 follows from that: the who-sent-to-whom links are what make rebuilding possible, so they are in tier 2 (on request, with terms: no attempt to re-identify, no redistribution, cite the version) and not in tier 3.
- Naming is pseudonymous by default, with case-by-case exceptions. Proposed procedure for an exception, all conditions required: (a) the person is a public figure and appears in a public role; (b) the specific analysis cannot be reported without the name; (c) the name is used only as it appears in files DOJ still publishes; (d) the person is not a victim or a private individual connected to one; (e) the exception is written into `naming-exceptions.csv` with the product, the reason, and the date before the product is released. An exception covers one product, not the dataset: the tables themselves stay indexed in tiers 2 and 3.
- The index numbers are random, not derived from the name, and the key that maps them to identities exists only in tier 1.

- Decided 2026-12-16: who-sent-to-whom links are in the research tier only; the public tier carries counts, not links.
- Decided 2026-12-16: no message text or subjects in the research tier at first. Revisit when a topic-modeling product needs it; any text release needs name masking with a measured miss rate.
- Who counts as a public figure is decided per case under conditions (a) to (e); the exception log becomes the working definition.

Open points for D6:

3. How are unredacted victim names found in tier 1 so they can be kept out of every other tier?
4. Closed 2026-12-16: solo-selenium is Mark's own work and its decisions are his. Boaz and Libby are presented with results; their agreement is not a condition.
