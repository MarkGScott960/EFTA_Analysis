# =============================================================================
# pipeline/core.py — INTEGRATED VERSION
# =============================================================================
# Combines your email extraction pipeline with Epstein Pipeline enhancements:
#   - Multi-backend OCR with fallback chain (PyMuPDF → Surya → Docling)
#   - Per-page OCR confidence scoring
#   - Hybrid NER (spaCy + GLiNER + regex patterns)
#   - 3-pass deduplication (hash → MinHash/LSH → semantic)
#   - Redaction recovery from improperly applied overlays
#   - Your existing email parsing, redaction detection, stylometry
# =============================================================================

from __future__ import annotations

import re
import string
import hashlib
import logging
import numpy as np
import cv2
from pathlib import Path
from PIL import Image, ImageDraw
from dataclasses import dataclass, field
from typing import Optional
from abc import ABC, abstractmethod

log = logging.getLogger(__name__)


# =============================================================================
# OCR RESULT + CONFIDENCE SCORING
# =============================================================================

@dataclass
class OcrResult:
    """Result from a single OCR backend attempt."""
    text: str
    confidence: float  # 0.0 - 1.0 average across all pages
    backend_used: str
    page_confidences: list[float] = field(default_factory=list)


def heuristic_confidence(text: str) -> float:
    """
    Compute a heuristic confidence score for extracted text.
    Used when OCR backend doesn't provide native confidence values.
    
    Considers:
    - Ratio of printable characters to total characters
    - Average word length (too short or too long = suspicious)
    - Presence of common English stop words
    """
    if not text or not text.strip():
        return 0.0

    printable = set(string.printable)
    total_chars = len(text)
    printable_count = sum(1 for c in text if c in printable)
    printable_ratio = printable_count / total_chars if total_chars else 0.0

    words = text.split()
    if not words:
        return 0.0
    
    avg_word_len = sum(len(w) for w in words) / len(words)
    word_len_score = 1.0
    if avg_word_len < 2.0:
        word_len_score = avg_word_len / 2.0
    elif avg_word_len > 12.0:
        word_len_score = max(0.3, 1.0 - (avg_word_len - 12.0) / 20.0)

    stop_words = {"the", "and", "of", "to", "in", "a", "is", "that", "for", "it"}
    lower_words = {w.lower().strip(string.punctuation) for w in words}
    stop_hits = len(stop_words & lower_words)
    stop_score = min(1.0, stop_hits / 3.0)

    confidence = 0.40 * printable_ratio + 0.30 * word_len_score + 0.30 * stop_score
    return round(min(1.0, max(0.0, confidence)), 4)


# =============================================================================
# OCR BACKENDS (Multi-backend fallback chain)
# =============================================================================

class OcrBackendBase(ABC):
    """Abstract base class for OCR backends."""
    name: str = "base"

    @abstractmethod
    def extract(self, pdf_path: Path) -> OcrResult:
        """Extract text from a PDF file."""
        pass

    @abstractmethod
    def extract_page(self, page_img: Image.Image) -> tuple[str, float]:
        """Extract text from a single page image. Returns (text, confidence)."""
        pass


class PyMuPDFBackend(OcrBackendBase):
    """
    Extract existing text layers from PDF using PyMuPDF (fitz).
    Fastest backend — reads embedded text without performing actual OCR.
    Returns empty text for scanned/image-only PDFs.
    """
    name = "pymupdf"

    def extract(self, pdf_path: Path) -> OcrResult:
        try:
            import fitz
        except ImportError:
            raise RuntimeError("PyMuPDF not installed. Install with: pip install pymupdf")

        doc = fitz.open(str(pdf_path))
        pages_text = []
        page_confidences = []
        
        try:
            for page in doc:
                text = page.get_text() or ""
                pages_text.append(text)
                page_confidences.append(heuristic_confidence(text))
        finally:
            doc.close()

        full_text = "\n\n".join(pages_text).strip()
        avg_conf = sum(page_confidences) / len(page_confidences) if page_confidences else 0.0

        return OcrResult(
            text=full_text,
            confidence=round(avg_conf, 4),
            backend_used=self.name,
            page_confidences=page_confidences,
        )

    def extract_page(self, page_img: Image.Image) -> tuple[str, float]:
        # PyMuPDF works on PDF files, not images — this is a no-op
        return "", 0.0


class SuryaBackend(OcrBackendBase):
    """
    OCR using Surya (surya-ocr).
    Handles scanned PDFs, poor-quality images, and multi-column layouts.
    Returns structured text with bounding boxes and character-level confidence.
    Works on CPU (slower) or GPU (fast with CUDA).
    """
    name = "surya"
    _det_predictor = None
    _rec_predictor = None

    def _ensure_model(self):
        if SuryaBackend._det_predictor is not None:
            return
        try:
            from surya.detection import DetectionPredictor
            from surya.recognition import RecognitionPredictor
            log.info("Loading Surya OCR models...")
            SuryaBackend._det_predictor = DetectionPredictor()
            SuryaBackend._rec_predictor = RecognitionPredictor()
        except ImportError:
            raise RuntimeError("surya-ocr not installed. Install with: pip install surya-ocr")

    def extract(self, pdf_path: Path) -> OcrResult:
        self._ensure_model()
        try:
            from surya.ocr import run_ocr
            from pdf2image import convert_from_path
        except ImportError:
            raise RuntimeError("pdf2image not installed. Install with: pip install pdf2image")

        images = convert_from_path(str(pdf_path), dpi=200)
        if not images:
            return OcrResult(text="", confidence=0.0, backend_used=self.name, page_confidences=[])

        languages = [["en"]] * len(images)
        ocr_results = run_ocr(
            images, languages,
            SuryaBackend._det_predictor,
            SuryaBackend._rec_predictor,
        )

        pages_text = []
        page_confidences = []

        for page_result in ocr_results:
            lines = []
            line_confs = []
            for text_line in page_result.text_lines:
                lines.append(text_line.text)
                if hasattr(text_line, "confidence") and text_line.confidence is not None:
                    line_confs.append(float(text_line.confidence))

            page_text = "\n".join(lines)
            pages_text.append(page_text)

            if line_confs:
                page_confidences.append(round(sum(line_confs) / len(line_confs), 4))
            else:
                page_confidences.append(heuristic_confidence(page_text))

        full_text = "\n\n".join(pages_text).strip()
        avg_conf = sum(page_confidences) / len(page_confidences) if page_confidences else 0.0

        return OcrResult(
            text=full_text,
            confidence=round(avg_conf, 4),
            backend_used=self.name,
            page_confidences=page_confidences,
        )

    def extract_page(self, page_img: Image.Image) -> tuple[str, float]:
        self._ensure_model()
        try:
            from surya.ocr import run_ocr
        except ImportError:
            return "", 0.0

        ocr_results = run_ocr(
            [page_img], [["en"]],
            SuryaBackend._det_predictor,
            SuryaBackend._rec_predictor,
        )

        if not ocr_results:
            return "", 0.0

        page_result = ocr_results[0]
        lines = []
        line_confs = []
        for text_line in page_result.text_lines:
            lines.append(text_line.text)
            if hasattr(text_line, "confidence") and text_line.confidence is not None:
                line_confs.append(float(text_line.confidence))

        text = "\n".join(lines)
        conf = sum(line_confs) / len(line_confs) if line_confs else heuristic_confidence(text)
        return text, conf


