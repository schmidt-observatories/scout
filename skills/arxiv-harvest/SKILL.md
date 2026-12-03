---
name: arxiv-harvest
description: Fetch arXiv preprint metadata (titles, abstracts, authors, categories, dates) for a category and a submission-date window into a clean JSONL file, politely and resumably. Use this whenever Scout needs papers from arXiv - pulling the current window, pulling the same window a year ago, refreshing the data, backfilling a month, adding a new category such as cs.LG or astro-ph.IM, or debugging missing or duplicated papers. Use it instead of scraping arxiv.org listing pages or writing a new fetcher.
---

# arXiv harvest

Produces one JSONL file of papers per window. Everything downstream (trend detection, tagging,
briefs, the site) reads these files, so a clean, complete harvest matters more than a fast one.

Run commands from the repo root.

## Quick start

```bash
# Current window
python skills/arxiv-harvest/scripts/harvest.py --category cs.AI \
    --start 2026-11-01 --end 2026-11-30 \
    --out data/papers/now.jsonl --contact you@example.org

# Same window a year earlier
python skills/arxiv-harvest/scripts/harvest.py --category cs.AI \
    --start 2026-11-01 --end 2026-11-30 --shift-days 364 \
    --out data/papers/then.jsonl --contact you@example.org
```

The script prints a per-day count and writes `<out>.manifest.json` next to the data.

## Why it works the way it does

- **Search API, not the listing page.** `arxiv.org/list/cs.AI/recent` only covers about five
  announcement days, so it cannot give a year-ago window. The search API can filter by submission
  date. Details and alternatives are in `references/arxiv-access.md`.
- **Three seconds between requests, one connection.** That is arXiv's stated limit for its API.
  The script refuses a smaller `--delay`. Never run two harvests in parallel, and do not work
  around the limit from several machines: the limit applies to everything the team controls.
- **One query per day.** Paging deep into a large result set is where the API drops results, so
  the script slices the window by day and pages within each day.
- **Everything is cached.** Raw API pages go to `data/raw/`. Re-running a window is free and an
  interrupted run resumes where it stopped. Use `--from-cache` to rebuild the JSONL with no
  network at all, and `--refresh` only when the cache is known to be wrong.
- **Shift by 364 days, not 365.** 52 whole weeks keeps the two windows aligned on weekdays, and
  arXiv volume depends heavily on the day of the week.
- **Metadata only.** arXiv metadata is CC0, so it can be stored and shown. PDFs and source files
  must not be stored or served; link to `abs_url` instead.

## Choosing the window

- Leave a lag of at least two days before today. The newest submissions are not searchable until
  they are announced, so a window ending "today" comes back short.
- Dates are submission dates in UTC. `published` in the output is the date of version 1, so a
  paper is counted when it first appeared, however often it was revised later.
- `cat:cs.AI` is treated as matching cross-lists as well as primary papers, which is the right
  default for "AI applied to science": a biology paper cross-listed to cs.AI is exactly what Scout
  is looking for. Every record keeps `primary_category` and the full `categories` list, so
  `trend-detect` can restrict to primary-only later without re-harvesting.

## Check the result before moving on

1. Read the manifest. `n_papers` should be close to `api_total`; a large gap means missing pages,
   and re-running will retry them.
2. Look at `per_day`. Weekends are quiet. A weekday with zero papers is listed under
   `weekdays_with_no_papers` and usually means a failed slice, or an arXiv holiday.
3. Compare the two windows' totals. The category growing year over year is expected. One window
   being a small fraction of the other is not.
4. Open a few records and confirm titles and abstracts are whole, not truncated.

Report the two totals to the user. They are the denominators for every growth number Scout shows.

## Output record

One JSON object per line:

| Field | Meaning |
|---|---|
| `arxiv_id` | ID without version, e.g. `2611.01234` |
| `version` | latest version number at harvest time |
| `title`, `abstract` | whitespace-normalised text |
| `authors` | list of names (arXiv rarely gives affiliations, so none are kept) |
| `published` | ISO timestamp of version 1 |
| `updated` | ISO timestamp of the latest version |
| `primary_category`, `categories` | arXiv categories |
| `abs_url` | link to the abstract page |
| `doi`, `comment`, `journal_ref` | present when the authors supplied them |
| `window` | label, taken from the output file name unless `--window` is given |
| `harvest_categories` | the categories this harvest asked for |

## When something goes wrong

- **HTTP errors or timeouts:** the script retries with backoff. If it gives up, wait a few minutes
  and re-run; cached pages are kept.
- **403 or "CONNECT tunnel failed":** the machine cannot reach arXiv at all. Cloud sandboxes
  often block it. Run the harvest on a laptop or in CI and commit nothing from `data/raw/`.
- **Counts look wrong:** read `references/arxiv-access.md` for the bulk alternatives (OAI-PMH and
  the public metadata snapshot) and for known API quirks.

## Status

The parser and the cache/rebuild path are tested against a fixture (`tests/`). The live API path
has not been run yet, because the environment these skills were written in cannot reach arXiv.
The first real run should be a single day (`--start` equal to `--end`) to confirm everything.
On that run, also confirm that cross-listed papers come back: the manifest's `n_primary` should
be clearly smaller than `n_papers`. arXiv's manual does not spell out whether `cat:` covers
cross-lists, so check rather than assume.

NEEDS INPUT: a contact e-mail for the `--contact` User-Agent, and which categories to harvest
beyond cs.AI (see `skills/README.md`, open questions).
