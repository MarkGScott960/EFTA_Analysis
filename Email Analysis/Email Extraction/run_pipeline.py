#!/usr/bin/env python3
# =============================================================================
# run_pipeline.py
# =============================================================================
# Usage:
#   python run_pipeline.py              # process all PDFs
#   python run_pipeline.py --no-resume  # reprocess everything
#   python run_pipeline.py --no-ocr     # skip OCR
#   python run_pipeline.py --no-detect  # skip redaction detection
#   python run_pipeline.py --no-ner     # skip NER
#   python run_pipeline.py --limit 100  # process first N PDFs (for testing)
# =============================================================================

import argparse
import csv
import logging
import sys
import traceback
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path

PROJECT_ROOT = Path(__file__).parent
sys.path.insert(0, str(PROJECT_ROOT))

import config
from pipeline.core import (
    open_pdf, extract_text_from_doc,
    is_email_page, segment_pages,
    load_maskrcnn, detect_redactions_maskrcnn, detect_redactions_opencv,
    mask_redactions, infer_field_context,
    estimate_font_size, estimate_extent,
    ocr_page, image_quality,
    field_confidence, normalise_subject, extract_ner_candidates,
)

# =============================================================================
# LOGGING
# =============================================================================

def setup_logging():
    config.OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    log_file = config.OUTPUT_DIR / f"pipeline_{datetime.now():%Y%m%d_%H%M%S}.log"
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)-8s %(message)s",
        datefmt="%H:%M:%S",
        handlers=[
            logging.FileHandler(log_file),
            logging.StreamHandler(sys.stdout),
        ]
    )
    return logging.getLogger(__name__)


# =============================================================================
# CSV COLUMNS
# =============================================================================

CSV_COLUMNS = [
    "filename", "dataset", "filepath",
    "email_from", "email_to", "email_cc", "email_bcc",
    "subject", "date", "is_forwarded", "start_page", "end_page",
    "redaction_count", "est_chars_redacted", "est_words_redacted",
    "redaction_density_pct", "redacted_fields",
    "from_confidence", "to_confidence",
    "thread_id", "thread_from_confidence",
    "ner_candidates", "ner_confidence",
    "style_cluster_id", "style_match_confidence", "sender_embedding_zscore",
    "body_text", "ocr_engine",
    "total_pages", "email_pages", "processed_at",
]


# =============================================================================
# CSV + RESUME
# =============================================================================

def open_csv(path: Path, resume: bool):
    exists = path.exists()
    mode   = "a" if (resume and exists) else "w"
    f      = open(path, mode, newline="", encoding="utf-8")
    writer = csv.DictWriter(f, fieldnames=CSV_COLUMNS, extrasaction="ignore")
    if mode == "w" or not exists:
        writer.writeheader()
        f.flush()
    return f, writer


def load_done(progress_log: Path) -> set:
    if not progress_log.exists():
        return set()
    return set(progress_log.read_text().splitlines())


def mark_done(progress_log: Path, filepath: str):
    with open(progress_log, "a") as f:
        f.write(filepath + "\n")


def log_error(error_log: Path, filepath: str, error: str):
    with open(error_log, "a") as f:
        f.write(f"{filepath}\t{error}\n")


# =============================================================================
# THREAD TRACKER
# =============================================================================

class ThreadTracker:
    def __init__(self):
        self._map:     dict[str, int] = {}
        self._counter: int = 0

    def get_or_create(self, subject: str):
        if not subject or len(subject.strip()) < 3:
            return None
        norm = normalise_subject(subject)
        if not norm or len(norm) < 3:
            return None
        if norm not in self._map:
            self._counter += 1
            self._map[norm] = self._counter
        return self._map[norm]


# =============================================================================
# PARALLEL TEXT EXTRACTION
# =============================================================================

