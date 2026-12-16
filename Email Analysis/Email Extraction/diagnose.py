#!/usr/bin/env python3
# =============================================================================
# diagnose.py
# =============================================================================
# Runs the pipeline on a sample of PDFs from Data_Set_0 and produces
# an HTML report with annotated page images.
#
# Usage:
#   python diagnose.py              # 5 PDFs from Data_Set_0
#   python diagnose.py --n 10       # 10 PDFs
#   python diagnose.py --no-detect  # skip redaction detection
#   python diagnose.py --no-ocr     # skip OCR (faster)
#   python diagnose.py --seed 99    # different random sample
#
# Output:
#   /mnt/c/Users/markg/DOJ_Emails/EmailExtract/diagnostic_YYYYMMDD_HHMMSS/
#       report.html   ← open this in a browser
# =============================================================================

import argparse
import base64
import random
import sys
import traceback
from datetime import datetime
from io import BytesIO
from pathlib import Path

PROJECT_ROOT = Path(__file__).parent
sys.path.insert(0, str(PROJECT_ROOT))

import config
from pipeline.core import (
    extract_text, extract_text_with_dict, is_email_page, segment_pages,
    load_maskrcnn, detect_redactions_maskrcnn, detect_redactions_opencv,
    mask_redactions, infer_field_context,
    estimate_font_size, estimate_extent,
    ocr_page, image_quality,
)

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont


# =============================================================================
# IMAGE ANNOTATION
# =============================================================================

