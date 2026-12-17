#!/usr/bin/env python3
"""
profile_names.py  --  scoping step S-2: the shape of sender and recipient strings (READ-ONLY).

Purpose: decision D4 (identity resolution) needs to know what the name strings look like
before a method is chosen. This runs a throwaway header reader over the S-1 sample and
reports patterns only.

Privacy: no name, address, or header value is written to any output. Strings are held in
memory, reduced to shape codes (Aa = capitalized word, a = lowercase word, A = all caps,
9 = digits, @ = an email address), counted, and discarded. Email domains are reported only
when at least MIN_DOMAIN_COUNT addresses share them. Output is one file of counts in
solo-selenium/data/scoping/ (git-ignored).

The header reader here is NOT the production parser and has no measured accuracy.

Requires: Python 3.9+ and PyMuPDF. Run from this folder:
  python profile_names.py
  python profile_names.py --limit 300      # smoke test
"""
import argparse
import collections
import os
import re
import sys
import time
from multiprocessing import Pool

from profile_corpus import (DEFAULT_DATA_ROOT, DEFAULT_MANIFEST, DEFAULT_OUT_DIR, MAX_PAGES_READ,
                            draw_sample, load_pymupdf, percent)

PARTY_LABELS = ("from", "to", "cc", "bcc")
LABEL_RE = re.compile(r"^\s*(From|To|Sent|Date|Subject|Cc|Bcc|Attachments?|Importance)\s*:\s*(.*)$", re.I)
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
LOOSE_AT_RE = re.compile(r"\S+@\S+")
TITLE_RE = re.compile(r"^(mr|mrs|ms|miss|dr|prof|hon|sen|rep|judge)\b\.?", re.I)
BEHALF_RE = re.compile(r"on behalf of", re.I)
MAX_RECIPIENT_LINES = 6
MIN_DOMAIN_COUNT = 25
NEAR_POOL = 15000        # distinct names considered in the near-duplicate check
NEAR_PROBES = 300        # most frequent names probed for near-duplicates
TOP_SHAPES = 15


def shape_of(value):
    """Reduce a string to a shape code that carries no content."""
    text = EMAIL_RE.sub("@", value)
    parts = []
    for token in re.findall(r"@|[A-Za-z]+|\d+|[^\sA-Za-z\d]", text):
        if token == "@":
            parts.append("@")
        elif token.isdigit():
            parts.append("9")
        elif token.isalpha():
            if len(token) == 1:
                parts.append("I" if token.isupper() else "i")
            elif token.isupper():
                parts.append("A")
            elif token.islower():
                parts.append("a")
            elif token[0].isupper() and token[1:].islower():
                parts.append("Aa")
            else:
                parts.append("aA")
        else:
            parts.append(token)
    code = " ".join(parts)
    code = re.sub(r"(Aa )(Aa )(Aa )(Aa )+", "Aa Aa Aa Aa+ ", code + " ").strip()
    return code[:60]


def name_key(value):
    """Letters only, lowercase, address removed: the crude key used to count distinct names."""
    return re.sub(r"[^a-z]", "", EMAIL_RE.sub("", value).lower())


def split_recipients(value):
    if ";" in value:
        return [part.strip() for part in value.split(";") if part.strip()]
    addresses = EMAIL_RE.findall(value)
    if len(addresses) >= 2:
        pieces = re.split(r"(?<=[>\])]),\s*|,\s*(?=[^,]*@)", value)
        return [part.strip() for part in pieces if part.strip()]
    return [value.strip()] if value.strip() else []


def read_parties(lines):
    """Yield (role, isTopBlock, rawValue) for header blocks on one page. Throwaway logic."""
    count = len(lines)
    index = 0
    blockNo = 0
    while index < count:
        match = LABEL_RE.match(lines[index])
        if not match or match.group(1).lower() != "from":
            index += 1
            continue
        block = []
        cursor = index
        seen = set()
        misses = 0
        while cursor < count and misses <= 3:
            labelMatch = LABEL_RE.match(lines[cursor])
            if not labelMatch:
                misses += 1
                cursor += 1
                continue
            label = labelMatch.group(1).lower()
            if label in seen:
                break
            seen.add(label)
            misses = 0
            value = labelMatch.group(2).strip()
            cursor += 1
            limit = MAX_RECIPIENT_LINES if label in ("to", "cc", "bcc") else 1
            taken = 0
            while cursor < count and taken < limit and lines[cursor].strip() \
                    and not LABEL_RE.match(lines[cursor]):
                if value and label == "from":
                    break
                if value and not value.rstrip().endswith((";", ",")):
                    break
                value = (value + " " + lines[cursor].strip()).strip()
                cursor += 1
                taken += 1
            if label in PARTY_LABELS:
                block.append((label, value))
        if len(seen) >= 2:
            for label, value in block:
                yield label, blockNo == 0, value
            blockNo += 1
            index = cursor
        else:
            index += 1


