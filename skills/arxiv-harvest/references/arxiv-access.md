# arXiv access: what works, what does not

Checked against arXiv's own documentation on 2026-12-03. Re-check before relying on limits.

## Routes

| Route | Good for | Limits |
|---|---|---|
| Search API `https://export.arxiv.org/api/query` | A category over a date window. This is what `harvest.py` uses. | 2,000 results per request, 30,000 per query, 3 s between requests |
| OAI-PMH `https://oaipmh.arxiv.org/oai` | Mirroring a whole category or all of arXiv, then updating nightly | Cannot select by submission date; datestamps are for incremental updates |
| RSS / listing pages (`/list/cs.AI/recent`) | A quick look at the last few days | About five announcement days only; HTML, not meant for harvesting |
| Public metadata snapshot (Kaggle "arXiv Dataset") | One-off backfill of many years with no API calls | A large download; refreshed periodically, so the last weeks are missing |

## Search API details

- Date filter: `submittedDate:[YYYYMMDDTTTT TO YYYYMMDDTTTT]`, times in GMT to the minute.
- Combine with a category: `cat:cs.AI AND submittedDate:[202611010000 TO 202611012359]`.
- Sort with `sortBy=submittedDate&sortOrder=ascending` so paging is stable.
- `<published>` is the date version 1 was submitted; `<updated>` is the date of the version
  returned. Count papers by `published`.
- Errors come back as a normal Atom feed with a single entry whose id contains `api/errors`.
- Results for a query change at most once a day, so there is no reason to refetch a past window.
- Known quirk: a page can come back empty although more results exist, mostly at large `start`
  offsets. `harvest.py` retries these and keeps result sets small by querying one day at a time.

## OAI-PMH details

- Sets select a category (`cs:cs:AI`), an archive (`physics:hep-th`) or a group (`physics`).
- Formats: `arXiv` (latest version, authors split out, categories, licence) and `arXivRaw`
  (includes version history, so the version 1 date is available).
- Use it when Scout grows beyond a couple of categories: harvest each set once, filter by the
  version 1 date locally, then update nightly with `from=<last datestamp>`.
- Resumption tokens expire daily, so a full harvest has to finish within a day.

## Terms that affect Scout

- No more than one request every three seconds, on a single connection, across all machines the
  team controls. Ask arXiv support if a higher rate is needed.
- Descriptive metadata (title, abstract, authors, categories, dates) is CC0 and may be reused.
- Do not store or serve PDFs or source files. Link to the abstract page.
- Do not present Scout as endorsed by arXiv.

## Things arXiv metadata does not have

- Citations, and (almost always) affiliations. Features such as "which institutions are driving
  this area" need a second source such as OpenAlex or Semantic Scholar, matched by arXiv ID or DOI.
- A stable topic taxonomy below the category level. That is what `trend-detect` builds.

## Sources

- https://info.arxiv.org/help/api/user-manual.html
- https://info.arxiv.org/help/api/tou.html
- https://info.arxiv.org/help/oa/index.html
