#!/usr/bin/env python3
# =============================================================================
# run_enrich.py
# =============================================================================
# Second pass enrichment — run this AFTER run_pipeline.py completes.
# Reads results.csv and fills in the three second-pass confidence columns:
#
#   thread_from_confidence   — 0.7 if redacted sender shares thread with known
#   style_cluster_id         — matched known sender cluster
#   style_match_confidence   — 0.1 * cosine similarity
#   sender_embedding_zscore  — how atypical a sender is vs corpus mean
#
# Also writes two R-ready edgelists:
#   edgelist_certain.csv     — only from_confidence = 1.0
#   edgelist_probable.csv    — includes thread + style inferences (>= 0.1)
#   nodelist.csv             — one row per unique sender with covariates
#
# Usage:
#   python run_enrich.py
#   python run_enrich.py --no-embeddings   # skip sentence-transformers
#   python run_enrich.py --no-stylometry   # skip stylometric matching
#   python run_enrich.py --export-only     # skip enrichment, just export R files
# =============================================================================

import argparse
import csv
import logging
import re
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
import pandas as pd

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

FUNCTION_WORDS = {
    'the','and','of','to','a','in','is','that','it','was',
    'for','on','are','as','with','his','they','at','be','this',
    'from','or','had','by','but','not','what','all','were','we',
}


# =============================================================================
# STYLOMETRY
# =============================================================================

def fingerprint(text: str):
    """
    5-feature stylometric fingerprint.
    Returns numpy array or None if text is too short.
    """
    if not text or len(text.split()) < 30:
        return None
    words     = re.findall(r'\b[a-zA-Z]+\b', text.lower())
    if len(words) < 30:
        return None
    sentences = [s for s in re.split(r'[.!?]+', text) if s.strip()]
    return np.array([
        np.mean([len(s.split()) for s in sentences]) if sentences else 0,
        len(set(words)) / len(words),
        sum(1 for w in words if w in FUNCTION_WORDS) / len(words),
        np.mean([len(w) for w in words]),
        sum(1 for c in text if c in '.,;:!?') / max(len(text), 1),
    ])


def cosine_sim(a, b) -> float:
    denom = np.linalg.norm(a) * np.linalg.norm(b)
    return float(np.dot(a, b) / denom) if denom > 0 else 0.0


def run_stylometry(df: pd.DataFrame, threshold: float = 0.85) -> pd.DataFrame:
    """
    Build fingerprints for confirmed senders (from_confidence=1.0).
    Match redacted senders against them.
    Adds style_cluster_id and style_match_confidence columns.
    """
    log.info("Running stylometry ...")

    # Aggregate body text per sender
    confirmed = (
        df[df["from_confidence"] == 1.0]
        .groupby("email_from")["body_text"]
        .apply(lambda texts: " ".join(t for t in texts if isinstance(t, str)))
        .reset_index()
    )

    # Build fingerprints for confirmed senders
    confirmed_fps = {}
    for _, row in confirmed.iterrows():
        fp = fingerprint(row["body_text"])
        if fp is not None:
            confirmed_fps[row["email_from"]] = fp

    if not confirmed_fps:
        log.info("  No confirmed senders with sufficient text for stylometry")
        df["style_cluster_id"]       = ""
        df["style_match_confidence"] = ""
        return df

    log.info(f"  {len(confirmed_fps)} confirmed sender fingerprints built")

    # For each redacted sender email, find best match
    def match_row(row):
        if row["from_confidence"] == 1.0:
            return "", ""
        body = row.get("body_text", "")
        if not isinstance(body, str) or len(body.split()) < 30:
            return "", ""
        fp = fingerprint(body)
        if fp is None:
            return "", ""
        best_sim   = 0.0
        best_sender = ""
        for sender, cfp in confirmed_fps.items():
            sim = cosine_sim(fp, cfp)
            if sim > best_sim:
                best_sim    = sim
                best_sender = sender
        if best_sim >= threshold:
            return best_sender, round(best_sim * 0.1, 4)
        return "", ""

    results = df.apply(match_row, axis=1, result_type="expand")
    df["style_cluster_id"]       = results[0]
    df["style_match_confidence"] = results[1].replace(0, "")

    matched = (df["style_cluster_id"] != "").sum()
    log.info(f"  {matched} redacted emails matched to a known sender cluster")
    return df


# =============================================================================
# THREAD CONFIDENCE
# =============================================================================

def run_thread_confidence(df: pd.DataFrame) -> pd.DataFrame:
    """
    For emails where from_confidence=0.0 (redacted sender) but they share
    a thread_id with emails where from_confidence=1.0, assign
    thread_from_confidence=0.7.
    """
    log.info("Computing thread confidence ...")

    # Find thread_ids that have at least one known sender
    threads_with_known = set(
        df[(df["from_confidence"] == 1.0) & (df["thread_id"] != "")]["thread_id"]
    )

    def thread_conf(row):
        if row["from_confidence"] == 1.0:
            return ""
        if row["thread_id"] != "" and row["thread_id"] in threads_with_known:
            return 0.7
        return ""

    df["thread_from_confidence"] = df.apply(thread_conf, axis=1)
    assigned = (df["thread_from_confidence"] == 0.7).sum()
    log.info(f"  {assigned} redacted emails assigned thread_from_confidence=0.7")
    return df


