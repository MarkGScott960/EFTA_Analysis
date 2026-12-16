#!/usr/bin/env python3
# =============================================================================
# run_ner_post.py
# =============================================================================
# Post-processing NER — run AFTER run_pipeline.py completes
#
# Reads results.csv and runs NER (spaCy + GLiNER) on the body_text column.
# Much faster than running NER during extraction because:
#   - No PDF overhead
#   - Batch processing
#   - Can tune settings without re-extracting
#
# Adds/updates columns:
#   ner_candidates      — person names (filtered)
#   ner_confidence      — 0.6 if GLiNER used, 0.4 if spaCy only
#   ner_organizations   — organization names
#   ner_locations       — location names
#
# Usage:
#   python run_ner_post.py                    # run with GLiNER + spaCy
#   python run_ner_post.py --no-gliner        # spaCy only (faster)
#   python run_ner_post.py --batch-size 100   # adjust batch size
#   python run_ner_post.py --resume           # resume from last checkpoint
# =============================================================================

import argparse
import logging
import re
import sys
from pathlib import Path
from datetime import datetime

import pandas as pd
from tqdm import tqdm

PROJECT_ROOT = Path(__file__).parent
sys.path.insert(0, str(PROJECT_ROOT))

import config

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)-8s %(message)s",
    datefmt="%H:%M:%S",
    handlers=[logging.StreamHandler(sys.stdout)],
)
log = logging.getLogger(__name__)


# =============================================================================
# NER FILTERING (same as in core.py)
# =============================================================================

def filter_ner_candidates(names: list[str]) -> list[str]:
    """
    Filter out obvious non-names from NER results.
    """
    BLOCKLIST = {
        'mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun',
        'monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday',
        'page', 'subject', 'date', 'name', 'from', 'to', 'sent', 'cc', 'bcc',
        're', 'fw', 'fwd', 'reply', 'original', 'message',
        'inmate', 'detective', 'lieutenant', 'officer', 'attorney', 'assistant',
        'operations', 'warden', 'staff', 'supervisor', 'coordinator', 'director',
        'captain', 'sergeant', 'corporal', 'deputy', 'agent', 'specialist',
        'counselor', 'psychologist', 'physician', 'nurse', 'doctor',
        'manager', 'administrator', 'secretary', 'clerk', 'analyst',
        'proffer', 'plaintiff', 'defendant', 'witness', 'victim', 'complainant',
        'petitioner', 'respondent', 'counsel', 'judge', 'magistrate',
        'copy', 'total', 'balance', 'prev', 'next', 'attachment', 'exhibit',
        'classification', 'confidential', 'restricted', 'unclassified',
        'jpg', 'jpeg', 'png', 'gif', 'pdf', 'doc', 'docx', 'xls', 'xlsx',
        'na', 'n/a', 'none', 'unknown', 'redacted', 'illegible',
        'image', 'photo', 'picture', 'figure', 'table', 'chart',
        'best', 'regards', 'thanks', 'sincerely', 'dear', 'hello', 'hi',
    }
    
    NON_NAME_PATTERNS = [
        r'^image\d+',
        r'^EFTA\d+',
        r'^\d+[-/]\d+',
        r'^[A-Z]{2,3}\d{2,}',
        r'^\d+$',
        r'^[^a-zA-Z]*$',
        r'\.jpg$|\.png$|\.pdf$',
        r'^https?://',
        r'@',
        r'#\d+',
    ]
    
    compiled_patterns = [re.compile(p, re.IGNORECASE) for p in NON_NAME_PATTERNS]
    
    filtered = []
    seen = set()
    
    for name in names:
        if not name:
            continue
        name = ' '.join(name.split()).strip()
        if len(name) < 2:
            continue
        name_lower = name.lower()
        if name_lower in seen:
            continue
        if '\n' in name or '\r' in name:
            continue
        alpha_count = sum(1 for c in name if c.isalpha())
        if alpha_count < len(name) * 0.5:
            continue
        if len(name) > 60:
            continue
        words = name_lower.split()
        if len(words) == 1 and words[0] in BLOCKLIST:
            continue
        if all(w in BLOCKLIST for w in words):
            continue
        if any(p.search(name) for p in compiled_patterns):
            continue
        if name.isupper() and len(name) < 4 and ' ' not in name:
            continue
        if len(words) == 1 and len(name) < 4:
            continue
        if name.endswith(',') or name.startswith(','):
            continue
        punct_count = sum(1 for c in name if c in '.,;:!?()[]{}|\\/<>@#$%^&*=+~`')
        if punct_count > 3:
            continue
        
        filtered.append(name)
        seen.add(name_lower)
    
    return filtered


