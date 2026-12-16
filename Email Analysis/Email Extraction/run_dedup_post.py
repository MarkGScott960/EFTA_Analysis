#!/usr/bin/env python3
# =============================================================================
# run_dedup_post.py
# =============================================================================
# Post-processing deduplication — run AFTER run_pipeline.py, BEFORE run_enrich.py
#
# Finds duplicate emails in results.csv using 3-pass deduplication:
#   1. Exact hash — identical body text
#   2. MinHash/LSH — near-duplicate detection
#   3. Semantic — embedding similarity (optional, slower)
#
# Adds columns:
#   is_duplicate      — 1 if this row is a duplicate of another
#   duplicate_of      — filename of the "canonical" version
#   duplicate_method  — how it was detected (exact/minhash/semantic)
#   duplicate_score   — similarity score
#
# Usage:
#   python run_dedup_post.py                    # run all passes
#   python run_dedup_post.py --no-semantic      # skip semantic (faster)
#   python run_dedup_post.py --threshold 0.85   # adjust similarity threshold
#   python run_dedup_post.py --dry-run          # just report, don't modify CSV
# =============================================================================

import argparse
import hashlib
import logging
import sys
from pathlib import Path

import pandas as pd
import numpy as np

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
# DEDUPLICATION HELPERS
# =============================================================================

def content_hash(text: str) -> str:
    """SHA-256 of normalized text."""
    if not isinstance(text, str):
        return ""
    normalized = " ".join(text.lower().split())
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def text_shingles(text: str, k: int = 5) -> set[str]:
    """Generate character k-shingles from normalized text."""
    if not isinstance(text, str):
        return set()
    normalized = " ".join(text.lower().split())
    if len(normalized) < k:
        return {normalized} if normalized else set()
    return {normalized[i:i + k] for i in range(len(normalized) - k + 1)}


# =============================================================================
# EXACT HASH DEDUP
# =============================================================================

def find_exact_duplicates(df: pd.DataFrame) -> list[tuple[int, int, float, str]]:
    """
    Find exact duplicates by content hash.
    Returns list of (duplicate_idx, canonical_idx, score, method)
    """
    log.info("Pass 1: Exact hash matching...")
    
    # Compute hashes
    df["_hash"] = df["body_text"].apply(content_hash)
    
    # Group by hash
    duplicates = []
    hash_groups = df[df["_hash"] != ""].groupby("_hash").indices
    
    for h, indices in hash_groups.items():
        if len(indices) > 1:
            # First one is canonical, rest are duplicates
            canonical = indices[0]
            for dup in indices[1:]:
                duplicates.append((dup, canonical, 1.0, "exact"))
    
    df.drop(columns=["_hash"], inplace=True)
    log.info(f"  Found {len(duplicates)} exact duplicates")
    return duplicates


# =============================================================================
# MINHASH/LSH DEDUP
# =============================================================================