def profile_file(task):
    """Return a list of (dataSet, role, isTop, rawPartyString). Strings never leave memory."""
    dataRoot, dataSet, fileName = task[0], task[1], task[2]
    found = []
    try:
        pymupdf = load_pymupdf()
        doc = pymupdf.open(os.path.join(dataRoot, dataSet, fileName))
        try:
            for pageIndex in range(min(len(doc), MAX_PAGES_READ)):
                lines = (doc[pageIndex].get_text("text") or "").splitlines()
                for role, isFirstBlock, value in read_parties(lines):
                    isTop = isFirstBlock and pageIndex == 0
                    if role == "from":
                        found.append((dataSet, role, isTop, value))
                    else:
                        parts = split_recipients(value) or [""]
                        for part in parts:
                            found.append((dataSet, role, isTop, part))
        finally:
            doc.close()
    except Exception:
        return [(dataSet, "error", False, "")]
    return found


def within_two_edits(left, right):
    """True if Levenshtein distance is 1 or 2 (0 excluded)."""
    if left == right or abs(len(left) - len(right)) > 2:
        return False
    previous = list(range(len(right) + 1))
    for row, charLeft in enumerate(left, 1):
        current = [row]
        best = row
        for column, charRight in enumerate(right, 1):
            cost = min(previous[column] + 1, current[column - 1] + 1,
                       previous[column - 1] + (charLeft != charRight))
            current.append(cost)
            best = min(best, cost)
        if best > 2:
            return False
        previous = current
    return previous[-1] <= 2