# =============================================================================
# NER MODELS
# =============================================================================

_spacy_nlp = None
_gliner_model = None


def load_spacy():
    """Load spaCy model (cached)."""
    global _spacy_nlp
    if _spacy_nlp is not None:
        return _spacy_nlp
    
    try:
        import spacy
        for model_name in ["en_core_web_md", "en_core_web_sm", "en_core_web_trf"]:
            try:
                _spacy_nlp = spacy.load(model_name, disable=["parser", "lemmatizer"])
                log.info(f"Loaded spaCy model: {model_name}")
                return _spacy_nlp
            except OSError:
                continue
        log.warning("No spaCy model found. Install with: python -m spacy download en_core_web_md")
        return None
    except ImportError:
        log.warning("spaCy not installed. Install with: pip install spacy")
        return None


def load_gliner():
    """Load GLiNER model (cached)."""
    global _gliner_model
    if _gliner_model is not None:
        return _gliner_model
    
    try:
        from gliner import GLiNER
        model_name = "urchade/gliner_medium-v2.1"
        log.info(f"Loading GLiNER model: {model_name}")
        _gliner_model = GLiNER.from_pretrained(model_name)
        log.info("Loaded GLiNER model")
        return _gliner_model
    except ImportError:
        log.warning("GLiNER not installed. Install with: pip install gliner")
        return None
    except Exception as e:
        log.warning(f"Failed to load GLiNER: {e}")
        return None


# =============================================================================
# NER EXTRACTION
# =============================================================================

def extract_ner(text: str, use_gliner: bool = True) -> dict:
    """
    Extract NER entities from text.
    Returns dict with person_names, organizations, locations.
    """
    result = {
        "person_names": [],
        "organizations": [],
        "locations": [],
        "confidence": "",
    }
    
    if not text or not isinstance(text, str) or len(text.strip()) < 20:
        return result
    
    # Truncate very long text
    text = text[:100000]
    
    persons = []
    orgs = []
    locs = []
    
    # 1. spaCy NER
    nlp = load_spacy()
    if nlp is not None:
        try:
            doc = nlp(text[:50000])  # spaCy limit
            for ent in doc.ents:
                if ent.label_ == "PERSON":
                    persons.append(ent.text.strip())
                elif ent.label_ == "ORG":
                    orgs.append(ent.text.strip())
                elif ent.label_ in ("GPE", "LOC"):
                    locs.append(ent.text.strip())
        except Exception as e:
            log.debug(f"spaCy failed: {e}")
    
    # 2. GLiNER (optional)
    if use_gliner:
        gliner = load_gliner()
        if gliner is not None:
            try:
                labels = ["person", "organization", "location"]
                # GLiNER has context limits, process in chunks
                for chunk_start in range(0, min(len(text), 16000), 4000):
                    chunk = text[chunk_start:chunk_start + 4000]
                    if len(chunk) < 20:
                        continue
                    predictions = gliner.predict_entities(chunk, labels, threshold=0.3)
                    for pred in predictions:
                        entity_text = pred.get("text", "").strip()
                        label = pred.get("label", "").lower()
                        if not entity_text or len(entity_text) < 2:
                            continue
                        if label == "person":
                            persons.append(entity_text)
                        elif label == "organization":
                            orgs.append(entity_text)
                        elif label == "location":
                            locs.append(entity_text)
            except Exception as e:
                log.debug(f"GLiNER failed: {e}")
    
    # Deduplicate and filter
    result["person_names"] = filter_ner_candidates(list(set(persons)))
    result["organizations"] = list(set(orgs))[:10]
    result["locations"] = list(set(locs))[:10]
    
    if result["person_names"]:
        result["confidence"] = "0.6" if use_gliner and _gliner_model else "0.4"
    
    return result


# =============================================================================
# BATCH PROCESSING
# =============================================================================