def find_minhash_duplicates(
    df: pd.DataFrame, 
    threshold: float = 0.80,
    already_marked: set[int] = None,
) -> list[tuple[int, int, float, str]]:
    """
    Find near-duplicates using MinHash/LSH.
    Returns list of (duplicate_idx, canonical_idx, score, method)
    """
    try:
        from datasketch import MinHash, MinHashLSH
    except ImportError:
        log.warning("datasketch not installed — skipping MinHash dedup")
        log.warning("Install with: pip install datasketch")
        return []
    
    log.info("Pass 2: MinHash/LSH near-duplicate detection...")
    
    already_marked = already_marked or set()
    duplicates = []
    
    # Only process rows with sufficient text that aren't already marked
    valid_rows = []
    for idx, row in df.iterrows():
        if idx in already_marked:
            continue
        text = row.get("body_text", "")
        if isinstance(text, str) and len(text) > 100:
            valid_rows.append((idx, text))
    
    if len(valid_rows) < 2:
        log.info("  Not enough documents for MinHash")
        return []
    
    log.info(f"  Building MinHash signatures for {len(valid_rows)} documents...")
    
    # Build signatures
    num_perm = 128
    signatures = {}
    for idx, text in valid_rows:
        shingles = text_shingles(text, k=5)
        if not shingles:
            continue
        mh = MinHash(num_perm=num_perm)
        for s in shingles:
            mh.update(s.encode("utf-8"))
        signatures[idx] = mh
    
    # Build LSH index
    lsh = MinHashLSH(threshold=threshold, num_perm=num_perm)
    for idx, mh in signatures.items():
        try:
            lsh.insert(str(idx), mh)
        except ValueError:
            pass
    
    # Query for candidates
    seen = set()
    for idx, mh in signatures.items():
        candidates = lsh.query(mh)
        for cand_str in candidates:
            cand_idx = int(cand_str)
            if cand_idx == idx:
                continue
            
            pair = tuple(sorted([idx, cand_idx]))
            if pair in seen:
                continue
            seen.add(pair)
            
            jaccard = signatures[idx].jaccard(signatures[cand_idx])
            if jaccard >= threshold:
                # Lower index is canonical
                canonical = min(idx, cand_idx)
                dup = max(idx, cand_idx)
                duplicates.append((dup, canonical, round(jaccard, 4), "minhash"))
    
    log.info(f"  Found {len(duplicates)} MinHash duplicates")
    return duplicates


# =============================================================================
# SEMANTIC DEDUP
# =============================================================================

def find_semantic_duplicates(
    df: pd.DataFrame,
    threshold: float = 0.95,
    already_marked: set[int] = None,
) -> list[tuple[int, int, float, str]]:
    """
    Find duplicates using embedding cosine similarity.
    Returns list of (duplicate_idx, canonical_idx, score, method)
    """
    try:
        from sentence_transformers import SentenceTransformer
    except ImportError:
        log.warning("sentence-transformers not installed — skipping semantic dedup")
        log.warning("Install with: pip install sentence-transformers")
        return []
    
    log.info("Pass 3: Semantic embedding similarity...")
    
    already_marked = already_marked or set()
    duplicates = []
    
    # Only process rows with sufficient text that aren't already marked
    valid_rows = []
    for idx, row in df.iterrows():
        if idx in already_marked:
            continue
        text = row.get("body_text", "")
        if isinstance(text, str) and len(text) > 50:
            # Truncate for embedding
            valid_rows.append((idx, text[:2000]))
    
    if len(valid_rows) < 2:
        log.info("  Not enough documents for semantic dedup")
        return []
    
    log.info(f"  Computing embeddings for {len(valid_rows)} documents...")
    
    model = SentenceTransformer("all-MiniLM-L6-v2")
    indices = [idx for idx, _ in valid_rows]
    texts = [text for _, text in valid_rows]
    
    embeddings = model.encode(
        texts, 
        batch_size=32, 
        show_progress_bar=True,
        normalize_embeddings=True
    )
    
    # Cosine similarity matrix
    log.info("  Computing similarity matrix...")
    sim_matrix = np.dot(embeddings, embeddings.T)
    
    for i in range(len(indices)):
        for j in range(i + 1, len(indices)):
            sim = float(sim_matrix[i, j])
            if sim >= threshold:
                canonical = indices[i]
                dup = indices[j]
                duplicates.append((dup, canonical, round(sim, 4), "semantic"))
    
    log.info(f"  Found {len(duplicates)} semantic duplicates")
    return duplicates


# =============================================================================
# MAIN
# =============================================================================