# =============================================================================
# EMBEDDINGS
# =============================================================================

def run_embeddings(df: pd.DataFrame) -> pd.DataFrame:
    """
    Generate sentence-transformer embeddings per sender.
    Compute z-score of each sender's mean embedding vs corpus mean.
    Adds sender_embedding_zscore column.
    """
    log.info("Running embeddings ...")

    try:
        from sentence_transformers import SentenceTransformer
        from sklearn.preprocessing import StandardScaler
    except ImportError:
        log.warning("sentence-transformers or scikit-learn not installed — "
                    "skipping embeddings. pip install sentence-transformers scikit-learn")
        df["sender_embedding_zscore"] = ""
        return df

    model = SentenceTransformer("all-MiniLM-L6-v2")

    # Aggregate body text per confirmed sender
    confirmed = (
        df[df["from_confidence"] == 1.0]
        .groupby("email_from")["body_text"]
        .apply(lambda texts: " ".join(
            t[:500] for t in texts if isinstance(t, str)
        ))
        .reset_index()
    )
    confirmed = confirmed[confirmed["body_text"].str.len() > 50]

    if len(confirmed) < 3:
        log.info("  Fewer than 3 confirmed senders with text — skipping embeddings")
        df["sender_embedding_zscore"] = ""
        return df

    log.info(f"  Encoding {len(confirmed)} senders ...")
    embeddings = model.encode(
        confirmed["body_text"].tolist(),
        show_progress_bar=False,
        batch_size=32,
    )   # shape: (n_senders, 384)

    # Compute L2 norm of each sender's embedding (distance from origin)
    # Then z-score across senders — high z = atypical writing style
    norms   = np.linalg.norm(embeddings, axis=1)
    z_scores = (norms - norms.mean()) / (norms.std() + 1e-9)

    sender_z = dict(zip(confirmed["email_from"], z_scores.round(3)))

    df["sender_embedding_zscore"] = df["email_from"].map(sender_z).fillna("")
    log.info(f"  Z-scores computed for {len(sender_z)} senders")
    return df


# =============================================================================
# R EXPORT
# =============================================================================