def process_batch(df_batch: pd.DataFrame, use_gliner: bool) -> pd.DataFrame:
    """Process a batch of rows and add NER columns."""
    
    ner_candidates_list = []
    ner_confidence_list = []
    ner_orgs_list = []
    ner_locs_list = []
    
    for _, row in df_batch.iterrows():
        body = row.get("body_text", "")
        ner_result = extract_ner(body, use_gliner=use_gliner)
        
        ner_candidates_list.append(",".join(ner_result["person_names"][:15]))
        ner_confidence_list.append(ner_result["confidence"])
        ner_orgs_list.append(",".join(ner_result["organizations"]))
        ner_locs_list.append(",".join(ner_result["locations"]))
    
    df_batch = df_batch.copy()
    df_batch["ner_candidates"] = ner_candidates_list
    df_batch["ner_confidence"] = ner_confidence_list
    df_batch["ner_organizations"] = ner_orgs_list
    df_batch["ner_locations"] = ner_locs_list
    
    return df_batch


# =============================================================================
# MAIN
# =============================================================================

def main():
    parser = argparse.ArgumentParser(description="Post-processing NER")
    parser.add_argument("--no-gliner", action="store_true",
                        help="Skip GLiNER, use spaCy only (faster)")
    parser.add_argument("--batch-size", type=int, default=100,
                        help="Rows per batch (default 100)")
    parser.add_argument("--resume", action="store_true",
                        help="Resume from checkpoint")
    parser.add_argument("--input", type=str, default=None,
                        help="Input CSV (default: config.OUTPUT_CSV)")
    parser.add_argument("--output", type=str, default=None,
                        help="Output CSV (default: same as input)")
    args = parser.parse_args()

    # Paths
    input_csv = Path(args.input) if args.input else config.OUTPUT_CSV
    output_csv = Path(args.output) if args.output else input_csv
    checkpoint_file = config.OUTPUT_DIR / "ner_checkpoint.txt"
    
    if not input_csv.exists():
        log.error(f"CSV not found: {input_csv}")
        log.error("Run python run_pipeline.py first.")
        sys.exit(1)

    log.info(f"Loading {input_csv} ...")
    df = pd.read_csv(input_csv, dtype=str, low_memory=False)
    total_rows = len(df)
    log.info(f"  {total_rows:,} rows loaded")

    # Resume support
    start_idx = 0
    if args.resume and checkpoint_file.exists():
        try:
            start_idx = int(checkpoint_file.read_text().strip())
            log.info(f"  Resuming from row {start_idx:,}")
        except:
            pass

    # Initialize NER columns if missing
    for col in ["ner_candidates", "ner_confidence", "ner_organizations", "ner_locations"]:
        if col not in df.columns:
            df[col] = ""

    # Pre-load models
    use_gliner = not args.no_gliner
    log.info("Loading NER models...")
    load_spacy()
    if use_gliner:
        load_gliner()
    
    log.info(f"Processing {total_rows - start_idx:,} rows...")
    log.info(f"  GLiNER: {'enabled' if use_gliner else 'disabled'}")
    log.info(f"  Batch size: {args.batch_size}")
    
    # Process in batches with progress bar
    batch_size = args.batch_size
    processed = 0
    
    try:
        for batch_start in tqdm(range(start_idx, total_rows, batch_size), 
                                 desc="NER", unit="batch"):
            batch_end = min(batch_start + batch_size, total_rows)
            df_batch = df.iloc[batch_start:batch_end]
            
            # Process batch
            df_processed = process_batch(df_batch, use_gliner)
            
            # Update main dataframe
            for col in ["ner_candidates", "ner_confidence", "ner_organizations", "ner_locations"]:
                df.loc[batch_start:batch_end-1, col] = df_processed[col].values
            
            processed += (batch_end - batch_start)
            
            # Save checkpoint every 10 batches
            if (batch_start // batch_size) % 10 == 0:
                checkpoint_file.write_text(str(batch_end))
        
        # Final save
        log.info(f"Saving to {output_csv} ...")
        df.to_csv(output_csv, index=False)
        
        # Clean up checkpoint
        if checkpoint_file.exists():
            checkpoint_file.unlink()
        
        # Summary
        has_ner = (df["ner_candidates"] != "").sum()
        log.info("=" * 50)
        log.info("NER Post-processing Complete")
        log.info(f"  Total rows:      {total_rows:,}")
        log.info(f"  Rows with NER:   {has_ner:,}")
        log.info(f"  Output:          {output_csv}")
        log.info("=" * 50)
        
    except KeyboardInterrupt:
        log.info("\nInterrupted — saving progress...")
        df.to_csv(output_csv, index=False)
        checkpoint_file.write_text(str(batch_start))
        log.info(f"  Saved. Resume with: python run_ner_post.py --resume")
        sys.exit(1)


if __name__ == "__main__":
    main()