class DoclingBackend(OcrBackendBase):
    """
    OCR using IBM Docling.
    Good for table-aware extraction and complex document layouts.
    Slower than PyMuPDF and Surya but handles structured documents well.
    """
    name = "docling"

    def extract(self, pdf_path: Path) -> OcrResult:
        try:
            from docling.document_converter import DocumentConverter
        except ImportError:
            raise RuntimeError("Docling not installed. Install with: pip install docling")

        converter = DocumentConverter()
        result = converter.convert(str(pdf_path))
        md_text = result.document.export_to_markdown()

        if not md_text or not md_text.strip():
            return OcrResult(text="", confidence=0.0, backend_used=self.name, page_confidences=[])

        conf = heuristic_confidence(md_text)
        return OcrResult(
            text=md_text.strip(),
            confidence=conf,
            backend_used=self.name,
            page_confidences=[conf],
        )

    def extract_page(self, page_img: Image.Image) -> tuple[str, float]:
        # Docling works on full documents, not single images
        return "", 0.0


class TesseractBackend(OcrBackendBase):
    """
    Classic Tesseract OCR — your original backend.
    Good for clean, high-quality scans.
    """
    name = "tesseract"

    def extract(self, pdf_path: Path) -> OcrResult:
        try:
            from pdf2image import convert_from_path
        except ImportError:
            raise RuntimeError("pdf2image not installed")

        images = convert_from_path(str(pdf_path), dpi=150)
        pages_text = []
        page_confidences = []

        for img in images:
            text, conf = self.extract_page(img)
            pages_text.append(text)
            page_confidences.append(conf)

        full_text = "\n\n".join(pages_text).strip()
        avg_conf = sum(page_confidences) / len(page_confidences) if page_confidences else 0.0

        return OcrResult(
            text=full_text,
            confidence=round(avg_conf, 4),
            backend_used=self.name,
            page_confidences=page_confidences,
        )

    def extract_page(self, page_img: Image.Image) -> tuple[str, float]:
        try:
            import pytesseract
            text = pytesseract.image_to_string(page_img, lang="eng") or ""
            conf = heuristic_confidence(text)
            return text, conf
        except Exception as e:
            log.warning(f"Tesseract failed: {e}")
            return "", 0.0


class EasyOCRBackend(OcrBackendBase):
    """
    EasyOCR backend — good for degraded/noisy scans.
    Uses GPU if available.
    """
    name = "easyocr"
    _reader = None

    def _ensure_reader(self, langs: list[str] = None):
        if EasyOCRBackend._reader is not None:
            return
        try:
            import easyocr
            EasyOCRBackend._reader = easyocr.Reader(langs or ["en"], gpu=True)
        except ImportError:
            raise RuntimeError("easyocr not installed. Install with: pip install easyocr")

    def extract(self, pdf_path: Path) -> OcrResult:
        try:
            from pdf2image import convert_from_path
        except ImportError:
            raise RuntimeError("pdf2image not installed")

        self._ensure_reader()
        images = convert_from_path(str(pdf_path), dpi=150)
        pages_text = []
        page_confidences = []

        for img in images:
            text, conf = self.extract_page(img)
            pages_text.append(text)
            page_confidences.append(conf)

        full_text = "\n\n".join(pages_text).strip()
        avg_conf = sum(page_confidences) / len(page_confidences) if page_confidences else 0.0

        return OcrResult(
            text=full_text,
            confidence=round(avg_conf, 4),
            backend_used=self.name,
            page_confidences=page_confidences,
        )

    def extract_page(self, page_img: Image.Image) -> tuple[str, float]:
        self._ensure_reader()
        try:
            results = EasyOCRBackend._reader.readtext(np.array(page_img))
            text = "\n".join(t for _, t, _ in results)
            # EasyOCR provides per-detection confidence
            if results:
                avg_conf = sum(c for _, _, c in results) / len(results)
            else:
                avg_conf = 0.0
            return text, avg_conf
        except Exception as e:
            log.warning(f"EasyOCR failed: {e}")
            return "", 0.0


# Backend registry
_OCR_BACKENDS = {
    "pymupdf": PyMuPDFBackend,
    "surya": SuryaBackend,
    "docling": DoclingBackend,
    "tesseract": TesseractBackend,
    "easyocr": EasyOCRBackend,
}

# Default fallback chain — try fast/accurate first, fall back to more robust
DEFAULT_OCR_CHAIN = ["pymupdf", "surya", "tesseract", "easyocr", "docling"]


def get_ocr_backend(name: str) -> OcrBackendBase:
    """Instantiate an OCR backend by name."""
    cls = _OCR_BACKENDS.get(name)
    if cls is None:
        raise ValueError(f"Unknown OCR backend: {name}. Choose from: {list(_OCR_BACKENDS.keys())}")
    return cls()


def ocr_with_fallback(
    pdf_path: Path,
    chain: list[str] = None,
    confidence_threshold: float = 0.5,
) -> OcrResult:
    """
    Try OCR backends in order until one produces acceptable text.
    
    Args:
        pdf_path: Path to PDF file
        chain: List of backend names to try in order
        confidence_threshold: Minimum confidence to accept result
        
    Returns:
        OcrResult from the first backend that produces acceptable text
    """
    chain = chain or DEFAULT_OCR_CHAIN
    best_result = None
    
    for backend_name in chain:
        try:
            backend = get_ocr_backend(backend_name)
            result = backend.extract(pdf_path)
            
            if result.text and result.text.strip():
                if result.confidence >= confidence_threshold:
                    log.debug(f"OCR succeeded with {backend_name} (conf={result.confidence:.2f})")
                    return result
                else:
                    log.debug(f"OCR {backend_name} produced low-confidence text ({result.confidence:.2f})")
                    if best_result is None or result.confidence > best_result.confidence:
                        best_result = result
            else:
                log.debug(f"OCR {backend_name} produced empty text")
                
        except RuntimeError as e:
            log.debug(f"OCR backend {backend_name} unavailable: {e}")
        except Exception as e:
            log.warning(f"OCR backend {backend_name} failed: {e}")
    
    # Return best low-confidence result if nothing met threshold
    if best_result:
        log.warning(f"No OCR backend met confidence threshold; using {best_result.backend_used}")
        return best_result
    
    return OcrResult(text="", confidence=0.0, backend_used="none", page_confidences=[])


def ocr_page_with_fallback(
    page_img: Image.Image,
    chain: list[str] = None,
    confidence_threshold: float = 0.5,
) -> tuple[str, float, str]:
    """
    OCR a single page image with fallback chain.
    
    Returns:
        (text, confidence, backend_used)
    """
    chain = chain or ["surya", "tesseract", "easyocr"]
    best = ("", 0.0, "none")
    
    for backend_name in chain:
        try:
            backend = get_ocr_backend(backend_name)
            text, conf = backend.extract_page(page_img)
            
            if text and text.strip():
                if conf >= confidence_threshold:
                    return text, conf, backend_name
                elif conf > best[1]:
                    best = (text, conf, backend_name)
                    
        except Exception as e:
            log.debug(f"Page OCR with {backend_name} failed: {e}")
    
    return best


# =============================================================================
# TEXT EXTRACTION (PyMuPDF — original functions preserved)
# =============================================================================

def open_pdf(pdf_path: str):
    """
    Open a PDF with PyMuPDF and return the document object.
    The caller is responsible for closing it with doc.close().
    """
    import fitz
    return fitz.open(pdf_path)


