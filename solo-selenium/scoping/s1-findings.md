# S-1 findings: corpus profile

Run 2026-12-15 by Mark with `run-profile.bat`. 17,844 files, 0 errors, 0.7 minutes on 15 workers. Seed 20261215. Full tables: `../data/scoping/profile-summary.md` (git-ignored). This file holds only aggregate results and is safe to commit.

Limits: header counts use a rough heuristic, not a validated parser. Large sets are sampled (2,000 random files each, plus long files and runs of consecutive files), so rates carry sampling error of roughly plus or minus 2 points. Long files were read to 300 pages.

## Findings, most consequential first

1. **Every page carries its expected EFTA number in the text layer.** 100% of 79,421 pages read, in every set. The file name plus page index predicts the stamp on the page. Consequence: the EFTA page number is a reliable page label and a mismatch is a reliable error signal. (It is not used alone as the key: five files in set 09 overlap the next file's number, G-2.)

2. **Most dates have no time zone.** Share of header dates with no zone: set 08 63%, set 09 31%, set 10 62%, set 11 83%, set 12 98%. Only set 09 mostly carries a numeric offset (60%). Consequence: a true UTC time cannot be computed for most messages. The schema must store local wall-clock time and a flag for whether the zone is known; ordering and matching across time zones is approximate and has to say so. This also limits the quoted-copy matching planned in H-01.

3. **Redactions are in the pixels, not in the PDF structure.** No annotations anywhere. Every file has vector drawings, but none is a dark filled rectangle of redaction size (first 3 pages checked). Page 1 text is 90% to 98% invisible in the email sets: a page image with a hidden OCR layer, as the handoff said. Consequence: redaction can only be measured by image-based detection (Mask R-CNN, OpenCV). Not yet known: what the vector drawings are.

4. **PDF metadata is empty.** Producer, creator, title, author, and dates are blank in every set (one file in set 04 excepted). Consequence: nothing about production history can be read from metadata. Still stored, but expect blanks.

5. **A file with an email starts with that email.** The first header is on page 1 in at least 99.5% of header-bearing files. Later pages that begin with a new header: set 08 37% of later pages, sets 09 to 11 about 10% to 12%, set 12 18%. Files with a top-of-page header on two or more pages: set 08 14.5%, sets 09 to 11 3% to 5%, set 12 31.5%. Whether those are separate documents or one printed thread is not known and needs a coded sample (V8 in `../scope-decisions.md`).

6. **Attachments are not found next to their emails.** Emails that list attachments are not longer than others, and the file after them is header-less at about the baseline rate (set 08: 38% vs. 34%; set 09: 26% vs. 26%; set 11: 13% vs. 9%; set 10 has only 20 cases). Consequence: attachment names can be stored, but linking an attachment to its content is not supported by this evidence and is left as a future derived table. Extensions named: pdf, docx, htm, jpg, xlsx, zip, doc, wpd.

7. **Long files are mostly not email.** Files over 20 pages with no header at all: set 08 80%, set 09 77%, set 10 80%; set 11 is the exception at 34%. So the quarter of all pages that sit in long files (manifest) is largely non-email material.

8. **Emails are not only in sets 08 to 11.** Set 12: 53% of its 175 files have a header. Set 04: 5 files. Sets 01 to 03 and 05 to 07: none.

9. **Header layout is mixed inside every set, not one layout per set.** Value on the label line: set 08 35%, set 09 79%, set 10 35%, set 11 25%, set 12 14%. The parser cannot switch on the set.

10. **OCR damages the labels themselves.** The label inventory shows "fran" for From (150 files in sets 10 and 11), "rote" and "ote" for wrote, "ours" and "flours" for hours. Label matching must tolerate OCR error, and the damaged forms belong in the tests.

11. **Non-email formats seen in the label inventory** (starting list for the document-type sample, not a classification):
    - calendar entries (dtstamp, attendee, organizer, event, start date, "has the following alarms"): sets 08, 09
    - travel itineraries (record locator, arriving, departing, baggage, "pdf itinerary attachment"): sets 09, 11
    - legal transcripts (the witness, appearances, in re): sets 07, 09
    - police or investigative reports and phone records (suspect, officer, call type, itemized details for): set 04
    - intercept or evidence forms (intercept date, medium, enclosure): set 05
    - financial statements (primary account, account number, investment products): set 10
    - network or web logs (source ip, destination ip, bytes sent): set 10
    - personnel-style forms (employee name, date of birth, marital status, blood type, current medication): set 01
    - at least some French-language mail ("objet"): set 11

12. **Sensitive personal fields exist outside email.** Set 01 forms carry dates of birth, medical details, and addresses; sets 04 and 10 carry account numbers. Consequence for release tiers: text from non-email documents is not public-tier material.

13. **Pages without text.** Sets 01 and 02: 82% to 87% (photo sets). Sets 03 and 05: about 40%. Email sets: 3% to 11%. Among header-less files in set 09, 46% have no text on any page.

14. **Size and time.** About 395 million words in total (set 09: 200 million; set 10: 118 million; set 11: 70 million). Plain text extraction costs about 0.011 seconds per page on one worker, so roughly 35 minutes for all 2.73 million pages on 15 workers; word positions will cost more and are not yet timed.

15. **Geometry.** Rotated pages: 25% of set 02 files. Mixed page sizes within a file: 92% of set 03, 85% of set 04. Coordinates must be stored with page size and rotation.