def extract_all_pages_parallel(doc, total_pages: int) -> tuple[dict, list]:
    """
    Extract text from all pages in parallel using NUM_WORKERS threads.

    Key change from previous version:
      - 'doc' is an already-open PyMuPDF document object, opened ONCE
        before this function is called.
      - Each thread reads its page directly from the in-memory document
        rather than reopening the file from disk.
      - For a 7,778-page PDF this means 1 file open instead of 7,778.

    Returns (page_texts dict, page_dicts dict, email_page_nums list) sorted by page number.
    """
    page_texts      = {}
    page_dicts      = {}
    email_page_nums = []

    def extract_one(page_index: int):
        text = extract_text_from_doc(doc, page_index)
        # Also grab the block dict for accurate field-context inference
        try:
            pdict = doc[page_index].get_text("dict")
        except Exception:
            pdict = None
        return page_index + 1, text, pdict   # return 1-based page number

    with ThreadPoolExecutor(max_workers=config.NUM_WORKERS) as pool:
        futures = {pool.submit(extract_one, i): i for i in range(total_pages)}
        for future in as_completed(futures):
            pnum, text, pdict = future.result()
            page_texts[pnum] = text
            page_dicts[pnum] = pdict
            if is_email_page(text, config.MIN_EMAIL_FIELDS):
                email_page_nums.append(pnum)

    # as_completed returns in completion order — re-sort by page number
    email_page_nums.sort()
    return page_texts, page_dicts, email_page_nums


# =============================================================================
# PER-PDF PROCESSOR
# =============================================================================