def extract_text_from_doc(doc, page_index: int) -> str:
    """
    Extract text from one page of an already-open PyMuPDF document.
    Much faster than re-opening the PDF for each page.
    """
    try:
        page = doc[page_index]
        return (page.get_text("text") or "").strip()
    except Exception:
        return ""


def extract_text(pdf_path: str, page_index: int) -> str:
    """
    Single-page extraction via PyMuPDF.
    Opens and closes the PDF each call — kept for compatibility.
    """
    try:
        import fitz
        with fitz.open(pdf_path) as doc:
            return (doc[page_index].get_text("text") or "").strip()
    except Exception:
        return ""


def extract_text_with_dict(pdf_path: str, page_index: int) -> tuple[str, dict]:
    """
    Extract text and text dict from a page.
    Returns (text, text_dict) for layout analysis.
    Used by diagnose.py for detailed page inspection.
    """
    try:
        import fitz
        with fitz.open(pdf_path) as doc:
            page = doc[page_index]
            text = (page.get_text("text") or "").strip()
            text_dict = page.get_text("dict")
            return text, text_dict
    except Exception:
        return "", {}


# =============================================================================
# PAGE CLASSIFIER (enhanced with OCR quality awareness)
# =============================================================================

# Fields that indicate an email header — expanded to catch OCR variants
_HEADER_RE = re.compile(
    r"^\s*(To|From|Subject|Date|Sent|CC|BCC|Reply-To|"
    r"Meet|Otte|Fron|Dale|Oate|Seni|Frem|"  # OCR errors
    r"Tc|Frcm|Subj|Dat[oe]|Sen[dt])\s*:",   # More OCR variants
    re.IGNORECASE | re.MULTILINE,
)


def is_email_page(text: str, min_fields: int) -> bool:
    """Return True if text contains enough email header fields."""
    if not text:
        return False
    hits = {m.group(1).lower()[:2] for m in _HEADER_RE.finditer(text)}  # Use first 2 chars to group OCR variants
    return len(hits) >= min_fields


# =============================================================================
# EMAIL SEGMENTATION (your original logic — preserved)
# =============================================================================

_FIELD_RE = re.compile(
    r"^(To|From|Subject|Date|Sent|CC|BCC|Reply-To|"
    r"Meet|Otte|Fron|Dale|Oate|Seni|Frem|"
    r"Tc|Frcm|Subj|Dat[oe]|Sen[dt])\s*:\s*(.*)$",
    re.IGNORECASE | re.MULTILINE,
)

_FORWARD_RE = re.compile(
    r"(-{3,}\s*Original Message\s*-{3,}|_{3,}|Begin forwarded|Forwarded by|\[Fwd:)",
    re.IGNORECASE,
)

_HEADER_FIELD_NAMES = {"to", "from", "subject", "date", "sent", "cc", "bcc",
                       "tc", "frcm", "subj"}  # Include OCR variants


@dataclass
class EmailRecord:
    """One detected email."""
    start_page:   int
    end_page:     int
    email_from:   str = ""
    email_to:     str = ""
    email_cc:     str = ""
    email_bcc:    str = ""
    subject:      str = ""
    date:         str = ""
    is_forwarded: bool = False
    body_pages:   list = field(default_factory=list)
    ocr_confidence: float = 1.0  # NEW: track OCR quality


def _normalize_field_name(name: str) -> str:
    """Map OCR-mangled field names to canonical names."""
    name = name.lower().strip()
    mapping = {
        "fron": "from", "frem": "from", "frcm": "from",
        "tc": "to",
        "subj": "subject",
        "dale": "date", "oate": "date", "dato": "date", "date": "date",
        "seni": "sent", "sent": "sent", "send": "sent",
        "meet": "to",  # Sometimes "To:" OCRs as "Meet:"
        "otte": "to",
    }
    return mapping.get(name, name)


def find_headers_on_page(text: str, page_num: int) -> list[dict]:
    """
    Find all email header blocks on a page.
    Returns list of dicts with parsed fields and forward flag.
    """
    if not text:
        return []

    lines = text.splitlines()
    matches = []
    for idx, line in enumerate(lines):
        m = _FIELD_RE.match(line.strip())
        if m:
            field_name = _normalize_field_name(m.group(1))
            matches.append((idx, field_name, m.group(2).strip()))

    if not matches:
        return []

    # Find which line indices follow a forward marker
    forward_lines = set()
    for idx, line in enumerate(lines):
        if _FORWARD_RE.search(line):
            for lm in matches:
                if lm[0] > idx:
                    forward_lines.add(lm[0])

    # Cluster matches into header blocks
    clusters = []
    current = [matches[0]]
    for i in range(1, len(matches)):
        gap = matches[i][0] - matches[i-1][0]
        fwd_break = (matches[i][0] in forward_lines and
                     matches[i-1][0] not in forward_lines)
        if gap > 6 or fwd_break:
            clusters.append(current)
            current = [matches[i]]
        else:
            current.append(matches[i])
    clusters.append(current)

    headers = []
    for cluster in clusters:
        names = {c[1] for c in cluster}
        # Check for canonical field names
        canonical = {"to", "from", "subject", "date", "sent", "cc", "bcc"}
        if len(names & canonical) < 2:
            continue

        fdict = {}
        for _, fname, fval in cluster:
            key = "date" if fname == "sent" else fname
            fdict[key] = fval

        is_fwd = cluster[0][0] in forward_lines

        headers.append({
            "from":        fdict.get("from",    ""),
            "to":          fdict.get("to",      ""),
            "cc":          fdict.get("cc",      ""),
            "bcc":         fdict.get("bcc",     ""),
            "subject":     fdict.get("subject", ""),
            "date":        fdict.get("date",    ""),
            "is_forwarded": is_fwd,
            "page_num":    page_num,
        })

    return headers


def segment_pages(page_texts: dict[int, str]) -> list[EmailRecord]:
    """
    Given {page_num: text}, return list of EmailRecords.
    Stitches cross-page emails, splits multi-email pages.
    """
    page_headers = {}
    for pnum, text in page_texts.items():
        page_headers[pnum] = find_headers_on_page(text, pnum)

    emails = []
    open_email: Optional[EmailRecord] = None

    for pnum in sorted(page_texts.keys()):
        headers = page_headers.get(pnum, [])

        if not headers:
            if open_email is not None:
                open_email.end_page = pnum
                open_email.body_pages.append(pnum)
            continue

        for h in headers:
            if open_email is not None:
                open_email.end_page = pnum
                emails.append(open_email)

            open_email = EmailRecord(
                start_page   = pnum,
                end_page     = pnum,
                email_from   = h["from"],
                email_to     = h["to"],
                email_cc     = h["cc"],
                email_bcc    = h["bcc"],
                subject      = h["subject"],
                date         = h["date"],
                is_forwarded = h["is_forwarded"],
                body_pages   = [pnum],
            )

    if open_email is not None:
        emails.append(open_email)

    return emails


# =============================================================================
# REDACTION DETECTION (your Mask R-CNN + OpenCV + NEW: PyMuPDF recovery)
# =============================================================================

_model_cache = {}