def main():
    parser = argparse.ArgumentParser(description="Post-processing deduplication")
    parser.add_argument("--no-semantic", action="store_true", 
                        help="Skip semantic dedup (faster)")
    parser.add_argument("--threshold", type=float, default=0.85,
                        help="Similarity threshold for MinHash (default 0.85)")
    parser.add_argument("--semantic-threshold", type=float, default=0.95,
                        help="Similarity threshold for semantic (default 0.95)")
    parser.add_argument("--dry-run", action="store_true",
                        help="Report duplicates but don't modify CSV")
    args = parser.parse_args()

    if not config.OUTPUT_CSV.exists():
        log.error(f"CSV not found: {config.OUTPUT_CSV}")
        log.error("Run python run_pipeline.py first.")
        sys.exit(1)

    log.info(f"Loading {config.OUTPUT_CSV} ...")
    df = pd.read_csv(config.OUTPUT_CSV, dtype=str, low_memory=False)
    log.info(f"  {len(df):,} email rows loaded")

    # Initialize dedup columns
    df["is_duplicate"] = 0
    df["duplicate_of"] = ""
    df["duplicate_method"] = ""
    df["duplicate_score"] = ""

    all_duplicates = []
    marked_indices = set()

    # Pass 1: Exact hash
    exact_dups = find_exact_duplicates(df)
    for dup_idx, canon_idx, score, method in exact_dups:
        if dup_idx not in marked_indices:
            all_duplicates.append((dup_idx, canon_idx, score, method))
            marked_indices.add(dup_idx)

    # Pass 2: MinHash
    minhash_dups = find_minhash_duplicates(df, threshold=args.threshold, 
                                            already_marked=marked_indices)
    for dup_idx, canon_idx, score, method in minhash_dups:
        if dup_idx not in marked_indices:
            all_duplicates.append((dup_idx, canon_idx, score, method))
            marked_indices.add(dup_idx)

    # Pass 3: Semantic (optional)
    if not args.no_semantic:
        semantic_dups = find_semantic_duplicates(df, threshold=args.semantic_threshold,
                                                  already_marked=marked_indices)
        for dup_idx, canon_idx, score, method in semantic_dups:
            if dup_idx not in marked_indices:
                all_duplicates.append((dup_idx, canon_idx, score, method))
                marked_indices.add(dup_idx)

    # Apply markings
    for dup_idx, canon_idx, score, method in all_duplicates:
        df.loc[dup_idx, "is_duplicate"] = 1
        df.loc[dup_idx, "duplicate_of"] = df.loc[canon_idx, "filename"]
        df.loc[dup_idx, "duplicate_method"] = method
        df.loc[dup_idx, "duplicate_score"] = score

    # Summary
    log.info("=" * 50)
    log.info("Deduplication Summary")
    log.info(f"  Total emails:        {len(df):,}")
    log.info(f"  Duplicates found:    {len(all_duplicates):,}")
    log.info(f"  Unique emails:       {len(df) - len(all_duplicates):,}")
    log.info(f"  - Exact matches:     {sum(1 for _, _, _, m in all_duplicates if m == 'exact'):,}")
    log.info(f"  - MinHash matches:   {sum(1 for _, _, _, m in all_duplicates if m == 'minhash'):,}")
    log.info(f"  - Semantic matches:  {sum(1 for _, _, _, m in all_duplicates if m == 'semantic'):,}")
    log.info("=" * 50)

    if args.dry_run:
        log.info("Dry run — CSV not modified")
    else:
        # Save
        log.info(f"Saving to {config.OUTPUT_CSV} ...")
        df.to_csv(config.OUTPUT_CSV, index=False)
        
        # Also save dedup report
        if all_duplicates:
            report_path = config.OUTPUT_DIR / "dedup_report.csv"
            report_data = []
            for dup_idx, canon_idx, score, method in all_duplicates:
                report_data.append({
                    "duplicate_file": df.loc[dup_idx, "filename"],
                    "canonical_file": df.loc[canon_idx, "filename"],
                    "score": score,
                    "method": method,
                })
            pd.DataFrame(report_data).to_csv(report_path, index=False)
            log.info(f"  Dedup report: {report_path}")

    log.info("Done!")


if __name__ == "__main__":
    main()
