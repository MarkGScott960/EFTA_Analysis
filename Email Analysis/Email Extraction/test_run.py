#!/usr/bin/env python3
# =============================================================================
# test_run.py  —  run this first before processing the full corpus
# =============================================================================
# Processes 5 PDFs from each dataset folder and prints a summary.
# Does NOT write to the main CSV — writes to a separate test_output/ folder.
# Use this to confirm everything is working before the full run.
#
# Usage:
#   python test_run.py              # 5 PDFs per dataset
#   python test_run.py --n 10       # 10 PDFs per dataset
#   python test_run.py --no-detect  # skip redaction detection
#   python test_run.py --no-ocr     # skip OCR
#   python test_run.py --no-ner     # skip NER (for speed testing)
# =============================================================================

import argparse
import csv
import random
import sys
import traceback
from datetime import datetime
from pathlib import Path

PROJECT_ROOT = Path(__file__).parent
sys.path.insert(0, str(PROJECT_ROOT))

import config
from pipeline.core import (
    extract_text, is_email_page, segment_pages,
    load_maskrcnn, detect_redactions_maskrcnn, detect_redactions_opencv,
    mask_redactions, infer_field_context,
    estimate_font_size, estimate_extent,
    ocr_page,
)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--n",         type=int, default=5)
    parser.add_argument("--no-detect", action="store_true", help="Skip redaction detection")
    parser.add_argument("--no-ocr",    action="store_true", help="Skip OCR")
    parser.add_argument("--no-ner",    action="store_true", help="Skip NER extraction")
    parser.add_argument("--no-dedup",  action="store_true", help="Skip deduplication")
    parser.add_argument("--seed",      type=int, default=42)
    args = parser.parse_args()

    random.seed(args.seed)

    # Override output to a test folder — never touches main CSV
    test_dir = config.OUTPUT_DIR.parent / "test_output"
    test_dir.mkdir(parents=True, exist_ok=True)
    test_csv = test_dir / f"test_{datetime.now():%Y%m%d_%H%M%S}.csv"

    print(f"\nTest run — {args.n} PDFs per dataset")
    print(f"Output: {test_csv}")
    print(f"Options: no_detect={args.no_detect}, no_ocr={args.no_ocr}, no_ner={args.no_ner}\n")

    # Find datasets
    datasets = sorted([
        d for d in config.PDF_DIR.iterdir()
        if d.is_dir()
    ])
    print(f"Datasets found: {[d.name for d in datasets]}\n")

    # Sample PDFs
    sample_pdfs = []
    for ds in datasets:
        pdfs = list(ds.rglob("*.pdf"))
        picked = random.sample(pdfs, min(args.n, len(pdfs)))
        sample_pdfs.extend(picked)

    print(f"Total PDFs to test: {len(sample_pdfs)}\n")

    # Load model
    predictor = None
    if not args.no_detect:
        predictor = load_maskrcnn(
            config.WEIGHTS_PATH,
            config.REDACTION_CONFIDENCE,
            config.DEVICE,
        )

    # Import run function
    from run_pipeline import process_pdf, CSV_COLUMNS
    
    from run_pipeline import ThreadTracker
    thread_tracker = ThreadTracker()

    results = []
    passed  = 0
    failed  = 0

    for pdf_path in sample_pdfs:
        print(f"  {pdf_path.parent.name}/{pdf_path.name} ... ", end="", flush=True)
        try:
            rows = process_pdf(pdf_path, args, predictor, thread_tracker)
            if rows:
                print(f"{len(rows)} email(s), "
                      f"{sum(r['redaction_count'] for r in rows)} redaction(s)")
                results.extend(rows)
            else:
                print("no emails found")
            passed += 1
        except Exception as e:
            print(f"ERROR: {e}")
            traceback.print_exc()
            failed += 1

    # Write test CSV
    if results:
        with open(test_csv, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=CSV_COLUMNS,
                                    extrasaction="ignore")
            writer.writeheader()
            writer.writerows(results)

    # Count recovered texts
    recovered = sum(r.get('recovered_text_count', 0) for r in results)

    print(f"\n{'='*50}")
    print(f"  PDFs tested    : {len(sample_pdfs)}")
    print(f"  Passed         : {passed}")
    print(f"  Failed         : {failed}")
    print(f"  Emails found   : {len(results)}")
    print(f"  Redactions     : {sum(r['redaction_count'] for r in results)}")
    print(f"  Recovered texts: {recovered}")
    print(f"  Output CSV     : {test_csv}")
    print(f"{'='*50}\n")

    if failed > 0:
        print("Fix errors above before running the full pipeline.\n")
    else:
        print("Looking good — run the full pipeline with:")
        print("  python run_pipeline.py --no-dedup --no-ner\n")


if __name__ == "__main__":
    main()