def load_maskrcnn(weights_path: Path, confidence: float, device: str):
    """Load Mask R-CNN. Returns predictor or None if unavailable."""
    key = str(weights_path)
    if key in _model_cache:
        return _model_cache[key]

    if not weights_path.exists():
        log.warning(f"Weights not found: {weights_path} — using OpenCV fallback")
        return None

    try:
        from detectron2 import model_zoo
        from detectron2.engine import DefaultPredictor
        from detectron2.config import get_cfg

        cfg = get_cfg()
        cfg.merge_from_file(model_zoo.get_config_file(
            "COCO-InstanceSegmentation/mask_rcnn_X_101_32x8d_FPN_3x.yaml"
        ))
        cfg.MODEL.DEVICE                      = device
        cfg.MODEL.WEIGHTS                     = str(weights_path)
        cfg.MODEL.ROI_HEADS.SCORE_THRESH_TEST = confidence
        cfg.MODEL.ROI_HEADS.NUM_CLASSES       = 1

        predictor = DefaultPredictor(cfg)
        _model_cache[key] = predictor
        log.info(f"Mask R-CNN loaded on {device.upper()}")
        return predictor

    except Exception as e:
        log.warning(f"Mask R-CNN unavailable ({e}) — using OpenCV fallback")
        return None


def detect_redactions_maskrcnn(predictor, page_img: Image.Image,
                                confidence: float) -> list[dict]:
    """Run Mask R-CNN on one page. Returns list of detection dicts."""
    img_bgr = cv2.cvtColor(np.array(page_img), cv2.COLOR_RGB2BGR)
    outputs = predictor(img_bgr)
    instances = outputs["instances"]
    confident = instances[instances.scores > confidence]

    results = []
    for box, score, mask in zip(
        confident.pred_boxes.tensor.tolist(),
        confident.scores.tolist(),
        confident.pred_masks,
    ):
        x1, y1, x2, y2 = [round(v) for v in box]
        mask_arr = mask.cpu().numpy().astype(bool)
        results.append({
            "x1": x1, "y1": y1, "x2": x2, "y2": y2,
            "mask_area": int(mask_arr.sum()),
            "confidence": round(score, 4),
            "method": "maskrcnn",
        })
    return results


def detect_redactions_opencv(page_img: Image.Image,
                              min_area: int, min_w: int, min_h: int) -> list[dict]:
    """
    OpenCV fallback: detect solid black rectangles.
    """
    gray = np.array(page_img.convert("L"))
    _, thresh = cv2.threshold(gray, 30, 255, cv2.THRESH_BINARY_INV)

    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (5, 3))
    closed = cv2.morphologyEx(thresh, cv2.MORPH_CLOSE, kernel)

    contours, _ = cv2.findContours(closed, cv2.RETR_EXTERNAL,
                                    cv2.CHAIN_APPROX_SIMPLE)
    results = []
    for cnt in contours:
        area = cv2.contourArea(cnt)
        if area < min_area:
            continue
        x, y, w, h = cv2.boundingRect(cnt)
        if w < min_w or h < min_h:
            continue
        if h > 0 and (w / h) < 2.0 and area < 10000:
            continue
        results.append({
            "x1": x, "y1": y, "x2": x + w, "y2": y + h,
            "mask_area": int(area),
            "confidence": 1.0,
            "method": "opencv",
        })
    return results


@dataclass
class RedactionRegion:
    """A detected redaction with optional recovered text."""
    page_number: int
    x0: float
    y0: float
    x1: float
    y1: float
    area: float
    text_under: str | None = None
    classification: str = "unknown"  # "proper", "bad_overlay", "recoverable"


def detect_redactions_pymupdf(pdf_path: Path) -> list[RedactionRegion]:
    """
    NEW: Detect redaction regions using PyMuPDF.
    Also attempts to recover text hidden under improperly applied redactions.
    """
    try:
        import fitz
    except ImportError:
        return []

    doc = fitz.open(str(pdf_path))
    results = []
    
    try:
        for page_num, page in enumerate(doc):
            drawings = page.get_drawings()
            page_text_dict = page.get_text("dict")

            for drawing in drawings:
                if drawing.get("fill") is None:
                    continue

                fill_color = drawing.get("fill", (1, 1, 1))
                if isinstance(fill_color, (list, tuple)):
                    brightness = sum(fill_color[:3]) / max(len(fill_color[:3]), 1)
                    if brightness > 0.1:
                        continue
                else:
                    continue

                rect = drawing.get("rect")
                if rect is None:
                    continue

                x0, y0, x1, y1 = rect
                area = abs(x1 - x0) * abs(y1 - y0)

                if area < 100:
                    continue

                # Try to find text underneath this rectangle
                text_under = _get_text_under_rect(page, page_text_dict, x0, y0, x1, y1)

                if text_under:
                    classification = "recoverable"
                else:
                    classification = "proper"

                results.append(RedactionRegion(
                    page_number=page_num + 1,
                    x0=x0, y0=y0, x1=x1, y1=y1,
                    area=area,
                    text_under=text_under,
                    classification=classification,
                ))
    finally:
        doc.close()

    return results


def _get_text_under_rect(page, text_dict: dict, x0: float, y0: float, x1: float, y1: float) -> str | None:
    """Try to extract text that falls within a rectangle region."""
    try:
        import fitz
        rect = fitz.Rect(x0, y0, x1, y1)
        text_parts = []

        for block in text_dict.get("blocks", []):
            if block.get("type") != 0:
                continue
            for line in block.get("lines", []):
                for span in line.get("spans", []):
                    span_rect = fitz.Rect(span["bbox"])
                    if rect.intersects(span_rect):
                        text = span.get("text", "").strip()
                        if text:
                            text_parts.append(text)

        combined = " ".join(text_parts).strip()
        return combined if combined else None
    except Exception:
        return None


def mask_redactions(page_img: Image.Image, detections: list[dict]) -> Image.Image:
    """Paint confirmed redactions white for OCR."""
    masked = page_img.copy()
    draw = ImageDraw.Draw(masked)
    for d in detections:
        draw.rectangle([d["x1"], d["y1"], d["x2"], d["y2"]], fill=(255, 255, 255))
    return masked