def write_summary(path, records, errors, elapsed, args):
    out = []
    add = out.append
    sets = sorted({record[0] for record in records})
    add("# Name-string profile (scoping step S-2)")
    add("")
    add(f"Party strings read: {len(records):,} from the S-1 sample (seed {args.seed}) in {elapsed / 60:.1f} minutes. "
        f"Files that failed to open: {errors:,}.")
    add("Throwaway header reader, no measured accuracy. Shape codes: Aa capitalized word, a lowercase word, "
        "A all-caps word, I or i single letter, aA mixed case, 9 digits, @ an email address. No strings are shown.")
    add("")

    add("## 1. Volume and blanks")
    add("")
    add("| Set | Role | Strings | Blank (redacted or unread) | In top-of-file header | In quoted header |")
    add("|---|---|---|---|---|---|")
    for dataSet in sets:
        for role in PARTY_LABELS:
            rows = [record for record in records if record[0] == dataSet and record[1] == role]
            if not rows:
                continue
            add(f"| {dataSet[-2:]} | {role} | {len(rows):,} | {percent(sum(1 for row in rows if not row[3]), len(rows))} | "
                f"{percent(sum(1 for row in rows if row[2]), len(rows))} | {percent(sum(1 for row in rows if not row[2]), len(rows))} |")
    add("")

    add("## 2. Features of non-blank strings")
    add("")
    add("| Set | Role | Non-blank | Valid address | Broken address (has @, not valid) | Name and address | Address only | "
        "Name only | One word only | Has comma | Title prefix | On behalf of | All caps | All lowercase | Has digits | Non-ASCII |")
    add("|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|")
    for dataSet in sets:
        for role in ("from", "to", "cc"):
            rows = [record[3] for record in records if record[0] == dataSet and record[1] == role and record[3]]
            if len(rows) < 30:
                continue
            total = len(rows)
            tally = collections.Counter()
            for value in rows:
                hasEmail = bool(EMAIL_RE.search(value))
                rest = EMAIL_RE.sub("", value)
                letters = re.sub(r"[^A-Za-z]", "", rest)
                words = re.findall(r"[A-Za-z]+", rest)
                tally["email"] += hasEmail
                tally["broken"] += (not hasEmail) and bool(LOOSE_AT_RE.search(value))
                tally["both"] += hasEmail and len(letters) >= 2
                tally["emailOnly"] += hasEmail and len(letters) < 2
                tally["nameOnly"] += (not hasEmail) and len(letters) >= 2
                tally["oneWord"] += (not hasEmail) and len(words) == 1
                tally["comma"] += "," in rest
                tally["title"] += bool(TITLE_RE.match(rest.strip()))
                tally["behalf"] += bool(BEHALF_RE.search(value))
                tally["caps"] += len(letters) >= 2 and letters.isupper()
                tally["lower"] += len(letters) >= 2 and letters.islower()
                tally["digits"] += bool(re.search(r"\d", rest))
                tally["nonAscii"] += any(ord(char) > 127 for char in value)
            add(f"| {dataSet[-2:]} | {role} | {total:,} | " + " | ".join(
                percent(tally[name], total) for name in
                ("email", "broken", "both", "emailOnly", "nameOnly", "oneWord", "comma", "title", "behalf",
                 "caps", "lower", "digits", "nonAscii")) + " |")
    add("")

    add("## 3. Most common shapes")
    add("")
    for role in ("from", "to"):
        shapes = collections.Counter(shape_of(record[3]) for record in records if record[1] == role and record[3])
        total = sum(shapes.values())
        add(f"Role {role}: {len(shapes):,} distinct shapes over {total:,} strings. Top {TOP_SHAPES}:")
        add("")
        add("| Shape | Share |")
        add("|---|---|")
        for code, count in shapes.most_common(TOP_SHAPES):
            add(f"| `{code.replace('|', '/')}` | {percent(count, total)} |")
        covered = sum(count for _, count in shapes.most_common(50))
        add("")
        add(f"The 50 most common shapes cover {percent(covered, total)} of {role} strings.")
        add("")

    add("## 4. How concentrated are the names")
    add("")
    add("A name key is the string with any address removed, lowercased, letters only. It joins only strings whose "
        "letters are identical in the same order, so it misses most true matches (for example a reversed "
        "name order); it is a counting device, not a resolution method.")
    add("")
    keys = collections.Counter()
    rawByKey = collections.defaultdict(set)
    for record in records:
        if record[1] in PARTY_LABELS and record[3]:
            key = name_key(record[3])
            if len(key) >= 2:
                keys[key] += 1
                rawByKey[key].add(record[3])
    total = sum(keys.values())
    ranked = keys.most_common()
    add(f"- Strings with a usable name key: {total:,}; distinct keys: {len(keys):,}.")
    for top in (1, 10, 100, 1000):
        add(f"- The {top:,} most frequent key(s) cover {percent(sum(count for _, count in ranked[:top]), total)} of strings.")
    add(f"- Keys seen once: {percent(sum(1 for _, count in ranked if count == 1), len(keys))} of distinct keys, "
        f"{percent(sum(count for _, count in ranked if count == 1), total)} of strings.")
    variants = [len(rawByKey[key]) for key, _ in ranked[:1000]]
    if variants:
        add(f"- Among the 1,000 most frequent keys, written forms per key: median {sorted(variants)[len(variants) // 2]}, "
            f"largest {max(variants)}; keys with 5 or more written forms: {sum(1 for value in variants if value >= 5):,}.")
    lengths = collections.Counter(min(len(key), 40) // 5 * 5 for key in keys)
    add("- Key length in letters (distinct keys): " + ", ".join(
        f"{start} to {start + 4}: {percent(lengths[start], len(keys))}" for start in sorted(lengths)))
    add("")

    add("## 5. Near-duplicates (likely OCR or spelling variants)")
    add("")
    pool = [key for key, _ in ranked[:NEAR_POOL] if len(key) >= 6]
    probes = pool[:NEAR_PROBES]
    withNear = 0
    nearOccurrences = 0
    for probe in probes:
        near = [other for other in pool if other is not probe and within_two_edits(probe, other)]
        if near:
            withNear += 1
            nearOccurrences += sum(keys[other] for other in near)
    probeOccurrences = sum(keys[probe] for probe in probes)
    add(f"- Of the {len(probes):,} most frequent keys (6 letters or longer), {percent(withNear, len(probes))} have at least one "
        f"other key within two letter edits among the {len(pool):,} most frequent.")
    add(f"- Strings carried by those near-duplicate keys equal {percent(nearOccurrences, probeOccurrences)} of the strings "
        "carried by the probed keys. That is the rough share of volume a variant-merging step would move.")
    add("- Caution: two different people with similar names also land within two edits. This counts candidates, not errors.")
    add("")

    add("## 6. Are addresses a reliable key")
    add("")
    namesByAddress = collections.defaultdict(set)
    addressesByName = collections.defaultdict(set)
    domains = collections.Counter()
    for record in records:
        value = record[3]
        found = EMAIL_RE.findall(value) if value else []
        if len(found) != 1:
            continue
        address = found[0].lower()
        domains[address.split("@")[1]] += 1
        key = name_key(value)
        if len(key) >= 2:
            namesByAddress[address].add(key)
            addressesByName[key].add(address)
    add(f"- Distinct valid addresses: {len(namesByAddress) or len(domains):,}.")
    if namesByAddress:
        add(f"- Addresses printed with more than one name key: {percent(sum(1 for value in namesByAddress.values() if len(value) > 1), len(namesByAddress))}.")
        add(f"- Name keys printed with more than one address: {percent(sum(1 for value in addressesByName.values() if len(value) > 1), len(addressesByName))}.")
    shown = [(domain, count) for domain, count in domains.most_common(15) if count >= MIN_DOMAIN_COUNT]
    add(f"- Domains with at least {MIN_DOMAIN_COUNT} addresses: "
        + (", ".join(f"{domain} ({count:,})" for domain, count in shown) or "none"))
    add(f"- Share of addresses in the single largest domain: {percent(domains.most_common(1)[0][1], sum(domains.values())) if domains else 'n/a'}.")
    add("")

    add("## 7. Recipients per header")
    add("")
    add("Not reported: this reader does not keep header boundaries. Left for the production parser.")
    add("")
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write("\n".join(out))


def main():
    parser = argparse.ArgumentParser(description="Profile the shape of sender and recipient strings (read-only).")
    parser.add_argument("--dataRoot", default=DEFAULT_DATA_ROOT)
    parser.add_argument("--manifest", default=DEFAULT_MANIFEST)
    parser.add_argument("--outDir", default=DEFAULT_OUT_DIR)
    parser.add_argument("--perSet", type=int, default=2000)
    parser.add_argument("--longPerSet", type=int, default=200)
    parser.add_argument("--runs", type=int, default=150)
    parser.add_argument("--runLength", type=int, default=10)
    parser.add_argument("--seed", type=int, default=20261215)
    parser.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) - 1))
    parser.add_argument("--limit", type=int, default=0)
    args = parser.parse_args()

    try:
        load_pymupdf()
    except ImportError:
        sys.exit("PyMuPDF is not installed. Run:  python -m pip install pymupdf")
    dataRoot = os.path.abspath(args.dataRoot)
    outDir = os.path.abspath(args.outDir)
    if not os.path.isdir(dataRoot):
        sys.exit("Data root not found: " + dataRoot)
    if os.path.commonpath([dataRoot, outDir]) == dataRoot:
        sys.exit("Refusing to write inside the data root. Choose another --outDir.")
    os.makedirs(outDir, exist_ok=True)

    print("Drawing the same sample as S-1 ...")
    sample, _ = draw_sample(os.path.abspath(args.manifest), args.perSet, args.longPerSet, args.runs,
                            args.runLength, args.seed)
    if args.limit:
        sample = sample[:args.limit]
    tasks = [(dataRoot,) + item for item in sample]
    print(f"Files to read: {len(tasks):,} | workers: {args.workers}")
    started = time.time()
    records = []
    errors = 0
    with Pool(args.workers) as pool:
        for done, found in enumerate(pool.imap_unordered(profile_file, tasks, chunksize=16), 1):
            for record in found:
                if record[1] == "error":
                    errors += 1
                else:
                    records.append(record)
            if done % 2000 == 0:
                print(f"  {done:,} / {len(tasks):,}", flush=True)
    print(f"Read {len(records):,} party strings. Summarizing (the near-duplicate check can take a few minutes) ...")
    summaryPath = os.path.join(outDir, "names-summary.md")
    write_summary(summaryPath, records, errors, time.time() - started, args)
    print("Done. Summary:", summaryPath)


if __name__ == "__main__":
    main()
