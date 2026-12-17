"""The shared page-image function (phase-1-spec.md section 8).

No page image is stored anywhere in this project. A program that needs the pixels of a
page (an OCR engine, a redaction detector, the review tool) asks for them here and gets
them in memory.

    reader = PageImageReader(config, Caller.LOCAL_TOOL)
    image = reader.page_image("Data_Set_09", 595160, 1)      # image.samples: 8-bit gray rows, top to bottom

Rules built in:
  - The result is the page as displayed: the page is always rendered, at 96 dpi, the
    resolution of the page images in the release (ruled 2026-12-17). The embedded image is
    never decoded on its own, so nothing the page does not show can be returned.
  - There is no option to save. The pixels go to the calling program only.
  - A protected page is refused unless the caller declares itself a local, non-agentic tool.
    A page with no row in pages is refused the same way, and if the protected-page list is
    missing or out of date every request is refused.
"""
import collections
import enum

from .ids import file_name_from_id
from .protected import ProtectedListError, load_protected

RENDER_DPI = 96
PAGE_SPAN = 1_000_000      # more pages than any file has; packs (fileId, pageNo) into one whole number
PageImage = collections.namedtuple("PageImage", "width height samples method")


class Caller(enum.Enum):
    PROGRAM = "program"                         # any program, the review tool included; never given a protected page
    LOCAL_TOOL = "localNonAgenticTool"          # an OCR engine, a detector, hashing: runs locally, shows no one


class PageRefused(Exception):
    """The page may not be given to this caller."""


class PageImageReader:
    def __init__(self, config, caller=Caller.PROGRAM, familyName="layer1"):
        if not isinstance(caller, Caller):
            raise TypeError("caller must be a Caller")
        self.config = config
        self.caller = caller
        self.familyName = familyName
        self._tables = None
        self._known = {}            # per data set, loaded on first use: {page key: isProtected}
        self._doc = None
        self._docKey = None

    def _load(self, dataSet):
        if self._tables is None:
            self._tables = load_protected(self.config, self.familyName)        # raises when not usable
        if dataSet not in self._known:
            import pyarrow.compute as pc

            def keys(table):
                rows = table.filter(pc.equal(table.column("dataSet"), dataSet))
                return [fileId * PAGE_SPAN + pageNo for fileId, pageNo in
                        zip(rows.column("fileId").to_pylist(), rows.column("pageNo").to_pylist())]
            known, listed = self._tables
            protected = set(keys(listed))
            self._known[dataSet] = {key: key in protected for key in keys(known)}
        return self._known[dataSet]

    def _open(self, dataSet, fileId):
        import pymupdf
        if self._docKey != (dataSet, fileId):
            self.close()
            self._doc = pymupdf.open(self.config.dataRoot / dataSet / file_name_from_id(fileId))
            self._docKey = (dataSet, fileId)
        return pymupdf, self._doc

    def close(self):
        if self._doc is not None:
            self._doc.close()
        self._doc, self._docKey = None, None

    def may_show(self, dataSet, fileId, pageNo):
        """True when this caller may be given the page. Raises PageRefused if the list cannot be used."""
        try:
            known = self._load(dataSet)
        except ProtectedListError as exc:
            raise PageRefused(str(exc)) from None
        isProtected = known.get(int(fileId) * PAGE_SPAN + int(pageNo), True)        # an unknown page counts as protected
        return (not isProtected) or self.caller is Caller.LOCAL_TOOL

    def page_image(self, dataSet, fileId, pageNo):
        """Return PageImage(width, height, samples, method): 8-bit gray pixels of the page as displayed."""
        if not self.may_show(dataSet, fileId, pageNo):
            raise PageRefused("This page is protected or unknown and is given only to a local, non-agentic tool.")
        pymupdf, doc = self._open(dataSet, int(fileId))
        pixmap = doc[int(pageNo) - 1].get_pixmap(dpi=RENDER_DPI, colorspace=pymupdf.csGRAY, alpha=False)
        return PageImage(pixmap.width, pixmap.height, bytes(pixmap.samples), "rendered")