def infer_field_context(det: dict, text: str, page_h: int,
                        page_dict: Optional[dict] = None,
                        render_dpi: int = 150) -> str:
    """
    Guess which email field a redaction covers.

    Uses PyMuPDF block coordinates when available (page_dict is the result of
    page.get_text("dict")), which gives the exact vertical position of every
    text span in PDF points.  This is far more accurate than the old approach
    of mapping pixel y-position proportionally to a line index in the plain
    text, which broke whenever there were large blank regions on the page.

    Falls back to the line-index heuristic when page_dict is not supplied.

    Parameters
    ----------
    det        : detection dict with keys x1/y1/x2/y2 in pixels at render_dpi
    text       : plain text of the page (fallback only)
    page_h     : image height in pixels (fallback only)
    page_dict  : output of fitz_page.get_text("dict") — optional but preferred
    render_dpi : DPI used to render the page image (default 150)
    """
    _FIELD_LABELS = ("from", "to", "subject", "date", "sent", "cc", "bcc")

    # ── PyMuPDF-coordinate path ───────────────────────────────────────────────
    if page_dict is not None:
        # Convert detection pixel coords → PDF points
        scale = 72.0 / render_dpi
        det_y1_pt = det["y1"] * scale
        det_y2_pt = det["y2"] * scale

        # Walk every text span; find the one whose vertical centre is closest
        # to the redaction box's vertical centre.
        det_mid = (det_y1_pt + det_y2_pt) / 2.0
        best_dist  = float("inf")
        best_label = "body"

        for block in page_dict.get("blocks", []):
            if block.get("type") != 0:   # 0 = text block
                continue
            for line in block.get("lines", []):
                for span in line.get("spans", []):
                    bbox = span.get("bbox")  # (x0, y0, x1, y1) in points
                    if not bbox:
                        continue
                    span_mid = (bbox[1] + bbox[3]) / 2.0
                    dist = abs(span_mid - det_mid)
                    if dist < best_dist:
                        best_dist = dist
                        span_text = span.get("text", "").lower()
                        # Check if this span looks like a header label
                        for lbl in _FIELD_LABELS:
                            if lbl in span_text and ":" in span_text:
                                best_label = lbl.capitalize()
                                break
                        else:
                            # Not a label span, keep "body" unless we find better
                            if best_label == "body":
                                best_label = "body"
        return best_label

    # ── Fallback: line-index heuristic ────────────────────────────────────────
    if not text:
        return "unknown"
    lines = text.splitlines()
    n = len(lines)
    y_frac = det["y1"] / max(page_h, 1)
    idx = max(0, int(y_frac * n) - 1)
    ctx = " ".join(lines[max(0, idx-2): idx+1]).lower()
    for f in ("from", "to", "subject", "date", "cc", "bcc"):
        if f":{f}" in ctx.replace(" ", "") or f"{f}:" in ctx:
            return f.capitalize()
    return "body"


# =============================================================================
# FONT SIZE + REDACTION EXTENT ESTIMATION (your original)
# =============================================================================

def estimate_font_size(page_img: Image.Image, dpi: int) -> float:
    """Estimate cap-height of body text in pixels via connected components."""
    try:
        gray = np.array(page_img.convert("L"))
        _, thresh = cv2.threshold(gray, 180, 255, cv2.THRESH_BINARY_INV)
        n, _, stats, _ = cv2.connectedComponentsWithStats(thresh, connectivity=8)
        page_w = page_img.width
        heights = [
            stats[i, cv2.CC_STAT_HEIGHT]
            for i in range(1, n)
            if (4 <= stats[i, cv2.CC_STAT_HEIGHT] <= 60 and
                2 <= stats[i, cv2.CC_STAT_WIDTH]  <= 80 and
                stats[i, cv2.CC_STAT_AREA] >= 8 and
                stats[i, cv2.CC_STAT_WIDTH] < page_w * 0.3)
        ]
        if len(heights) >= 10:
            return float(np.median(heights))
    except Exception:
        pass
    return round(10 * dpi / 72, 1)


def estimate_extent(width_px: int, font_px: float) -> dict:
    """Estimate hidden characters and words from redaction box width."""
    if font_px <= 0 or width_px <= 0:
        return {"est_chars": None, "est_words": None}
    char_w = font_px * 0.55
    est_chars = width_px / char_w
    est_words = est_chars / 5.1
    return {
        "est_chars": round(est_chars, 1),
        "est_words": round(est_words, 1),
    }


# =============================================================================
# OCR (upgraded with fallback chain support)
# =============================================================================

def image_quality(page_img: Image.Image) -> float:
    """Laplacian variance — high = sharp/born-digital, low = scanned."""
    gray = np.array(page_img.convert("L"))
    return float(cv2.Laplacian(gray, cv2.CV_64F).var())


def run_tesseract(page_img: Image.Image) -> str:
    """Original Tesseract wrapper — kept for compatibility."""
    try:
        import pytesseract
        return pytesseract.image_to_string(page_img, lang="eng") or ""
    except Exception as e:
        log.warning(f"Tesseract failed: {e}")
        return ""


def run_easyocr(page_img: Image.Image, langs: list) -> str:
    """Original EasyOCR wrapper — kept for compatibility."""
    try:
        import easyocr
        if not hasattr(run_easyocr, "_reader"):
            run_easyocr._reader = easyocr.Reader(langs, gpu=True)
        results = run_easyocr._reader.readtext(np.array(page_img))
        return "\n".join(t for _, t, _ in results)
    except Exception as e:
        log.warning(f"EasyOCR failed: {e}")
        return ""


def ocr_page(page_img: Image.Image, existing_text: str,
             has_text_layer: bool, config) -> tuple[str, str]:
    """
    Run OCR on a page image with fallback chain.
    Returns (text, engine_used).
    """
    # If good text layer exists, use it
    if has_text_layer and len(existing_text.strip()) > 50:
        return existing_text, "text_layer"

    # Try fallback chain for better accuracy
    quality = image_quality(page_img)
    
    # High quality → try Surya first (if available), then Tesseract
    if quality >= getattr(config, 'OCR_QUALITY_THRESHOLD', 200.0):
        text, conf, backend = ocr_page_with_fallback(
            page_img, 
            chain=["surya", "tesseract"],
            confidence_threshold=0.5
        )
        if text:
            return text, backend
        # Fallback to original
        return run_tesseract(page_img), "tesseract"
    else:
        # Low quality → try EasyOCR, then Surya
        text, conf, backend = ocr_page_with_fallback(
            page_img,
            chain=["easyocr", "surya"],
            confidence_threshold=0.3
        )
        if text:
            return text, backend
        return run_easyocr(page_img, getattr(config, 'EASYOCR_LANGS', ["en"])), "easyocr"


# =============================================================================
# CONFIDENCE HELPERS (header, thread, NER)
# =============================================================================

_REDACTED_RE = re.compile(
    r'^\s*(\[redacted\]|\(b\)|b\(|redacted|\*{2,}|_{3,})\s*$',
    re.IGNORECASE
)


def field_confidence(value: str) -> float:
    """
    Return confidence that a header field value is real (not redacted/blank).
    """
    if not value or not value.strip():
        return 0.0
    if _REDACTED_RE.match(value.strip()):
        return 0.0
    return 1.0


def normalise_subject(subject: str) -> str:
    """
    Strip Re:/Fwd: prefixes for thread matching.
    """
    s = subject.strip()
    while True:
        stripped = re.sub(r'^(re|fwd?|fw)\s*:\s*', '', s, flags=re.IGNORECASE)
        if stripped == s:
            break
        s = stripped
    return re.sub(r'\s+', ' ', s).strip().lower()


# =============================================================================
# ENTITY EXTRACTION (Hybrid: spaCy + GLiNER + regex)
# =============================================================================

# Regex patterns for entities NER models often miss
_PHONE_PATTERN = re.compile(r"\b(?:\+?1[-.\s]?)?\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}\b")
_EMAIL_PATTERN = re.compile(r"\b[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}\b")
_ACCOUNT_PATTERN = re.compile(r"\b(?:account|acct|a/c)[\s#:]*\d{4,}\b", re.IGNORECASE)
_ADDRESS_PATTERN = re.compile(
    r"\b\d{1,5}\s+(?:[A-Z][a-z]+\s+){1,3}"
    r"(?:Street|St|Avenue|Ave|Road|Rd|Boulevard|Blvd|Drive|Dr|Lane|Ln|Court|Ct|Place|Pl)\b"
)
_CASE_NUMBER_PATTERN = re.compile(
    r"\b(?:Case|No\.|Docket|Cause)\s*(?:#|No\.?)?\s*\d[\d\-A-Z:/ ]{3,20}\b",
    re.IGNORECASE,
)
_FLIGHT_ID_PATTERN = re.compile(
    r"\b(?:N\d{1,5}[A-Z]{1,2}|(?:Flight|Flt)\s*#?\s*\d{1,6})\b",
    re.IGNORECASE,
)
_FINANCIAL_PATTERN = re.compile(
    r"\$\s?\d{1,3}(?:,\d{3})*(?:\.\d{2})?\b"
    r"|\b\d{1,3}(?:,\d{3})*(?:\.\d{2})?\s*(?:dollars?|USD)\b",
    re.IGNORECASE,
)