def get_font(size):
    for path in [
        "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ]:
        if Path(path).exists():
            try:
                return ImageFont.truetype(path, size)
            except Exception:
                pass
    return ImageFont.load_default()


def annotate_page(page_img, email_segments, detections,
                  ocr_text, quality_score, engine, page_num):
    """Draw email boundaries and redaction boxes on a page image."""
    annotated = page_img.convert("RGBA")
    overlay   = Image.new("RGBA", annotated.size, (0, 0, 0, 0))
    draw      = ImageDraw.Draw(overlay)
    font      = get_font(18)
    font_sm   = get_font(14)

    # Email boundary lines
    for seg in email_segments:
        if seg["start_page"] != page_num:
            continue
        y = max(4, seg.get("y_pos", 0))
        draw.rectangle([0, y-3, annotated.width, y+3],
                       fill=(52, 168, 83, 180))
        label = f"Email #{seg['email_num']} — from: {seg['from'][:50]}"
        if seg.get("is_forwarded"):
            label += " [FWD]"
        draw.text((8, max(0, y - 22)), label,
                  fill=(52, 168, 83, 255), font=font)

    # Redaction boxes
    for det in detections:
        x1, y1, x2, y2 = det["x1"], det["y1"], det["x2"], det["y2"]
        colour = (234, 67, 53)
        draw.rectangle([x1, y1, x2, y2], fill=(*colour, 60))
        draw.rectangle([x1, y1, x2, y2], outline=(*colour, 220), width=3)
        label = f"{det['confidence']:.0%} {det.get('field','?')}"
        draw.text((x1 + 4, y1 + 2), label,
                  fill=(*colour, 255), font=font_sm)

    # OCR quality badge top-right
    badge = f"quality={quality_score:.0f}  engine={engine}"
    bw    = len(badge) * 8 + 16
    bx    = annotated.width - bw - 8
    draw.rectangle([bx, 6, annotated.width - 8, 30],
                   fill=(30, 30, 30, 200))
    draw.text((bx + 8, 9), badge, fill=(255, 255, 255, 255), font=font_sm)

    return Image.alpha_composite(annotated, overlay).convert("RGB")


def img_to_b64(img, max_width=1000):
    if img.width > max_width:
        ratio = max_width / img.width
        img   = img.resize((max_width, int(img.height * ratio)), Image.LANCZOS)
    buf = BytesIO()
    img.save(buf, format="JPEG", quality=85)
    return base64.b64encode(buf.getvalue()).decode()


# =============================================================================
# PER-PDF DIAGNOSTIC
# =============================================================================

def diagnose_pdf(pdf_path, predictor, args):
    """Run pipeline on one PDF, return summary dict for the report."""
    from pdf2image import convert_from_path

    pdf_str  = str(pdf_path)
    summary  = {
        "filename": pdf_path.name,
        "dataset":  pdf_path.parent.name,
        "pages":    [],
        "emails":   [],
        "warnings": [],
        "error":    None,
    }

    try:
        pages_images = convert_from_path(pdf_str, dpi=config.RENDER_DPI)
        total_pages  = len(pages_images)
        summary["total_pages"] = total_pages

        # Text extraction + classification
        page_texts      = {}
        page_dicts      = {}   # PyMuPDF block dicts for accurate field-context lookup
        email_page_nums = set()
        for i, _ in enumerate(pages_images):
            pnum = i + 1
            text, pdict = extract_text_with_dict(pdf_str, i)
            page_texts[pnum] = text
            page_dicts[pnum] = pdict
            if is_email_page(text, config.MIN_EMAIL_FIELDS):
                email_page_nums.add(pnum)

        # Segmentation
        emails = segment_pages(page_texts)
        summary["email_count"] = len(emails)

        # Build segment list for annotation
        seg_list = []
        for idx, em in enumerate(emails):
            seg_list.append({
                "email_num":  idx + 1,
                "start_page": em.start_page,
                "end_page":   em.end_page,
                "from":       em.email_from,
                "to":         em.email_to,
                "subject":    em.subject,
                "date":       em.date,
                "is_forwarded": em.is_forwarded,
                "y_pos":      0,
            })
            summary["emails"].append({
                "email_num":  idx + 1,
                "pages":      f"{em.start_page}–{em.end_page}" if em.start_page != em.end_page else str(em.start_page),
                "from":       em.email_from,
                "to":         em.email_to,
                "subject":    em.subject,
                "date":       em.date,
                "is_forwarded": em.is_forwarded,
            })

        # Per-page annotation
        for i, page_img in enumerate(pages_images):
            pnum      = i + 1
            page_text = page_texts.get(pnum, "")
            page_h    = page_img.height
            dtype     = "email" if pnum in email_page_nums else "other"

            # Detection
            detections = []
            if not args.no_detect and pnum in email_page_nums:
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
                for det in detections:
                    det["field"] = infer_field_context(
                        det, page_text, page_h,
                        page_dict=page_dicts.get(pnum),
                        render_dpi=config.RENDER_DPI,
                    )

            # OCR
            quality  = image_quality(page_img)
            engine   = "skipped"
            ocr_text = page_text

            if not args.no_ocr:
                masked   = mask_redactions(page_img, detections)
                has_text = len(page_text.strip()) > 50
                ocr_text, engine = ocr_page(
                    masked, page_text, has_text, config
                )
            else:
                engine = "text_layer" if len(page_text.strip()) > 50 else "skipped"

            # Font + extent
            font_px = estimate_font_size(page_img, config.RENDER_DPI)
            for det in detections:
                ext = estimate_extent(det["x2"] - det["x1"], font_px)
                det["est_chars"] = ext["est_chars"]

            # Annotate
            segs_this_page = [s for s in seg_list if s["start_page"] == pnum]
            annotated      = annotate_page(
                page_img, segs_this_page, detections,
                ocr_text, quality, engine, pnum
            )

            summary["pages"].append({
                "page_num":      pnum,
                "doc_type":      dtype,
                "quality":       round(quality, 1),
                "engine":        engine,
                "n_redactions":  len(detections),
                "detections":    detections,
                "ocr_preview":   ocr_text[:600].strip(),
                "img_b64":       img_to_b64(annotated),
                "email_starts":  [s["email_num"] for s in segs_this_page],
            })

    except Exception as e:
        summary["error"] = str(e)
        summary["warnings"].append(traceback.format_exc(limit=2))

    return summary


# =============================================================================
# HTML REPORT
# =============================================================================

def esc(s):
    """Minimal HTML-escape for inline strings."""
    return (str(s)
            .replace("&", "&amp;")
            .replace("<", "&lt;")
            .replace(">", "&gt;")
            .replace('"', "&quot;"))


def build_report(summaries, run_meta, out_path):
    # ── aggregate stats ──────────────────────────────────────────────────────
    total_pages  = sum(d.get("total_pages", 0)  for d in summaries)
    total_emails = sum(d.get("email_count", 0)  for d in summaries)
    total_reds   = sum(
        sum(p["n_redactions"] for p in d.get("pages", []))
        for d in summaries
    )
    quality_scores = [
        p["quality"] for d in summaries
        for p in d.get("pages", []) if p["quality"] > 0
    ]
    avg_q = round(sum(quality_scores) / len(quality_scores), 1) if quality_scores else 0

    # ── nav items ─────────────────────────────────────────────────────────────
    nav_items = ""
    for i, doc in enumerate(summaries):
        err_dot = ' <span class="nav-err">!</span>' if doc.get("error") else ""
        nav_items += (
            f'<a class="nav-link" href="#doc-{i}" onclick="openDoc({i})">'
            f'<span class="nav-idx">{i+1}</span>'
            f'<span class="nav-name">{esc(doc["filename"])}</span>'
            f'<span class="nav-meta">'
            f'{doc.get("total_pages","?")}p\u00b7'
            f'{doc.get("email_count",0)}e'
            f'</span>{err_dot}</a>\n'
        )

    # ── per-document panels ───────────────────────────────────────────────────
    doc_panels = ""
    for doc_i, doc in enumerate(summaries):
        fname   = esc(doc["filename"])
        dataset = esc(doc.get("dataset", ""))
        n_pages = doc.get("total_pages", 0)
        n_em    = doc.get("email_count", 0)
        n_red   = sum(p["n_redactions"] for p in doc.get("pages", []))
        err_html  = ""
        warn_html = ""

        if doc.get("error"):
            err_html = f'<div class="alert alert-err">\u26a0 {esc(doc["error"])}</div>'
        for w in doc.get("warnings", []):
            warn_html += f'<div class="alert alert-warn"><pre>{esc(w)}</pre></div>'

        # email summary table
        email_rows = ""
        for e in doc.get("emails", []):
            fwd_badge = '<span class="badge badge-fwd">FWD</span>' if e["is_forwarded"] else ""
            email_rows += (
                f'<tr>'
                f'<td class="tc">{e["email_num"]}</td>'
                f'<td class="tc">{esc(e["pages"])}</td>'
                f'<td>{esc(e["from"][:55])}</td>'
                f'<td>{esc(e["to"][:55])}</td>'
                f'<td>{esc(e["subject"][:65])}</td>'
                f'<td>{esc(e["date"][:22])}</td>'
                f'<td class="tc">{fwd_badge}</td>'
                f'</tr>'
            )

        email_table = ""
        if email_rows:
            email_table = (
                '<div class="section-label">Detected emails</div>'
                '<div class="table-scroll">'
                '<table class="etable">'
                '<thead><tr>'
                '<th class="tc">#</th><th class="tc">Pages</th>'
                '<th>From</th><th>To</th><th>Subject</th>'
                '<th>Date</th><th class="tc">Type</th>'
                '</tr></thead>'
                f'<tbody>{email_rows}</tbody>'
                '</table></div>'
            )

        # page cards
        n_email_pages = sum(1 for p in doc.get("pages", []) if p["doc_type"] == "email")
        n_other_pages = n_pages - n_email_pages

        page_cards = ""
        for p in doc.get("pages", []):
            pnum  = p["page_num"]
            dtype = p["doc_type"]
            q     = p["quality"]
            eng   = p["engine"]
            nr    = p["n_redactions"]
            ocr   = esc(p["ocr_preview"]) if p["ocr_preview"] else "(no text)"

            type_badge = (
                '<span class="badge badge-email">email</span>'
                if dtype == "email"
                else '<span class="badge badge-other">other</span>'
            )

            red_detail = ""
            for d in p.get("detections", []):
                chars = f"~{d['est_chars']:.0f}ch" if d.get("est_chars") else ""
                red_detail += (
                    f'<span class="red-tag">'
                    f'{esc(d.get("field","?"))} {d["confidence"]:.0%} {chars}'
                    f'</span>'
                )
            if not red_detail:
                red_detail = '<span class="muted">no redactions</span>'

            email_start_note = ""
            if p.get("email_starts"):
                nums = ", ".join(f"#{n}" for n in p["email_starts"])
                email_start_note = f'<span class="email-start-note">\u25b6 email {nums} starts here</span>'

            page_cards += (
                f'<div class="page-card" data-type="{dtype}" data-doc="{doc_i}">'
                f'<div class="page-card-hdr">'
                f'<span class="page-num">Page {pnum}</span>'
                f'{type_badge}'
                f'{email_start_note}'
                f'<span class="page-stats">q={q} \u00b7 {eng} \u00b7 {nr} redaction{"s" if nr!=1 else ""}</span>'
                f'</div>'
                f'<div class="page-img-wrap">'
                f'<img class="page-img" src="data:image/jpeg;base64,{p["img_b64"]}" '
                f'loading="lazy" onclick="openLightbox(this)" title="Click to enlarge \u2014 Page {pnum}"/>'
                f'</div>'
                f'<div class="red-row">{red_detail}</div>'
                f'<div class="ocr-box">'
                f'<div class="ocr-label">OCR / text layer</div>'
                f'<pre class="ocr-pre">{ocr}</pre>'
                f'</div>'
                f'</div>'
            )

        filter_btns = (
            f'<div class="filter-bar">'
            f'<span class="filter-label">Show:</span>'
            f'<button class="fbtn active" onclick="filterPages({doc_i},\'all\',this)">All ({n_pages})</button>'
            f'<button class="fbtn" onclick="filterPages({doc_i},\'email\',this)">Email ({n_email_pages})</button>'
            f'<button class="fbtn" onclick="filterPages({doc_i},\'other\',this)">Other ({n_other_pages})</button>'
            f'</div>'
        )

        doc_panels += (
            f'<section class="doc-panel" id="doc-{doc_i}">'
            f'<div class="doc-hdr" onclick="toggleDoc({doc_i})">'
            f'<div class="doc-hdr-left">'
            f'<span class="collapse-icon" id="ci-{doc_i}">\u25bc</span>'
            f'<span class="doc-title">{fname}</span>'
            f'<span class="doc-ds">{dataset}</span>'
            f'</div>'
            f'<div class="doc-hdr-right">'
            f'<span class="pill">{n_pages} pages</span>'
            f'<span class="pill pill-em">{n_em} emails</span>'
            f'<span class="pill pill-rd">{n_red} redactions</span>'
            f'</div></div>'
            f'<div class="doc-body" id="db-{doc_i}">'
            f'{err_html}{warn_html}'
            f'{email_table}'
            f'<div class="section-label">Pages</div>'
            f'{filter_btns}'
            f'<div class="pages-grid" id="pg-{doc_i}">{page_cards}</div>'
            f'</div></section>'
        )

    # ── tuning table ──────────────────────────────────────────────────────────
    tuning_rows = ""
    tuning = [
        ("MIN_REDACTION_AREA",    str(run_meta["min_area"]),
         "Speckles or periods flagged as redactions?",
         "Raise to 3000–5000 to kill noise. Lower to 800 to catch small redactions."),
        ("REDACTION_CONFIDENCE",  str(run_meta["confidence"]),
         "Too many false positives?",
         "Raise toward 0.8. Missing real redactions? Lower toward 0.3."),
        ("MIN_EMAIL_FIELDS",      str(run_meta["min_email_fields"]),
         "Valid emails not detected? Pages misclassified?",
         "Lower to 1 if emails with redacted headers are missed. Raise to 3 if memos are split as emails."),
        ("RENDER_DPI",            str(run_meta["dpi"]),
         "OCR garbled on dense pages? Small redactions missed?",
         "Raise to 200. Costs ~2\u00d7 processing time."),
        ("OCR_QUALITY_THRESHOLD", str(run_meta["ocr_threshold"]),
         "Clean pages routed to EasyOCR? Blurry to Tesseract?",
         "Check q= scores. Raise if clean pages go to EasyOCR, lower if scans go to Tesseract."),
    ]
    for param, val, look, adjust in tuning:
        tuning_rows += (
            f'<tr>'
            f'<td><code>{param}</code></td>'
            f'<td><code>{val}</code></td>'
            f'<td>{look}</td>'
            f'<td>{adjust}</td>'
            f'</tr>'
        )

    # ── full HTML ─────────────────────────────────────────────────────────────
    html = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Pipeline Diagnostic</title>
<style>
*, *::before, *::after { box-sizing: border-box; margin: 0; padding: 0; }
html { font-size: 14px; }
body {
  font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
  background: #f0f2f5;
  color: #1a1a2e;
  display: flex;
  flex-direction: column;
  height: 100vh;
  overflow: hidden;
}

/* top bar */
.topbar {
  background: #1a1a2e;
  color: #e8e8f0;
  padding: 13px 24px;
  display: flex;
  align-items: center;
  gap: 24px;
  flex-shrink: 0;
  box-shadow: 0 2px 8px rgba(0,0,0,.4);
  z-index: 200;
}
.topbar h1 { font-size: 15px; font-weight: 600; letter-spacing: .3px; }
.topbar .run-meta { font-size: 12px; color: #8888aa; margin-left: auto; }

/* layout */
.layout { display: flex; flex: 1; overflow: hidden; }

/* sidebar */
.sidebar {
  width: 256px;
  flex-shrink: 0;
  background: #fff;
  border-right: 1px solid #dde0ea;
  display: flex;
  flex-direction: column;
  overflow: hidden;
}
.sidebar-hdr {
  padding: 13px 16px 9px;
  border-bottom: 1px solid #eee;
  font-size: 11px;
  font-weight: 700;
  text-transform: uppercase;
  letter-spacing: .6px;
  color: #888;
}
.stat-pills {
  display: flex;
  flex-wrap: wrap;
  gap: 5px;
  padding: 9px 14px 11px;
  border-bottom: 1px solid #eee;
}
.stat-pill {
  background: #f0f2f5;
  border: 1px solid #dde0ea;
  border-radius: 20px;
  padding: 2px 9px;
  font-size: 12px;
  font-weight: 500;
}
.stat-pill b { color: #2563eb; }
.nav-list { flex: 1; overflow-y: auto; padding: 5px 0; }
.nav-link {
  display: flex;
  align-items: flex-start;
  gap: 7px;
  padding: 7px 13px;
  text-decoration: none;
  color: #333;
  border-left: 3px solid transparent;
  transition: background .1s, border-color .1s;
  cursor: pointer;
  line-height: 1.3;
}
.nav-link:hover { background: #f5f6fb; }
.nav-link.active { background: #eff4ff; border-left-color: #2563eb; }
.nav-idx { flex-shrink: 0; font-size: 11px; font-weight: 600; color: #bbb; padding-top: 1px; min-width: 16px; }
.nav-name { font-size: 12px; font-weight: 500; word-break: break-all; flex: 1; }
.nav-meta { font-size: 11px; color: #aaa; white-space: nowrap; padding-top: 1px; }
.nav-err { color: #e53935; font-weight: 700; font-size: 12px; }

/* main */
.main { flex: 1; overflow-y: auto; padding: 18px 22px 48px; }

/* doc panel */
.doc-panel {
  background: #fff;
  border: 1px solid #dde0ea;
  border-radius: 10px;
  margin-bottom: 18px;
  overflow: hidden;
  box-shadow: 0 1px 4px rgba(0,0,0,.06);
}
.doc-hdr {
  background: #1a1a2e;
  color: #e8e8f0;
  padding: 12px 18px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  cursor: pointer;
  user-select: none;
  gap: 10px;
}
.doc-hdr:hover { background: #252545; }
.doc-hdr-left { display: flex; align-items: center; gap: 9px; min-width: 0; }
.collapse-icon { font-size: 12px; color: #8888aa; transition: transform .18s; flex-shrink: 0; }
.collapse-icon.closed { transform: rotate(-90deg); }
.doc-title { font-size: 14px; font-weight: 600; word-break: break-all; }
.doc-ds { font-size: 12px; color: #8888aa; white-space: nowrap; }
.doc-hdr-right { display: flex; gap: 7px; flex-shrink: 0; }
.pill {
  font-size: 12px; font-weight: 500;
  background: rgba(255,255,255,.1);
  border: 1px solid rgba(255,255,255,.18);
  border-radius: 20px;
  padding: 2px 10px;
  white-space: nowrap;
}
.pill-em { background: rgba(52,168,83,.25); border-color: rgba(52,168,83,.45); }
.pill-rd { background: rgba(234,67,53,.25); border-color: rgba(234,67,53,.45); }

.doc-body { padding: 0 18px 18px; }

/* alerts */
.alert { border-radius: 6px; padding: 10px 14px; margin: 12px 0 4px; font-size: 13px; }
.alert-err  { background: #fdecea; border: 1px solid #f44336; color: #b71c1c; }
.alert-warn { background: #fff8e1; border: 1px solid #ffc107; color: #795300; }
.alert pre  { white-space: pre-wrap; font-size: 11px; margin-top: 4px; }

/* section label */
.section-label {
  font-size: 11px; font-weight: 700; text-transform: uppercase;
  letter-spacing: .6px; color: #999; margin: 16px 0 7px;
}

/* email table */
.table-scroll {
  overflow-x: auto;
  border: 1px solid #e4e6ef;
  border-radius: 8px;
  margin-bottom: 4px;
}
.etable { width: 100%; border-collapse: collapse; font-size: 13px; white-space: nowrap; }
.etable th {
  background: #f5f6fb; padding: 8px 12px; text-align: left;
  font-weight: 600; border-bottom: 2px solid #dde0ea; color: #444;
}
.etable td {
  padding: 7px 12px; border-bottom: 1px solid #f0f2f5;
  max-width: 260px; overflow: hidden; text-overflow: ellipsis;
}
.etable tr:last-child td { border-bottom: none; }
.etable tr:hover td { background: #f9faff; }
.tc { text-align: center; }

/* filter bar */
.filter-bar { display: flex; align-items: center; gap: 7px; margin-bottom: 13px; flex-wrap: wrap; }
.filter-label { font-size: 12px; color: #999; margin-right: 2px; }
.fbtn {
  padding: 4px 13px; border-radius: 20px;
  border: 1px solid #dde0ea; background: #fff;
  font-size: 12px; font-weight: 500; color: #666;
  cursor: pointer; transition: all .1s;
}
.fbtn:hover { background: #f0f4ff; border-color: #2563eb; color: #2563eb; }
.fbtn.active { background: #2563eb; border-color: #2563eb; color: #fff; }

/* pages grid */
.pages-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(400px, 1fr));
  gap: 16px;
}

/* page card */
.page-card {
  border: 1px solid #dde0ea;
  border-radius: 8px;
  overflow: hidden;
  background: #fafbff;
  transition: box-shadow .15s;
}
.page-card:hover { box-shadow: 0 4px 18px rgba(37,99,235,.11); }
.page-card[data-type="email"] { border-color: #93c5fd; }

.page-card-hdr {
  padding: 7px 11px;
  background: #f5f6fb;
  border-bottom: 1px solid #e4e6ef;
  display: flex;
  align-items: center;
  gap: 7px;
  flex-wrap: wrap;
  font-size: 12px;
}
.page-num { font-weight: 700; color: #1a1a2e; }
.page-stats { margin-left: auto; color: #888; font-size: 11px; }
.email-start-note {
  font-size: 11px; font-weight: 600; color: #2e7d32;
  background: #e8f5e9; border-radius: 4px; padding: 1px 6px;
}

/* page image — full width, scrollable within card */
.page-img-wrap {
  width: 100%;
  max-height: 520px;
  overflow-y: auto;
  overflow-x: hidden;
  background: #e8eaf0;
  cursor: zoom-in;
}
.page-img { width: 100%; display: block; }
.page-img:hover { opacity: .94; }

/* redaction row */
.red-row {
  padding: 5px 9px; background: #fff8f8;
  border-top: 1px solid #fde0de;
  font-size: 11px; min-height: 26px;
  display: flex; flex-wrap: wrap; gap: 5px; align-items: center;
}
.red-tag {
  background: #fde8e6; border: 1px solid #f4b8b2;
  color: #c62828; border-radius: 4px; padding: 1px 6px;
  font-weight: 500; white-space: nowrap;
}
.muted { color: #bbb; }

/* OCR box — scrollable */
.ocr-box { border-top: 1px solid #e4e6ef; background: #f8f9fe; }
.ocr-label {
  font-size: 10px; font-weight: 700; text-transform: uppercase;
  letter-spacing: .5px; color: #bbb; padding: 5px 10px 2px;
}
.ocr-pre {
  font-family: 'Cascadia Code','Fira Code','Consolas',monospace;
  font-size: 11px; color: #334;
  white-space: pre-wrap; word-break: break-word; line-height: 1.5;
  padding: 0 10px 10px;
  max-height: 180px;
  overflow-y: auto;
}

/* badges */
.badge { display: inline-block; padding: 1px 7px; border-radius: 4px; font-size: 11px; font-weight: 600; white-space: nowrap; }
.badge-email { background: #dbeafe; color: #1d4ed8; }
.badge-other { background: #f3f4f6; color: #6b7280; }
.badge-fwd   { background: #fff3e0; color: #e65100; }

/* tuning */
.tuning-panel {
  background: #fff; border: 1px solid #dde0ea; border-radius: 10px;
  overflow: hidden; box-shadow: 0 1px 4px rgba(0,0,0,.06); margin-bottom: 18px;
}
.tuning-hdr { background: #1a1a2e; color: #e8e8f0; padding: 12px 20px; font-size: 14px; font-weight: 600; }
.ttable { width: 100%; border-collapse: collapse; font-size: 13px; }
.ttable th {
  background: #f5f6fb; padding: 8px 14px; text-align: left;
  border-bottom: 2px solid #dde0ea; font-weight: 600; color: #444;
}
.ttable td { padding: 9px 14px; border-bottom: 1px solid #f0f2f5; vertical-align: top; }
.ttable tr:last-child td { border-bottom: none; }
.ttable tr:hover td { background: #f9faff; }
code {
  background: #f0f2f5; border: 1px solid #dde0ea;
  padding: 1px 6px; border-radius: 4px; font-size: 12px;
  font-family: 'Cascadia Code','Fira Code','Consolas',monospace;
}

/* lightbox */
#lightbox {
  display: none; position: fixed; inset: 0; z-index: 1000;
  background: rgba(0,0,0,.9);
  align-items: center; justify-content: center; padding: 20px;
  cursor: zoom-out;
}
#lightbox.open { display: flex; }
#lightbox img {
  max-width: min(100%, 1200px); max-height: 95vh;
  object-fit: contain; border-radius: 4px;
  box-shadow: 0 8px 40px rgba(0,0,0,.8); cursor: default;
}
#lb-close {
  position: absolute; top: 14px; right: 18px;
  color: #fff; font-size: 30px; cursor: pointer;
  background: none; border: none; opacity: .65; line-height: 1;
}
#lb-close:hover { opacity: 1; }

/* scrollbars */
::-webkit-scrollbar { width: 6px; height: 6px; }
::-webkit-scrollbar-track { background: transparent; }
::-webkit-scrollbar-thumb { background: #c8cce0; border-radius: 3px; }
::-webkit-scrollbar-thumb:hover { background: #a0a4c0; }

.hidden { display: none !important; }
</style>
</head>
<body>

<div class="topbar">
  <h1>Pipeline Diagnostic Report</h1>
  <div class="run-meta">
    """ + esc(run_meta['timestamp']) + """ &nbsp;&middot;&nbsp;
    DPI """ + str(run_meta['dpi']) + """ &nbsp;&middot;&nbsp;
    """ + esc(run_meta['device'].upper()) + """ &nbsp;&middot;&nbsp;
    conf """ + str(run_meta['confidence']) + """ &nbsp;&middot;&nbsp;
    min-area """ + str(run_meta['min_area']) + """px&sup2;
  </div>
</div>

<div class="layout">
  <aside class="sidebar">
    <div class="sidebar-hdr">PDFs sampled</div>
    <div class="stat-pills">
      <div class="stat-pill"><b>""" + str(len(summaries)) + """</b> PDFs</div>
      <div class="stat-pill"><b>""" + str(total_pages) + """</b> pages</div>
      <div class="stat-pill"><b>""" + str(total_emails) + """</b> emails</div>
      <div class="stat-pill"><b>""" + str(total_reds) + """</b> redactions</div>
      <div class="stat-pill">avg q=<b>""" + str(avg_q) + """</b></div>
    </div>
    <nav class="nav-list" id="navList">
""" + nav_items + """    </nav>
  </aside>

  <main class="main" id="mainScroll">
""" + doc_panels + """
    <div class="tuning-panel">
      <div class="tuning-hdr">Tuning guide &mdash; adjust in config.py</div>
      <table class="ttable">
        <thead><tr>
          <th>Parameter</th><th>Current</th>
          <th>What to look for</th><th>How to adjust</th>
        </tr></thead>
        <tbody>""" + tuning_rows + """</tbody>
      </table>
    </div>
  </main>
</div>

<!-- lightbox -->
<div id="lightbox" onclick="closeLightbox()">
  <button id="lb-close" onclick="closeLightbox()">&#10005;</button>
  <img id="lb-img" src="" alt="Page preview" onclick="event.stopPropagation()">
</div>

<script>
function toggleDoc(i) {
  const body = document.getElementById('db-' + i);
  const icon = document.getElementById('ci-' + i);
  const hidden = body.style.display === 'none';
  body.style.display = hidden ? '' : 'none';
  icon.classList.toggle('closed', !hidden);
}

function openDoc(i) {
  const body = document.getElementById('db-' + i);
  const icon = document.getElementById('ci-' + i);
  if (body.style.display === 'none') {
    body.style.display = '';
    icon.classList.remove('closed');
  }
  document.querySelectorAll('.nav-link').forEach(el => el.classList.remove('active'));
  document.querySelectorAll('.nav-link')[i]?.classList.add('active');
}

function filterPages(docIdx, type, btn) {
  btn.closest('.filter-bar').querySelectorAll('.fbtn').forEach(b => b.classList.remove('active'));
  btn.classList.add('active');
  document.querySelectorAll('#pg-' + docIdx + ' .page-card').forEach(card => {
    if (type === 'all') card.classList.remove('hidden');
    else card.classList.toggle('hidden', card.dataset.type !== type);
  });
}

function openLightbox(img) {
  document.getElementById('lb-img').src = img.src;
  document.getElementById('lightbox').classList.add('open');
  document.body.style.overflow = 'hidden';
}
function closeLightbox() {
  document.getElementById('lightbox').classList.remove('open');
  document.body.style.overflow = '';
}
document.addEventListener('keydown', e => { if (e.key === 'Escape') closeLightbox(); });

// sidebar active tracking
const mainEl = document.getElementById('mainScroll');
const docPanels = document.querySelectorAll('.doc-panel');
const navLinks  = document.querySelectorAll('.nav-link');
mainEl.addEventListener('scroll', () => {
  let closest = 0, minDist = Infinity;
  docPanels.forEach((panel, i) => {
    const dist = Math.abs(panel.getBoundingClientRect().top - 60);
    if (dist < minDist) { minDist = dist; closest = i; }
  });
  navLinks.forEach(l => l.classList.remove('active'));
  navLinks[closest]?.classList.add('active');
}, { passive: true });
</script>
</body>
</html>"""

    out_path.write_text(html, encoding="utf-8")
    print(f"Report written \u2192 {out_path}")


# =============================================================================
# MAIN
# =============================================================================

def main():
    parser = argparse.ArgumentParser(description="Diagnostic report")
    parser.add_argument("--n",         type=int, default=5)
    parser.add_argument("--no-detect", action="store_true")
    parser.add_argument("--no-ocr",    action="store_true")
    parser.add_argument("--seed",      type=int, default=42)
    args = parser.parse_args()

    random.seed(args.seed)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    diag_dir  = config.OUTPUT_DIR.parent / f"diagnostic_{timestamp}"
    diag_dir.mkdir(parents=True, exist_ok=True)

    # Sample from Data_Set_0
    test_ds = config.PDF_DIR / "Data_Set_00"
    if not test_ds.exists():
        print(f"ERROR: {test_ds} not found")
        sys.exit(1)

    all_pdfs = list(test_ds.rglob("*.pdf"))
    sample   = random.sample(all_pdfs, min(args.n, len(all_pdfs)))
    print(f"\nDiagnosing {len(sample)} PDFs from Data_Set_0")
    print(f"Output folder: {diag_dir}\n")

    # Load model
    predictor = None
    if not args.no_detect:
        predictor = load_maskrcnn(
            config.WEIGHTS_PATH,
            config.REDACTION_CONFIDENCE,
            config.DEVICE,
        )

    summaries = []
    for pdf_path in sample:
        print(f"  {pdf_path.name} ... ", end="", flush=True)
        summary = diagnose_pdf(pdf_path, predictor, args)
        summaries.append(summary)
        if summary["error"]:
            print(f"ERROR: {summary['error']}")
        else:
            print(f"{summary.get('email_count',0)} email(s), "
                  f"{sum(p['n_redactions'] for p in summary['pages'])} redaction(s)")

    run_meta = {
        "timestamp":        timestamp,
        "dpi":              config.RENDER_DPI,
        "device":           config.DEVICE,
        "min_area":         config.MIN_REDACTION_AREA,
        "confidence":       config.REDACTION_CONFIDENCE,
        "min_email_fields": config.MIN_EMAIL_FIELDS,
        "ocr_threshold":    config.OCR_QUALITY_THRESHOLD,
    }

    report_path = diag_dir / "report.html"
    build_report(summaries, run_meta, report_path)

    print(f"\n{'='*50}")
    print(f"  Open this in your browser:")
    print(f"  {report_path}")
    print(f"{'='*50}\n")


if __name__ == "__main__":
    main()
