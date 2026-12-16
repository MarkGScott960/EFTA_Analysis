# =============================================================================
# config.py  —  edit this file only, nothing else needs to change
# =============================================================================

from pathlib import Path

# -----------------------------------------------------------------------------
# PATHS
# -----------------------------------------------------------------------------

# Where your PDFs live (Linux-side copy)
PDF_DIR = Path("/home/markg/epstein_data")

# Where the output CSV and logs go (Windows-side)
OUTPUT_DIR = Path("/mnt/c/Users/markg/DOJ_Emails/EmailExtract/Pull_4")

# Derived paths — do not edit
OUTPUT_CSV   = OUTPUT_DIR / "headers.csv"
PROGRESS_LOG = OUTPUT_DIR / "progress.log"   # one filepath per line = done
ERROR_LOG    = OUTPUT_DIR / "errors.log"
WEIGHTS_PATH = Path(__file__).resolve().parent / "weights" / "model_final.pth"   # repo-relative (was ~/epstein_pipeline/weights)

# -----------------------------------------------------------------------------
# PERFORMANCE
# -----------------------------------------------------------------------------

# Max pages per PDF — skip huge rosters, flight logs, forms
# PDFs with more pages than this are skipped entirely
MAX_PAGES_PER_PDF = 200

# Number of parallel worker processes for PDF rendering + text extraction
# Good starting point: number of CPU cores minus 1
NUM_WORKERS = 11

# GPU device — "cuda" for RTX 4070, "cpu" as fallback
DEVICE = "cuda"

# DPI for rendering pages sent to Mask R-CNN
# 150 = fast and accurate enough; raise to 200 if small redactions are missed
RENDER_DPI = 150
RENDER_BATCH_SIZE = 50

# -----------------------------------------------------------------------------
# REDACTION DETECTION
# -----------------------------------------------------------------------------

# Mask R-CNN confidence threshold (0–1)
# Lower = catch more redactions but more false positives
REDACTION_CONFIDENCE = 0.5

# OpenCV fallback settings (used when Mask R-CNN is unavailable)
# Minimum pixel area to count as a redaction — kills speckle noise
MIN_REDACTION_AREA   = 2000   # px²  raise if still getting false positives
MIN_REDACTION_WIDTH  = 40     # px
MIN_REDACTION_HEIGHT = 8      # px

# -----------------------------------------------------------------------------
# EMAIL DETECTION
# -----------------------------------------------------------------------------

# Minimum distinct header fields (To/From/Subject etc.) to classify as email
MIN_EMAIL_FIELDS = 2

# -----------------------------------------------------------------------------
# OCR
# -----------------------------------------------------------------------------

# Laplacian variance threshold — above = Tesseract, below = EasyOCR
OCR_QUALITY_THRESHOLD = 200.0

TESSERACT_CMD  = "tesseract"   # on Linux this is just the command name
EASYOCR_LANGS  = ["en"]
