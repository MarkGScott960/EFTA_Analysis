# Withdrawn-file check: design note (P0-11)

Status: design, 2026-12-17. The pilot ran on 2026-12-17 and stopped, as designed, after
its five probes: the site's age gate redirects every status request that carries no
cookie. Results are under "Pilot results" below. How to run the full check is not yet
decided; the options are under "Rate and duration".

## Purpose

DOJ withdrew and re-redacted files while this copy was being downloaded (February 12 to
March 28, 2026) and may have done so since. A file DOJ no longer publishes must not
appear in the research or public tiers (scope.md section 9). The check records, for every
file in layer 0, whether the live site still serves it, and on what date that was checked.

## What the download notes show

Read on 2026-12-17, read-only, from `C:\Users\markg\DOJ_Emails\wget\` (`README.txt`,
`METHODS.txt`, `Code.R`, the `MissingUrl` lists, and `wget_log.txt`). The cookie file in
that folder was not opened.

1. URL pattern: `https://www.justice.gov/epstein/files/DataSet%20<N>/EFTA<8 digits>.pdf`,
   where N is the set number without a leading zero.
2. The site has an age gate. A request without a valid cookie is answered with
   `302 Moved Temporarily` to `/age-verify?destination=<path>`. The log holds 113 such
   redirects against 4,391 successful responses in the March 18 to 22 passes, so the
   cookie was sometimes missing or expired mid-run.
3. The gate explains the 8 "not a PDF" files in set 08. wget followed the redirect and
   saved the age-verification page under the PDF's name: the log shows one such save at
   53,695 bytes, and the 8 files in the manifest are 53,572 or 53,695 bytes of HTML. So
   those 8 numbers are download artifacts in this copy. Whether DOJ publishes real PDFs
   at those numbers is something the pilot can show; it asks for all 8.
4. The download notes record that robots.txt was reviewed on 2026-02-12 and a crawl delay
   of 15 seconds respected; the wget commands used waits of 10 seconds.
5. The four files that sit in both set 10 and set 11 were fetched from set 11 addresses
   (`MissingUrl11.txt`), so DOJ served them under set 11 as well. The pilot asks for each
   under both sets.
6. Listing pages exist: `https://www.justice.gov/epstein/doj-disclosures/data-set-<N>-files?page=<i>`
   list links to the PDFs of a set.

## Request design (as built in `src/solo_selenium/stages/withdrawn_pilot.py`)

- robots.txt is read first, once. If it disallows the addresses, nothing else is sent.
  The pause between requests is the longer of `withdrawnCheck.pauseSeconds` (15) and the
  site's Crawl-delay.
- One HEAD request per file, so no file body is downloaded. If the site refuses HEAD
  (405 or 501), the stage switches to GET for the first byte only (a Range request).
- One request at a time. No parallel connections. Redirects are recorded, not followed.
- The User-Agent comes from `userAgent` in `config.local.yaml` and must identify the
  operator; the stage refuses to run without it.
- Stop conditions: any 403 or 429, or three requests in a row with no response. The
  stage stops and reports; it does not retry harder.
- Nothing is sent beyond these status requests, and no file is downloaded again.
  Replacing a changed file with the current version is a separate decision for Mark.

## The age gate and the cookie: a decision for Mark

Because of the gate, a status request without a cookie will probably be redirected
whether or not the file exists, which teaches nothing. The pilot tests this first: its
first five requests are two files this copy holds, two numbers it lacks, and one of the
set 08 HTML files. If no cookie is configured and all five are redirected to age
verification, the stage keeps those five results and stops.

Using a cookie is then Mark's decision. If he decides to, he sets `cookieFile` in
`config.local.yaml` to a cookie file exported from his own browser after passing the
gate himself. The stage reads that file at run time, never writes to it, never copies it,
and reports only how many cookies it holds. The file stays outside the repository. The
March cookie file has most likely expired.

## What "still public" means

