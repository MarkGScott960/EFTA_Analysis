"""The review tool: a page beside what was read from it, for a person to label.

It runs only on the machine that holds the release. Rules built in (decision record of
2026-12-17, section 3c, R1 to R8):

  - Every page shown comes from the shared page-image function as an ordinary program, so a
    protected or unknown page is refused, and a page the reviewer reported is never shown again.
  - Nothing is stored but labels: page images go from memory to the browser, marked not to be
    cached. Labels live under data/labels, which is never committed.
  - The text of a word whose box lies on a mostly dark region is never sent to the browser.
  - A page opens as a small thumbnail; the reviewer reveals it.

Review kinds: wordBoxes (the page with the word boxes of one text source). Later kinds add a
module here and reuse sample.py, labels.py, and the server.
"""
from ..runner import StageStop

TOOL_VERSION = 2            # 2: page features, the notAllMarked flag, and the written rules (docs/review-guide.md)
REVIEW_KEYS = ("perSet", "repeatShare", "darkPixelLevel", "darkBoxMinShare", "thumbnailDivisor")
VERDICTS = ("good", "bad", "skip")
# Reasons a reviewer may give for a bad page. The first three can also be put on single words.
WORD_REASONS = ("wrongText", "wrongPosition", "extraText")
PAGE_REASONS = WORD_REASONS + ("missingText", "textInDarkRegion", "notADocument", "other")
# What a page holds, recorded whatever the verdict (ruled 2026-12-17). The verdict judges printed text only:
# handwriting the text layer did not read is a feature of the page, not an error of the layer.
PAGE_FEATURES = ("handwriting", "formMarks")


def review_settings(config):
    settings = config.committed.get("review")
    ok = isinstance(settings, dict) and set(settings) == set(REVIEW_KEYS)
    if ok:
        whole = lambda key, low, high: (isinstance(settings[key], int) and not isinstance(settings[key], bool)
                                        and low <= settings[key] <= high)
        share = lambda key: (isinstance(settings[key], (int, float)) and not isinstance(settings[key], bool)
                             and 0 <= settings[key] <= 1)
        ok = (whole("perSet", 1, 100000) and share("repeatShare") and whole("darkPixelLevel", 1, 255)
              and share("darkBoxMinShare") and settings["darkBoxMinShare"] > 0 and whole("thumbnailDivisor", 2, 32))
    if not ok:
        raise StageStop("config.yaml: 'review' needs perSet (a whole number), repeatShare (0 to 1), darkPixelLevel "
                        "(1 to 255), darkBoxMinShare (above 0, up to 1), and thumbnailDivisor (2 to 32).")
    return settings