def process_pdf(pdf_path: Path, args, predictor,
                thread_tracker: ThreadTracker) -> list[dict]:
    """
    Process one PDF end-to-end.
    - PDF is opened ONCE with PyMuPDF and kept open for the entire function
    - Text extraction runs across all pages in parallel (NUM_WORKERS threads)
      all reading from the single open document — no repeated file I/O
    - Pages are rendered in batches (RENDER_BATCH_SIZE) via pdf2image
    - Only pages that actually need an image are rendered
    Returns a list of row dicts (one per detected email).
    """
    from pdf2image import convert_from_path

    pdf_str  = str(pdf_path)
    dataset  = pdf_path.parent.name
    filename = pdf_path.name

    # Open the PDF once — all text extraction reads from this object
    doc = open_pdf(pdf_str)
    try:
        total_pages = len(doc)

        # Text extraction + page classification — parallel, single file open
        page_texts, page_dicts, email_page_nums = extract_all_pages_parallel(doc, total_pages)

    finally:
        # Always close the document, even if extraction fails
        doc.close()

    if not email_page_nums:
        return []

    # Segment emails
    emails = segment_pages(page_texts)
    if not emails:
        return []

    email_page_set = set(email_page_nums)
    rows = []

    for email in emails:
        redaction_count  = 0
        total_est_chars  = 0.0
        total_est_words  = 0.0
        redacted_fields  = []
        body_parts       = []
        ocr_engines_used = []

        # Build the list of pages for this email, capped at total_pages
        page_range = [
            p for p in range(email.start_page, email.end_page + 1)
            if p <= total_pages
        ]

        # Process pages in batches to avoid re-opening the PDF every page
        for batch_start in range(0, len(page_range), config.RENDER_BATCH_SIZE):
            batch_pages = page_range[batch_start: batch_start + config.RENDER_BATCH_SIZE]

            # Only render pages that actually need an image:
            #   - detection is on  AND this page is an email page, OR
            #   - OCR is on (we need the image to OCR it)
            pages_needing_image = {
                p for p in batch_pages
                if (not args.no_detect and p in email_page_set)
                or (not args.no_ocr)
            }

            # Render the whole contiguous batch in a single pdf2image call
            batch_images: dict[int, object] = {}
            if pages_needing_image:
                first = batch_pages[0]
                last  = batch_pages[-1]
                imgs  = convert_from_path(
                    pdf_str, dpi=config.RENDER_DPI,
                    first_page=first, last_page=last
                )
                # imgs is aligned to batch_pages (index 0 = first page in batch)
                for i, p in enumerate(batch_pages):
                    if p in pages_needing_image:
                        batch_images[p] = imgs[i]

            for pnum in batch_pages:
                page_text = page_texts.get(pnum, "")
                has_text  = len(page_text.strip()) > 50
                page_img  = batch_images.get(pnum)   # None if not rendered

                page_h = page_img.height if page_img is not None else 1000

                # Detection on email pages only
                detections = []
                if not args.no_detect and pnum in email_page_set and page_img is not None:
                    if predictor is not None:
                        detections = detect_redactions_maskrcnn(
                            predictor, page_img, config.REDACTION_CONFIDENCE
                        )
                    else:
                        detections = detect_redactions_opencv(
                            page_img,
                            config.MIN_REDACTION_AREA,
                            config.MIN_REDACTION_WIDTH,
                            config.MIN_REDACTION_HEIGHT,
                        )

                # Font size estimate
                if page_img is not None:
                    font_px = estimate_font_size(page_img, config.RENDER_DPI)
                else:
                    font_px = round(10 * config.RENDER_DPI / 72, 1)

                for det in detections:
                    redaction_count += 1
                    ext = estimate_extent(det["x2"] - det["x1"], font_px)
                    if ext["est_chars"]:
                        total_est_chars += ext["est_chars"]
                    if ext["est_words"]:
                        total_est_words += ext["est_words"]
                    field_ctx = infer_field_context(
                        det, page_text, page_h,
                        page_dict=page_dicts.get(pnum),
                        render_dpi=config.RENDER_DPI,
                    )
                    if field_ctx not in redacted_fields:
                        redacted_fields.append(field_ctx)

                # OCR or direct text extraction
                if not args.no_ocr and page_img is not None:
                    masked = mask_redactions(page_img, detections)
                    ocr_text, engine = ocr_page(
                        masked, page_text, has_text, config
                    )
                    body_parts.append(ocr_text)
                    ocr_engines_used.append(engine)
                else:
                    # Use direct PyMuPDF text when OCR is disabled
                    if page_text:
                        body_parts.append(page_text)

                # Free image memory immediately after processing each page
                if page_img is not None:
                    del page_img
                    batch_images.pop(pnum, None)

        # Redaction density
        body_text     = "\n\n".join(filter(None, body_parts))
        visible_chars = len(body_text.replace(" ", "").replace("\n", ""))
        total_chars   = visible_chars + total_est_chars
        density_pct   = round(
            (total_est_chars / total_chars * 100) if total_chars > 0 else 0.0, 2
        )
        ocr_engine = (
            max(set(ocr_engines_used), key=ocr_engines_used.count)
            if ocr_engines_used else "none"
        )

        # Confidence: header
        from_conf = field_confidence(email.email_from)
        to_conf   = field_confidence(email.email_to)

        # Confidence: thread
        thread_id = thread_tracker.get_or_create(email.subject)

        # Confidence: NER
        ner_candidates = []
        ner_confidence = ""
        if not getattr(args, 'no_ner', False) and body_text:
            ner_candidates = extract_ner_candidates(body_text)
            if ner_candidates:
                ner_confidence = "0.4"

        rows.append({
            "filename":  filename,
            "dataset":   dataset,
            "filepath":  pdf_str,
            "email_from":    email.email_from,
            "email_to":      email.email_to,
            "email_cc":      email.email_cc,
            "email_bcc":     email.email_bcc,
            "subject":       email.subject,
            "date":          email.date,
            "is_forwarded":  int(email.is_forwarded),
            "start_page":    email.start_page,
            "end_page":      email.end_page,
            "redaction_count":       redaction_count,
            "est_chars_redacted":    round(total_est_chars, 1),
            "est_words_redacted":    round(total_est_words, 1),
            "redaction_density_pct": density_pct,
            "redacted_fields":       ",".join(redacted_fields),
            "from_confidence":       from_conf,
            "to_confidence":         to_conf,
            "thread_id":             thread_id if thread_id else "",
            "thread_from_confidence": "",
            "ner_candidates":        ",".join(ner_candidates),
            "ner_confidence":        ner_confidence,
            "style_cluster_id":        "",
            "style_match_confidence":  "",
            "sender_embedding_zscore": "",
            "body_text":   body_text[:5000],
            "ocr_engine":  ocr_engine,
            "total_pages":   total_pages,
            "email_pages":   len(email_page_nums),
            "processed_at":  datetime.now().isoformat(),
        })

    return rows