def export_r_files(df: pd.DataFrame, r_dir: Path):
    """
    Write edgelists and nodelist for R/statnet/ergm.
    """
    r_dir.mkdir(parents=True, exist_ok=True)
    log.info(f"Exporting R files to {r_dir} ...")

    # Resolve sender for each email — best available confidence
    def best_sender(row):
        if row["from_confidence"] == 1.0:
            return row["email_from"], 1.0
        if row["thread_from_confidence"] == 0.7:
            # Use the known sender from the same thread as a proxy
            return f"[thread_inferred:{row['thread_id']}]", 0.7
        if row["style_cluster_id"]:
            return f"[style_match:{row['style_cluster_id']}]", float(row["style_match_confidence"] or 0)
        return row["email_from"] or "[REDACTED]", 0.0

    df[["resolved_from", "edge_confidence"]] = df.apply(
        lambda r: pd.Series(best_sender(r)), axis=1
    )

    # Explode recipients (to field may have multiple addresses)
    def split_to(val):
        if not isinstance(val, str) or not val.strip():
            return ["[UNKNOWN]"]
        return [a.strip() for a in re.split(r'[,;]', val) if a.strip()]

    df_exp = df.copy()
    df_exp["recipient_list"] = df_exp["email_to"].apply(split_to)
    df_exp = df_exp.explode("recipient_list")

    # Build edgelist
    edges = df_exp.groupby(
        ["resolved_from", "recipient_list"]
    ).agg(
        n_emails            = ("filename",              "count"),
        mean_confidence     = ("edge_confidence",       "mean"),
        has_redacted_content= ("redaction_count",       lambda x: int((x > 0).any())),
        mean_redact_density = ("redaction_density_pct", "mean"),
        n_threads           = ("thread_id",             "nunique"),
    ).reset_index().rename(columns={
        "resolved_from":   "sender",
        "recipient_list":  "receiver",
    })
    edges["mean_confidence"]     = edges["mean_confidence"].round(3)
    edges["mean_redact_density"] = edges["mean_redact_density"].round(2)

    # Certain = only confirmed header edges
    certain = edges[edges["mean_confidence"] >= 1.0]
    certain.to_csv(r_dir / "edgelist_certain.csv",  index=False)

    # Probable = includes thread + style inferences
    probable = edges[edges["mean_confidence"] >= 0.1]
    probable.to_csv(r_dir / "edgelist_probable.csv", index=False)

    log.info(f"  Certain edges:  {len(certain):,} pairs")
    log.info(f"  Probable edges: {len(probable):,} pairs")

    # Nodelist — one row per unique person
    all_persons = pd.concat([
        edges["sender"].rename("person"),
        edges["receiver"].rename("person"),
    ]).unique()

    sender_stats = df.groupby("email_from").agg(
        n_sent              = ("filename",              "count"),
        mean_redact_density = ("redaction_density_pct", "mean"),
        embedding_zscore    = ("sender_embedding_zscore","first"),
        from_confidence     = ("from_confidence",       "first"),
    ).reset_index().rename(columns={"email_from": "person"})

    nodelist = pd.DataFrame({"person": all_persons})
    nodelist = nodelist.merge(sender_stats, on="person", how="left")
    nodelist["is_redacted"] = (nodelist["from_confidence"] == 0.0).astype(int)
    nodelist["n_sent"]      = nodelist["n_sent"].fillna(0).astype(int)
    nodelist.to_csv(r_dir / "nodelist.csv", index=False)
    log.info(f"  Nodelist: {len(nodelist):,} persons")

    # R starter script
    r_script = '''\
# ============================================================
# Load pipeline output into R for ERGM analysis
# requires: install.packages(c("statnet", "ergm", "readr"))
# ============================================================

library(statnet)
library(ergm)
library(readr)

edges <- read_csv("edgelist_certain.csv")
nodes <- read_csv("nodelist.csv")

net <- as.network(
  edges[, c("sender", "receiver")],
  directed    = TRUE,
  vertices    = data.frame(person = nodes$person),
  matrix.type = "edgelist"
)

set.vertex.attribute(net, "is_redacted",    nodes$is_redacted)
set.vertex.attribute(net, "n_sent",         nodes$n_sent)
set.vertex.attribute(net, "redact_density", nodes$mean_redact_density)

set.edge.attribute(net, "n_emails",      edges$n_emails)
set.edge.attribute(net, "has_redacted",  edges$has_redacted_content)
set.edge.attribute(net, "confidence",    edges$mean_confidence)

model <- ergm(
  net ~ edges
      + mutual
      + nodecov("redact_density")
      + nodematch("is_redacted")
      + edgecov("has_redacted")
)
summary(model)
'''
    (r_dir / "load_network.R").write_text(r_script)
    log.info(f"  R starter script written")


# =============================================================================
# MAIN
# =============================================================================

def main():
    parser = argparse.ArgumentParser(description="Second pass enrichment")
    parser.add_argument("--no-embeddings", action="store_true")
    parser.add_argument("--no-stylometry", action="store_true")
    parser.add_argument("--export-only",   action="store_true")
    parser.add_argument("--threshold",     type=float, default=0.85,
                        help="Stylometry cosine similarity threshold (default 0.85)")
    args = parser.parse_args()

    if not config.OUTPUT_CSV.exists():
        log.error(f"CSV not found: {config.OUTPUT_CSV}")
        log.error("Run python run_pipeline.py first.")
        sys.exit(1)

    log.info(f"Loading {config.OUTPUT_CSV} ...")
    df = pd.read_csv(config.OUTPUT_CSV, dtype=str, low_memory=False)
    df["from_confidence"] = pd.to_numeric(df["from_confidence"], errors="coerce").fillna(0.0)
    df["to_confidence"]   = pd.to_numeric(df["to_confidence"],   errors="coerce").fillna(0.0)
    df["redaction_count"] = pd.to_numeric(df["redaction_count"], errors="coerce").fillna(0)
    df["redaction_density_pct"] = pd.to_numeric(df["redaction_density_pct"], errors="coerce").fillna(0.0)
    df["thread_id"]       = df["thread_id"].fillna("")
    log.info(f"  {len(df):,} email rows loaded")

    if not args.export_only:
        # Thread confidence (fast, always run)
        df = run_thread_confidence(df)

        # Stylometry
        if not args.no_stylometry:
            df = run_stylometry(df, threshold=args.threshold)
        else:
            df["style_cluster_id"]       = ""
            df["style_match_confidence"] = ""

        # Embeddings
        if not args.no_embeddings:
            df = run_embeddings(df)
        else:
            df["sender_embedding_zscore"] = ""

        # Write enriched CSV back
        log.info(f"Writing enriched CSV ...")
        df.to_csv(config.OUTPUT_CSV, index=False)
        log.info(f"  Saved: {config.OUTPUT_CSV}")

    # R export
    r_dir = config.OUTPUT_DIR / "r"
    export_r_files(df, r_dir)

    log.info("=" * 50)
    log.info("Enrichment complete")
    log.info(f"  Enriched CSV : {config.OUTPUT_CSV}")
    log.info(f"  R files      : {r_dir}")
    log.info("=" * 50)


if __name__ == "__main__":
    main()