REGEX_EXTRACTORS = {
    "PHONE": _PHONE_PATTERN,
    "EMAIL_ADDR": _EMAIL_PATTERN,
    "ACCOUNT": _ACCOUNT_PATTERN,
    "ADDRESS": _ADDRESS_PATTERN,
    "CASE_NUMBER": _CASE_NUMBER_PATTERN,
    "FLIGHT_ID": _FLIGHT_ID_PATTERN,
    "FINANCIAL_AMOUNT": _FINANCIAL_PATTERN,
}

# GLiNER entity labels for zero-shot extraction
GLINER_LABELS = [
    "person", "organization", "location", "date",
    "case number", "flight identifier", "property address",
    "financial amount", "phone number", "email address",
]

_GLINER_LABEL_MAP = {
    "person": "PERSON",
    "organization": "ORGANIZATION",
    "location": "LOCATION",
    "date": "DATE",
    "case number": "CASE_NUMBER",
    "flight identifier": "FLIGHT_ID",
    "property address": "ADDRESS",
    "financial amount": "FINANCIAL_AMOUNT",
    "phone number": "PHONE",
    "email address": "EMAIL_ADDR",
}


@dataclass
class ExtractedEntity:
    """A single extracted entity mention."""
    text: str
    label: str
    start: int | None = None
    end: int | None = None
    confidence: float | None = None
    source: str = "spacy"  # 'spacy', 'gliner', 'regex'


@dataclass
class EntityExtractionResult:
    """Result of entity extraction from a document."""
    person_names: list[str] = field(default_factory=list)
    entities: list[ExtractedEntity] = field(default_factory=list)


def _filter_person_names_basic(names: list[str]) -> list[str]:
    """
    Basic filter for person names during extraction.
    Removes obvious non-names like job titles, days, document artifacts.
    """
    BLOCKLIST = {
        'mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun',
        'page', 'subject', 'date', 'name', 'from', 'to', 'sent',
        'inmate', 'detective', 'lieutenant', 'officer', 'attorney',
        'operations', 'warden', 'staff', 'supervisor', 'coordinator',
        'proffer', 'copy', 'total', 'balance', 'image', 'jpg', 'png',
        'na', 'n/a', 'none', 'unknown', 'redacted', 'assistant',
        'best', 'regards', 'thanks', 'sincerely', 'dear',
    }
    
    filtered = []
    seen = set()
    
    for name in names:
        if not name:
            continue
        name = ' '.join(name.split()).strip()
        
        # Skip short, empty, or seen
        if len(name) < 3 or name.lower() in seen:
            continue
            
        # Skip blocklisted
        if name.lower() in BLOCKLIST:
            continue
            
        # Skip if mostly non-alphabetic
        alpha_count = sum(1 for c in name if c.isalpha())
        if alpha_count < len(name) * 0.5:
            continue
            
        # Skip if contains newlines
        if '\n' in name:
            continue
            
        filtered.append(name)
        seen.add(name.lower())
    
    return filtered


# Lazy-loaded models
_spacy_nlp = None
_gliner_model = None


def _load_spacy():
    """Lazy-load spaCy model."""
    global _spacy_nlp
    if _spacy_nlp is not None:
        return _spacy_nlp
    
    try:
        import spacy
        for model in ["en_core_web_trf", "en_core_web_md", "en_core_web_sm"]:
            try:
                _spacy_nlp = spacy.load(model)
                log.info(f"Loaded spaCy model: {model}")
                return _spacy_nlp
            except OSError:
                continue
        raise ImportError("No spaCy model found")
    except ImportError:
        log.warning("spaCy not installed — NER will use regex only")
        return None


def _load_gliner():
    """Lazy-load GLiNER model."""
    global _gliner_model
    if _gliner_model is not None:
        return _gliner_model
    
    try:
        from gliner import GLiNER
        _gliner_model = GLiNER.from_pretrained("urchade/gliner_medium-v2.1")
        log.info("Loaded GLiNER model")
        return _gliner_model
    except ImportError:
        log.debug("GLiNER not installed — skipping zero-shot NER")
        return None
    except Exception as e:
        log.warning(f"GLiNER failed to load: {e}")
        return None


def extract_entities_hybrid(text: str, use_gliner: bool = True) -> EntityExtractionResult:
    """
    Extract entities using hybrid approach: spaCy + GLiNER + regex.
    
    Args:
        text: Document text to extract from
        use_gliner: Whether to use GLiNER zero-shot extraction
        
    Returns:
        EntityExtractionResult with deduplicated entities
    """
    if not text or len(text.strip()) < 20:
        return EntityExtractionResult()

    entities = []
    seen = set()
    person_names = []

    # 1. spaCy NER
    nlp = _load_spacy()
    if nlp is not None:
        try:
            doc = nlp(text[:100000])  # Limit for memory
            for ent in doc.ents:
                key = (ent.label_, ent.text.lower().strip(), ent.start_char)
                if key not in seen:
                    seen.add(key)
                    entities.append(ExtractedEntity(
                        text=ent.text,
                        label=ent.label_,
                        start=ent.start_char,
                        end=ent.end_char,
                        source="spacy",
                    ))
                    if ent.label_ == "PERSON":
                        name = ent.text.strip()
                        if 3 <= len(name) <= 60 and name not in person_names:
                            person_names.append(name)
        except Exception as e:
            log.warning(f"spaCy extraction failed: {e}")

    # 2. GLiNER zero-shot extraction
    if use_gliner:
        gliner = _load_gliner()
        if gliner is not None:
            try:
                # GLiNER has context limits
                for chunk_start in range(0, len(text), 4000):
                    chunk = text[chunk_start:chunk_start + 4000]
                    predictions = gliner.predict_entities(chunk, GLINER_LABELS, threshold=0.3)
                    
                    for pred in predictions:
                        label = _GLINER_LABEL_MAP.get(pred.get("label", ""), "UNKNOWN")
                        key = (label, pred.get("text", "").lower().strip(), 
                               chunk_start + pred.get("start", 0))
                        if key not in seen:
                            seen.add(key)
                            entities.append(ExtractedEntity(
                                text=pred.get("text", ""),
                                label=label,
                                start=chunk_start + pred.get("start", 0),
                                end=chunk_start + pred.get("end", 0),
                                confidence=pred.get("score", 0.0),
                                source="gliner",
                            ))
                            if label == "PERSON":
                                name = pred.get("text", "").strip()
                                if 3 <= len(name) <= 60 and name not in person_names:
                                    person_names.append(name)
            except Exception as e:
                log.warning(f"GLiNER extraction failed: {e}")

    # 3. Regex patterns
    for entity_type, pattern in REGEX_EXTRACTORS.items():
        for match in pattern.finditer(text):
            key = (entity_type, match.group().lower().strip(), match.start())
            if key not in seen:
                seen.add(key)
                entities.append(ExtractedEntity(
                    text=match.group(),
                    label=entity_type,
                    start=match.start(),
                    end=match.end(),
                    confidence=1.0,
                    source="regex",
                ))

    return EntityExtractionResult(
        person_names=_filter_person_names_basic(person_names),
        entities=entities,
    )


