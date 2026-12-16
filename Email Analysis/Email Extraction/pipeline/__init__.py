# =============================================================================
# pipeline/__init__.py — INTEGRATED VERSION
# =============================================================================
# Combines your email extraction pipeline with Epstein Pipeline enhancements
# =============================================================================

from pipeline.core import (
    # OCR with multi-backend fallback
    OcrResult,
    ocr_with_fallback,
    ocr_page_with_fallback,
    get_ocr_backend,
    DEFAULT_OCR_CHAIN,
    heuristic_confidence,
    
    # Text extraction
    open_pdf,
    extract_text_from_doc,
    extract_text,
    
    # Email parsing
    is_email_page,
    find_headers_on_page,
    segment_pages,
    EmailRecord,
    
    # Redaction detection
    load_maskrcnn,
    detect_redactions_maskrcnn,
    detect_redactions_opencv,
    detect_redactions_pymupdf,
    mask_redactions,
    infer_field_context,
    RedactionRegion,
    
    # Extent estimation
    estimate_font_size,
    estimate_extent,
    
    # OCR helpers
    image_quality,
    run_tesseract,
    run_easyocr,
    ocr_page,
    
    # Confidence
    field_confidence,
    normalise_subject,
    
    # Hybrid NER
    extract_entities_hybrid,
    extract_ner_candidates,
    ExtractedEntity,
    EntityExtractionResult,
    REGEX_EXTRACTORS,
    GLINER_LABELS,
    
    # Deduplication
    Deduplicator,
    DuplicatePair,
    content_hash,
    text_shingles,
    
    # Convenience function
    process_pdf_enhanced,
)

__version__ = "2.0.0"
__all__ = [
    # OCR
    "OcrResult",
    "ocr_with_fallback",
    "ocr_page_with_fallback",
    "get_ocr_backend",
    "DEFAULT_OCR_CHAIN",
    "heuristic_confidence",
    
    # Text extraction
    "open_pdf",
    "extract_text_from_doc",
    "extract_text",
    
    # Email parsing
    "is_email_page",
    "find_headers_on_page",
    "segment_pages",
    "EmailRecord",
    
    # Redaction detection
    "load_maskrcnn",
    "detect_redactions_maskrcnn",
    "detect_redactions_opencv",
    "detect_redactions_pymupdf",
    "mask_redactions",
    "infer_field_context",
    "RedactionRegion",
    
    # Extent estimation
    "estimate_font_size",
    "estimate_extent",
    
    # OCR helpers
    "image_quality",
    "run_tesseract",
    "run_easyocr",
    "ocr_page",
    
    # Confidence
    "field_confidence",
    "normalise_subject",
    
    # Hybrid NER
    "extract_entities_hybrid",
    "extract_ner_candidates",
    "ExtractedEntity",
    "EntityExtractionResult",
    "REGEX_EXTRACTORS",
    "GLINER_LABELS",
    
    # Deduplication
    "Deduplicator",
    "DuplicatePair",
    "content_hash",
    "text_shingles",
    
    # Convenience
    "process_pdf_enhanced",
]
