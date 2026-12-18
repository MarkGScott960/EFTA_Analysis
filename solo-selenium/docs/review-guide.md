# Review guide: word boxes

Version 1, 2026-12-17 (tool version 2). How to label a page in the review tool, so that the same page gets
the same label on another day. The rulings behind these rules are in
`docs/decisions/2026-12-17-phase-1-review.md`, section 3c.

## What is being judged

The tool shows a page and, over it, the boxes of the words in one text source (first: DOJ's own hidden
text layer). The question for each page is: does the text layer match the printed text on the page?

- Only printed text is judged. Handwriting is not: whether a text layer should read handwriting is a choice
  for each analysis, so the page is marked as holding handwriting and the verdict ignores it.
- The page image is 96 dpi. Judge what a careful reader can make out at that resolution; if you cannot read
  a word yourself, it is not a wrong word.

## Steps for one page

1. The page opens as a coarse preview. If it is a photograph or anything that is not a document, press `P`
   ("should be protected"). The page is blanked, logged, and never shown again. Do not reveal it first.
2. If it is a document, press `Space` to reveal it.
3. Press `H` if the page holds handwriting, and `F` if it holds checkboxes, form lines, or table rules.
   These are recorded whatever the verdict.
4. Mark wrong words (below), then give the verdict: `G` good, `B` bad, `S` skip.

## Verdict

| Verdict | When |
|---|---|
| Good | Every box covers at least half of its own word, and you saw no wrong word, no missing printed text, and no extra text |
| Bad | Anything else. A bad page needs at least one marked word, missing-text point, or page reason |
| Skip | You cannot judge the page (unreadable scan, a language you do not read, a page that is nearly all handwriting). A skip needs no reveal |

A page whose printed text is right is good even if handwriting on it was not read: press `H`, then `G`.

## Marking words

Choose what you are marking with `1` to `4`, then click boxes on the page or words in the list.
Clicking a marked box again removes the mark.

| Key | Mark | Rule |
|---|---|---|
| `1` | Wrong text | The word in the layer differs from the printed word in a letter, digit, or punctuation mark a reader would notice. Upper and lower case count. Spacing and line breaks do not |
| `2` | Wrong position | The box covers less than half of its word, or sits on another word |
| `3` | Extra text | The layer has a word where the page has no printed text: a checkbox, a form line, a table rule, a stain, or part of a picture read as characters |
| `4` | Missing text | Printed text with no box. Click the place on the page; one click per missing word or short run |

- A word that is both misread and misplaced is marked wrong text.
- Handwriting with no box is not missing text. Handwriting that the layer did turn into wrong words is
  marked extra text only if the result is noise; otherwise leave it.
- A few stray marks from checkboxes or form lines: click each as extra text. A form full of them: press
  `F`, mark some, press `M`, and give the verdict bad.
- `M` ("not all marked"): past about 10 wrong words on a page, stop clicking and press `M`. Counts of wrong
  words from that page are then known to be a lower bound.

## Page reasons and note

| Key | Reason | When |
|---|---|---|
| `D` | Text in dark region | A word box lies on a blacked-out area. The tool withholds the text of such words on its own (they show as "withheld"); press `D` when you see it happen, or when a dark area has boxes whose text is shown |
| `N` | Not a document | The page is revealed and turns out not to be a document, but is nothing that needs protecting (a blank sheet, a separator). For a photograph use `P` instead |
| `O` | Other | Anything else; say what in the note |

Press `/` to type a note and `Esc` to leave it. Notes use standard keyboard characters. Never copy text
from a page into a note.

## Other keys

`T` shows or hides the boxes. `+` and `-` zoom. `U` goes back one item; labeling it again adds a new line
and the latest line counts.

## What never to do

- Do not open the address anywhere but the private window the tool opens, and do not screenshot a page.
- Do not try to read withheld text another way. Text under a redaction is never recovered.
- Do not write down, in a note or anywhere else, a name or other detail seen on a page.