# =============================================================================
# MAIN
# =============================================================================

def main():
    parser = argparse.ArgumentParser(description="Epstein FOIA pipeline")
    parser.add_argument("--no-resume", action="store_true")
    parser.add_argument("--no-ocr",    action="store_true")
    parser.add_argument("--no-detect", action="store_true")
    parser.add_argument("--no-ner",    action="store_true")
    parser.add_argument("--limit",     type=int, default=None)
    args = parser.parse_args()

    log = setup_logging()
    config.OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    log.info(f"Scanning {config.PDF_DIR} ...")
    pdf_files = sorted(config.PDF_DIR.rglob("*.pdf"))
    log.info(f"Found {len(pdf_files):,} PDFs")

    if args.limit:
        pdf_files = pdf_files[:args.limit]
        log.info(f"Limited to first {args.limit}")

    resume = not args.no_resume
    done   = load_done(config.PROGRESS_LOG) if resume else set()
    if done:
        log.info(f"Resuming — {len(done):,} already done")
    pdf_files = [p for p in pdf_files if str(p) not in done]
    log.info(f"Processing {len(pdf_files):,} PDFs")

    if not pdf_files:
        log.info("Nothing to do.")
        return

    predictor = None
    if not args.no_detect:
        predictor = load_maskrcnn(
            config.WEIGHTS_PATH,
            config.REDACTION_CONFIDENCE,
            config.DEVICE,
        )

    log.info(f"Using {config.NUM_WORKERS} workers for parallel text extraction")

    thread_tracker = ThreadTracker()
    csv_file, writer = open_csv(config.OUTPUT_CSV, resume)

    try:
        from tqdm import tqdm
        pbar = tqdm(
            pdf_files, 
            unit="pdf", 
            dynamic_ncols=True,
            smoothing=0.05,  # Longer moving average for stable speed
            mininterval=1.0,  # Update once per second
        )
    except ImportError:
        pbar = pdf_files

    n_emails     = 0
    n_redactions = 0
    n_errors     = 0

    for pdf_path in pbar:
        try:
            rows = process_pdf(pdf_path, args, predictor, thread_tracker)

            if rows:
                writer.writerows(rows)
                csv_file.flush()
                n_emails     += len(rows)
                n_redactions += sum(r["redaction_count"] for r in rows)

            mark_done(config.PROGRESS_LOG, str(pdf_path))

            if hasattr(pbar, 'set_postfix'):
                pbar.set_postfix(
                    emails=n_emails,
                    redactions=n_redactions,
                    errors=n_errors,
                    refresh=False,
                )

        except KeyboardInterrupt:
            log.info("Interrupted — progress saved")
            break

        except Exception as e:
            n_errors += 1
            log.error(f"Error on {pdf_path.name}: {e}")
            log_error(config.ERROR_LOG, str(pdf_path),
                      traceback.format_exc(limit=2).strip())
            continue

    csv_file.close()

    log.info("=" * 50)
    log.info(f"Complete")
    log.info(f"  Emails found   : {n_emails:,}")
    log.info(f"  Redactions     : {n_redactions:,}")
    log.info(f"  Errors         : {n_errors:,}")
    log.info(f"  CSV            : {config.OUTPUT_CSV}")
    log.info("=" * 50)


if __name__ == "__main__":
    main()