| publicStatus | Response |
|---|---|
| public | found as a PDF, and the reported size equals `sizeBytes` in layer 0 |
| changed | found as a PDF, but the reported size differs, which suggests the file was re-redacted or replaced |
| absent | 404 or 410 |
| gated | redirected to age verification; nothing learned |
| unknown | anything else: an error, another redirect, a missing size. Rechecked later; never treated as public |

Limit: equal size does not prove equal content. A file replaced by one of the same size
would read as public. Only a download and hash would settle that, and that is outside
this check.

## How results are stored (agreed 2026-12-17)

Results are a separate table, not an edit to `files`:

- Table `publicStatus`, layer 0, one row per file per check (`schemas/publicStatus.yaml`;
  version 0 is the pilot's schema). Key: `dataSet`, `fileId`, `checkedOn`. Each full check
  is added beside the old ones, so the history of what was public when is kept.
- `files.publicStatus` and `files.publicStatusCheckedOn` stay null in `files` version 1.
  Tier exports join on the newest check and drop every file that is not `public`.

## Rate and duration: the main open problem

At one status request per file, the crawl delay decides everything:

| Pause between requests | Requests per day | Days for 1,380,868 files |
|---|---|---|
| 15 seconds (the delay in the March download notes) | 5,760 | 240 |
| 10 seconds (robots.txt on 2026-12-17) | 8,640 | 160 |

A check that takes 160 days cannot be repeated before each release. Listing pages were
the first alternative considered; robots.txt rules them out (see "Pilot results"). What
remains:

1. The sitemap, if it lists the Epstein PDFs. Not yet known.
2. Per-file status requests with a cookie, for a subset only (the files headed to a
   release tier), or for everything once over several months.
3. DOJ's bulk downloads as a second source.

## Resuming

The check runs as a stage under the stage runner: files are grouped into parts of five,
each part is written atomically, and a stopped run continues from the parts already
complete. An interrupted run loses at most five responses.

## Pilot results (2026-12-17)

Sources: `reports/withdrawn-pilot.md`, `reports/listing-probe.md`, and two requests made
from the assistant's side with Mark's approval (robots.txt and the sitemap index, both
read as summaries, not verbatim).

1. Status requests without a cookie teach nothing. All five probes (two files this copy
   holds, two numbers it lacks, one of the set 08 HTML files) were answered `302` to the
   age-verification page. The gate answers before the site checks whether a file exists.
   The other 95 planned requests were not sent.
2. The site accepts HEAD (it answered 302, not 405) in about 0.15 seconds. Whether it
   reports a file size is not yet known, because no request got past the gate.
3. No 403 or 429 was seen at 15 seconds between requests.
4. robots.txt today: Crawl-delay 10 seconds for general clients (the March notes say 15).
   It disallows addresses with a `page=` query, with exceptions for API and sitemap
   addresses. The `/epstein/files/` addresses are not disallowed.
5. Listing pages cannot enumerate a set: every page after the first needs `?page=`, which
   robots.txt disallows. The listing probe respected that and requested no listing page.
6. The site publishes a sitemap index with 172 child sitemaps
   (`sitemap.xml?page=1` to `172`), all dated 2026-12-14. The index does not say what the
   children hold. Mark read the first child in a browser on 2026-12-17 and found no
   Epstein address, PDF, or EFTA number in it. One child of 172 is not proof, but it
   fits the expectation that the sitemap lists web pages, not attached files.

Still open, each needing a request that passes the gate: which copy of EFTA00048963
matches the live size; whether real PDFs exist at the 8 HTML numbers; whether sizes are
reported.

## Recommended rate

One request at a time, 10 seconds apart (the site's stated Crawl-delay), stopping at once
on any 403 or 429. At that rate a request per file takes about 160 days for 1,380,868
files, so a full per-file check cannot be repeated before each release.

## Next decisions (Mark)

1. Whether to look inside the sitemap for the Epstein files. If they are listed, a few
   hundred requests would give "listed or not" for every file, possibly with dates.
2. Whether to use a cookie for per-file requests, and for which files: the 95 remaining
   pilot files; the files headed to a release tier; or all of them, once, over months.
3. Whether DOJ's bulk downloads can serve as a second source for what is published.