def extract_ner_candidates(body_text: str) -> list[str]:
    """
    Extract PERSON entity candidates from email body.
    Returns list of name strings.
    
    This is the upgraded version using hybrid extraction.
    """
    result = extract_entities_hybrid(body_text, use_gliner=True)
    return filter_ner_candidates(result.person_names)


def filter_ner_candidates(names: list[str]) -> list[str]:
    """
    Filter out obvious non-names from NER results.
    
    Removes:
    - OCR garbage (non-alphabetic strings, newlines)
    - Job titles mistaken as names
    - Document artifacts (file names, IDs)
    - Days/dates
    - Generic words
    - Single short words (likely fragments)
    """
    
    # Blocklist of common false positives (lowercase for comparison)
    BLOCKLIST = {
        # Days
        'mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun',
        'monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday',
        # Email/doc headers
        'page', 'subject', 'date', 'name', 'from', 'to', 'sent', 'cc', 'bcc',
        're', 'fw', 'fwd', 'reply', 'original', 'message',
        # Job titles
        'inmate', 'detective', 'lieutenant', 'officer', 'attorney', 'assistant',
        'operations', 'warden', 'staff', 'supervisor', 'coordinator', 'director',
        'captain', 'sergeant', 'corporal', 'deputy', 'agent', 'specialist',
        'counselor', 'psychologist', 'physician', 'nurse', 'doctor',
        'manager', 'administrator', 'secretary', 'clerk', 'analyst',
        # Legal terms
        'proffer', 'plaintiff', 'defendant', 'witness', 'victim', 'complainant',
        'petitioner', 'respondent', 'counsel', 'judge', 'magistrate',
        # Document artifacts
        'copy', 'total', 'balance', 'prev', 'next', 'attachment', 'exhibit',
        'classification', 'confidential', 'restricted', 'unclassified',
        # File extensions
        'jpg', 'jpeg', 'png', 'gif', 'pdf', 'doc', 'docx', 'xls', 'xlsx',
        # Generic
        'na', 'n/a', 'none', 'unknown', 'redacted', 'illegible',
        'image', 'photo', 'picture', 'figure', 'table', 'chart',
        # Misc
        'best', 'regards', 'thanks', 'sincerely', 'dear', 'hello', 'hi',
    }
    
    # Patterns that indicate non-names
    NON_NAME_PATTERNS = [
        r'^image\d+',           # image001, image002, etc.
        r'^EFTA\d+',            # Document IDs
        r'^\d+[-/]\d+',         # Dates like 07/23/2019
        r'^[A-Z]{2,3}\d{2,}',   # Codes like K11-056U
        r'^\d+$',               # Pure numbers
        r'^[^a-zA-Z]*$',        # No letters at all
        r'\.jpg$|\.png$|\.pdf$', # File extensions
        r'^https?://',          # URLs
        r'@',                   # Email addresses
        r'#\d+',                # ID numbers like #76318-054
    ]
    
    compiled_patterns = [re.compile(p, re.IGNORECASE) for p in NON_NAME_PATTERNS]
    
    filtered = []
    seen = set()  # For deduplication (case-insensitive)
    
    for name in names:
        if not name:
            continue
            
        # Clean up whitespace
        name = ' '.join(name.split())
        name = name.strip()
        
        # Skip empty or too short
        if len(name) < 2:
            continue
        
        # Skip if already seen (case-insensitive)
        name_lower = name.lower()
        if name_lower in seen:
            continue
            
        # Skip if contains newlines (multi-line OCR garbage)
        if '\n' in name or '\r' in name:
            continue
        
        # Skip if mostly non-alphabetic
        alpha_count = sum(1 for c in name if c.isalpha())
        if alpha_count < len(name) * 0.5:
            continue
        
        # Skip if too long (likely a sentence fragment)
        if len(name) > 60:
            continue
            
        # Skip blocklisted words (check each word in multi-word names)
        words = name_lower.split()
        if len(words) == 1 and words[0] in BLOCKLIST:
            continue
            
        # Skip if ALL words are blocklisted (for multi-word entries)
        if all(w in BLOCKLIST for w in words):
            continue
            
        # Skip if matches non-name patterns
        if any(p.search(name) for p in compiled_patterns):
            continue
            
        # Skip all-caps single words under 4 chars (likely acronyms)
        if name.isupper() and len(name) < 4 and ' ' not in name:
            continue
            
        # Skip single first names that are too short (likely fragments)
        if len(words) == 1 and len(name) < 4:
            continue
            
        # Skip entries that look like "Title, Name" format junk
        if name.endswith(',') or name.startswith(','):
            continue
            
        # Skip entries with excessive punctuation
        punct_count = sum(1 for c in name if c in '.,;:!?()[]{}|\\/<>@#$%^&*=+~`')
        if punct_count > 3:
            continue
        
        filtered.append(name)
        seen.add(name_lower)
    
    return filtered


# =============================================================================
# DEDUPLICATION (3-pass: hash → MinHash/LSH → semantic)
# =============================================================================

@dataclass
class DuplicatePair:
    """A pair of documents identified as probable duplicates."""
    doc_id_1: str
    doc_id_2: str
    score: float  # 0.0 - 1.0
    reason: str
    method: str = "exact"  # 'exact', 'minhash', 'semantic'


def content_hash(text: str) -> str:
    """SHA-256 of normalized text."""
    normalized = " ".join(text.lower().split())
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def text_shingles(text: str, k: int = 5) -> set[str]:
    """Generate character k-shingles from normalized text."""
    normalized = " ".join(text.lower().split())
    if len(normalized) < k:
        return {normalized}
    return {normalized[i:i + k] for i in range(len(normalized) - k + 1)}


