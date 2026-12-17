# Scoping scripts

Small read-only measurements that settle scope questions before anything is built. They are not part of the pipeline.

## S-1: corpus profile

Double-click `run-profile.bat`, or from this folder in PowerShell: `python profile_corpus.py`.

- Reads about 30,000 sampled PDFs (seeded, drawn from `../../audit-log/outputs/manifest.csv`): every file in the small sets; in the large sets 2,000 random files, 200 long files, and 150 runs of 10 consecutive files.
- Needs Python 3.9+ and PyMuPDF, the same as the audit scripts.
- Never writes inside the data root. Writes three files to `../data/scoping/` (git-ignored):
  - `profile-summary.md`: the tables to read.
  - `profile-files.csv`: one row per sampled file.
  - `profile-pages.csv`: one row per page read.
- Outputs contain counts, flags, label words, and software names, no page text. They can still contain a name where a format uses names as line labels, so they stay out of git.
- `--limit 200` runs a smoke test. `--perSet`, `--runs`, and `--seed` change the sample.

## S-2: name-string profile

Double-click `run-names.bat`, or `python profile_names.py`. Needs `profile_corpus.py` in the same folder.

- Reads the same sample as S-1 with a throwaway header reader and reports the shape of sender and recipient strings: blanks, address coverage, name formats, how concentrated the names are, and how many look like variants of each other.
- Writes one file, `../data/scoping/names-summary.md`. It contains counts and shape codes only; no name, address, or header value is written. Email domains appear only when at least 25 addresses share them.
- The near-duplicate check at the end can take a few minutes.