class Deduplicator:
    """
    Find duplicate documents using multiple strategies.
    
    Three-pass pipeline:
    1. Exact hash — content hash for identical files
    2. MinHash/LSH — near-duplicate detection via shingling
    3. Semantic — embedding cosine similarity for OCR variants
    """
    
    def __init__(
        self,
        threshold: float = 0.90,
        jaccard_threshold: float = 0.80,
        semantic_threshold: float = 0.95,
        shingle_size: int = 5,
        num_perm: int = 128,
    ):
        self.threshold = threshold
        self.jaccard_threshold = jaccard_threshold
        self.semantic_threshold = semantic_threshold
        self.shingle_size = shingle_size
        self.num_perm = num_perm

    def find_duplicates(
        self,
        documents: list[tuple[str, str]],  # [(doc_id, text), ...]
        run_semantic: bool = False,
    ) -> list[DuplicatePair]:
        """
        Run deduplication pipeline.
        
        Args:
            documents: List of (doc_id, text) tuples
            run_semantic: Whether to run semantic pass (requires sentence-transformers)
            
        Returns:
            List of duplicate pairs sorted by score
        """
        pairs = []
        seen_pairs = set()

        # Pass 1: Exact hash
        exact_pairs = self._exact_dedup(documents)
        for p in exact_pairs:
            key = (min(p.doc_id_1, p.doc_id_2), max(p.doc_id_1, p.doc_id_2))
            if key not in seen_pairs:
                seen_pairs.add(key)
                pairs.append(p)
        log.info(f"Exact dedup found {len(exact_pairs)} pairs")

        # Pass 2: MinHash/LSH
        minhash_pairs = self._minhash_dedup(documents)
        for p in minhash_pairs:
            key = (min(p.doc_id_1, p.doc_id_2), max(p.doc_id_1, p.doc_id_2))
            if key not in seen_pairs:
                seen_pairs.add(key)
                pairs.append(p)
        log.info(f"MinHash dedup found {len(minhash_pairs)} new pairs")

        # Pass 3: Semantic (optional, expensive)
        if run_semantic:
            semantic_pairs = self._semantic_dedup(documents)
            for p in semantic_pairs:
                key = (min(p.doc_id_1, p.doc_id_2), max(p.doc_id_1, p.doc_id_2))
                if key not in seen_pairs:
                    seen_pairs.add(key)
                    pairs.append(p)
            log.info(f"Semantic dedup found {len(semantic_pairs)} new pairs")

        pairs.sort(key=lambda p: p.score, reverse=True)
        return pairs

    def _exact_dedup(self, documents: list[tuple[str, str]]) -> list[DuplicatePair]:
        """Pass 1: Exact content hash matching."""
        pairs = []
        hashes = {}
        
        for doc_id, text in documents:
            if text and len(text.strip()) > 50:
                hashes[doc_id] = content_hash(text)

        # Group by hash
        hash_groups = {}
        for doc_id, h in hashes.items():
            hash_groups.setdefault(h, []).append(doc_id)

        for group in hash_groups.values():
            if len(group) < 2:
                continue
            for i in range(len(group)):
                for j in range(i + 1, len(group)):
                    pairs.append(DuplicatePair(
                        doc_id_1=min(group[i], group[j]),
                        doc_id_2=max(group[i], group[j]),
                        score=1.0,
                        reason="exact content hash match",
                        method="exact",
                    ))

        return pairs

    def _minhash_dedup(self, documents: list[tuple[str, str]]) -> list[DuplicatePair]:
        """Pass 2: MinHash/LSH near-duplicate detection."""
        try:
            from datasketch import MinHash, MinHashLSH
        except ImportError:
            log.warning("datasketch not installed — skipping MinHash dedup")
            return []

        pairs = []
        text_docs = [(doc_id, text) for doc_id, text in documents 
                     if text and len(text) > 100]

        if len(text_docs) < 2:
            return pairs

        # Build MinHash signatures
        signatures = {}
        for doc_id, text in text_docs:
            shingles = text_shingles(text, self.shingle_size)
            mh = MinHash(num_perm=self.num_perm)
            for s in shingles:
                mh.update(s.encode("utf-8"))
            signatures[doc_id] = mh

        # Build LSH index
        lsh = MinHashLSH(threshold=self.jaccard_threshold, num_perm=self.num_perm)
        for doc_id, mh in signatures.items():
            try:
                lsh.insert(doc_id, mh)
            except ValueError:
                pass

        # Query for candidates
        seen = set()
        for doc_id, mh in signatures.items():
            candidates = lsh.query(mh)
            for candidate_id in candidates:
                if candidate_id == doc_id:
                    continue
                pair_key = (min(doc_id, candidate_id), max(doc_id, candidate_id))
                if pair_key in seen:
                    continue
                seen.add(pair_key)

                jaccard = signatures[doc_id].jaccard(signatures[candidate_id])
                if jaccard >= self.jaccard_threshold:
                    pairs.append(DuplicatePair(
                        doc_id_1=pair_key[0],
                        doc_id_2=pair_key[1],
                        score=round(jaccard, 4),
                        reason=f"MinHash Jaccard: {jaccard:.2%}",
                        method="minhash",
                    ))

        return pairs

    def _semantic_dedup(self, documents: list[tuple[str, str]]) -> list[DuplicatePair]:
        """Pass 3: Semantic embedding cosine similarity."""
        try:
            from sentence_transformers import SentenceTransformer
        except ImportError:
            log.warning("sentence-transformers not installed — skipping semantic dedup")
            return []

        pairs = []
        text_docs = [(doc_id, text[:2000]) for doc_id, text in documents 
                     if text and len(text) > 50]

        if len(text_docs) < 2:
            return pairs

        log.info(f"Computing semantic embeddings for {len(text_docs)} documents...")
        model = SentenceTransformer("all-MiniLM-L6-v2")
        texts = [t for _, t in text_docs]
        doc_ids = [d for d, _ in text_docs]

        embeddings = model.encode(texts, batch_size=32, show_progress_bar=False, 
                                   normalize_embeddings=True)

        # Cosine similarity matrix
        sim_matrix = np.dot(embeddings, embeddings.T)

        for i in range(len(doc_ids)):
            for j in range(i + 1, len(doc_ids)):
                sim = float(sim_matrix[i, j])
                if sim >= self.semantic_threshold:
                    pairs.append(DuplicatePair(
                        doc_id_1=min(doc_ids[i], doc_ids[j]),
                        doc_id_2=max(doc_ids[i], doc_ids[j]),
                        score=round(sim, 4),
                        reason=f"semantic similarity: {sim:.2%}",
                        method="semantic",
                    ))

        return pairs


# =============================================================================
# CONVENIENCE FUNCTION: Process PDF with all enhancements
# =============================================================================

def process_pdf_enhanced(
    pdf_path: Path,
    ocr_chain: list[str] = None,
    ocr_confidence_threshold: float = 0.5,
    use_gliner: bool = True,
    detect_redaction_recovery: bool = True,
) -> dict:
    """
    Process a PDF with all integrated enhancements.
    
    Returns a dict with:
        - ocr_result: OcrResult from best backend
        - page_texts: dict[int, str] per-page text
        - emails: list[EmailRecord] detected emails
        - entities: EntityExtractionResult
        - recovered_redactions: list[RedactionRegion] with text_under
    """
    ocr_chain = ocr_chain or DEFAULT_OCR_CHAIN
    
    # 1. Multi-backend OCR
    ocr_result = ocr_with_fallback(pdf_path, ocr_chain, ocr_confidence_threshold)
    
    # 2. Per-page text extraction for email parsing
    import fitz
    doc = fitz.open(str(pdf_path))
    page_texts = {}
    try:
        for i, page in enumerate(doc):
            page_texts[i + 1] = page.get_text() or ""
    finally:
        doc.close()
    
    # If PyMuPDF text is poor, use OCR result split by pages
    total_pymupdf = sum(len(t) for t in page_texts.values())
    if total_pymupdf < 100 and ocr_result.text:
        # Fallback: split OCR text evenly across pages
        pages = ocr_result.text.split("\n\n")
        for i, text in enumerate(pages):
            if i + 1 in page_texts:
                page_texts[i + 1] = text
    
    # 3. Email segmentation
    emails = segment_pages(page_texts)
    
    # 4. Entity extraction
    entities = extract_entities_hybrid(ocr_result.text, use_gliner=use_gliner)
    
    # 5. Redaction recovery
    recovered_redactions = []
    if detect_redaction_recovery:
        recovered_redactions = detect_redactions_pymupdf(pdf_path)
    
    return {
        "ocr_result": ocr_result,
        "page_texts": page_texts,
        "emails": emails,
        "entities": entities,
        "recovered_redactions": recovered_redactions,
    }
