#!/usr/bin/env python3
"""Harvest arXiv metadata for one or more categories over a submission-date window.

Standard library only. Follows arXiv's API terms: at most one request every
three seconds on a single connection. Every raw API page is cached on disk, so
re-running the same window costs no requests and an interrupted run resumes.

Example (run from the repo root):

    python skills/arxiv-harvest/scripts/harvest.py \
        --category cs.AI --start 2026-11-01 --end 2026-11-30 \
        --out data/papers/now.jsonl --contact you@example.org

    # Same window one year earlier, weekday-aligned (364 days = 52 weeks):
    python skills/arxiv-harvest/scripts/harvest.py \
        --category cs.AI --start 2026-11-01 --end 2026-11-30 --shift-days 364 \
        --out data/papers/then.jsonl --contact you@example.org
"""
from __future__ import annotations

import argparse
import collections
import datetime as dt
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

API_URL = "https://export.arxiv.org/api/query"
MIN_DELAY = 3.0          # arXiv terms of use: one request every three seconds
MAX_PAGE_SIZE = 2000     # arXiv API hard limit per request
NS = {
    "atom": "http://www.w3.org/2005/Atom",
    "arxiv": "http://arxiv.org/schemas/atom",
    "opensearch": "http://a9.com/-/spec/opensearch/1.1/",
}
ID_RE = re.compile(r"abs/(?P<id>.+?)(?:v(?P<v>\d+))?$")
_last_request = 0.0


class HarvestError(RuntimeError):
    pass


def clean(text: str | None) -> str:
    """Collapse the hard line breaks arXiv keeps in titles and abstracts."""
    return re.sub(r"\s+", " ", text or "").strip()


def parse_feed(xml_bytes: bytes) -> tuple[int, list[dict]]:
    """Return (totalResults, records) for one Atom page from the arXiv API."""
    root = ET.fromstring(xml_bytes)
    total_el = root.find("opensearch:totalResults", NS)
    total = int(total_el.text) if total_el is not None and total_el.text else 0
    records = []
    for entry in root.findall("atom:entry", NS):
        raw_id = (entry.findtext("atom:id", default="", namespaces=NS) or "").strip()
        if "api/errors" in raw_id:
            raise HarvestError("arXiv API error: " + clean(entry.findtext("atom:summary", "", NS)))
        m = ID_RE.search(raw_id)
        if not m:
            continue
        primary_el = entry.find("arxiv:primary_category", NS)
        categories = [c.get("term") for c in entry.findall("atom:category", NS) if c.get("term")]
        arxiv_id = m.group("id")
        records.append({
            "arxiv_id": arxiv_id,
            "version": int(m.group("v") or 1),
            "title": clean(entry.findtext("atom:title", "", NS)),
            "abstract": clean(entry.findtext("atom:summary", "", NS)),
            "authors": [clean(a.findtext("atom:name", "", NS)) for a in entry.findall("atom:author", NS)],
            # <published> is the date of version 1; <updated> is the latest version.
            "published": (entry.findtext("atom:published", "", NS) or "").strip(),
            "updated": (entry.findtext("atom:updated", "", NS) or "").strip(),
            "primary_category": primary_el.get("term") if primary_el is not None else (categories[0] if categories else None),
            "categories": categories,
            "abs_url": f"https://arxiv.org/abs/{arxiv_id}",
            "doi": clean(entry.findtext("arxiv:doi", "", NS)) or None,
            "comment": clean(entry.findtext("arxiv:comment", "", NS)) or None,
            "journal_ref": clean(entry.findtext("arxiv:journal_ref", "", NS)) or None,
        })
    return total, records


def fetch(params: dict, delay: float, contact: str | None, max_retries: int) -> bytes:
    """GET one API page, throttled, with backoff on errors."""
    global _last_request
    url = API_URL + "?" + urllib.parse.urlencode(params)
    agent = "scout-harvest/0.1" + (f" (mailto:{contact})" if contact else "")
    last_error: Exception | None = None
    for attempt in range(max_retries + 1):
        wait = delay - (time.monotonic() - _last_request)
        if wait > 0:
            time.sleep(wait)
        try:
            req = urllib.request.Request(url, headers={"User-Agent": agent})
            with urllib.request.urlopen(req, timeout=90) as resp:
                body = resp.read()
            _last_request = time.monotonic()
            return body
        except (urllib.error.URLError, TimeoutError, ConnectionError) as exc:
            _last_request = time.monotonic()
            last_error = exc
            backoff = min(60.0, delay * 2 ** (attempt + 1))
            print(f"  request failed ({exc}); retrying in {backoff:.0f}s", file=sys.stderr)
            time.sleep(backoff)
    raise HarvestError(f"giving up after {max_retries + 1} attempts: {last_error}")


def get_page(query: str, start: int, page_size: int, cache_file: Path, args) -> tuple[int, list[dict]]:
    """Return one parsed page, from the cache when possible."""
    if cache_file.exists() and not args.refresh:
        try:
            total, records = parse_feed(cache_file.read_bytes())
            if records or total <= start:
                return total, records
        except (ET.ParseError, HarvestError):
            pass  # a damaged cache file is refetched below
    if args.from_cache:
        raise HarvestError(f"--from-cache was set but {cache_file} is missing or empty")
    params = {"search_query": query, "start": start, "max_results": page_size,
              "sortBy": "submittedDate", "sortOrder": "ascending"}
    for attempt in range(args.max_retries + 1):
        body = fetch(params, args.delay, args.contact, args.max_retries)
        try:
            total, records = parse_feed(body)
        except ET.ParseError as exc:
            print(f"  unparseable response ({exc}); retrying", file=sys.stderr)
            continue
        # The API sometimes returns an empty page although more results exist.
        if not records and total > start:
            print(f"  empty page at start={start} of {total}; retrying", file=sys.stderr)
            time.sleep(min(60.0, args.delay * 2 ** (attempt + 1)))
            continue
        cache_file.parent.mkdir(parents=True, exist_ok=True)
        cache_file.write_bytes(body)
        return total, records
    raise HarvestError(f"page start={start} stayed empty or unparseable for query: {query}")


def daterange(start: dt.date, end: dt.date, step: int):
    day = start
    while day <= end:
        yield day, min(day + dt.timedelta(days=step - 1), end)
        day += dt.timedelta(days=step)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--category", action="append", required=True,
                    help="arXiv category, e.g. cs.AI. Repeat to OR several together.")
    ap.add_argument("--start", help="first submission date, YYYY-MM-DD (UTC), inclusive")
    ap.add_argument("--end", required=True, help="last submission date, YYYY-MM-DD (UTC), inclusive")
    ap.add_argument("--days", type=int, help="window length in days ending at --end (instead of --start)")
    ap.add_argument("--shift-days", type=int, default=0,
                    help="move the whole window this many days into the past (364 = one year, weekday-aligned)")
    ap.add_argument("--out", required=True, help="output JSONL path, e.g. data/papers/now.jsonl")
    ap.add_argument("--window", help="label written into each record (default: the output file stem)")
    ap.add_argument("--raw-dir", default="data/raw", help="cache directory for raw API pages")
    ap.add_argument("--page-size", type=int, default=500)
    ap.add_argument("--slice-days", type=int, default=1,
                    help="days per query. Keep small: deep paging on big result sets is unreliable.")
    ap.add_argument("--delay", type=float, default=MIN_DELAY, help="seconds between requests (minimum 3)")
    ap.add_argument("--contact", help="contact e-mail sent in the User-Agent header")
    ap.add_argument("--max-retries", type=int, default=4)
    ap.add_argument("--refresh", action="store_true", help="ignore the cache and refetch")
    ap.add_argument("--from-cache", action="store_true", help="never touch the network; rebuild from cached pages")
    args = ap.parse_args(argv)

    if args.delay < MIN_DELAY:
        ap.error(f"--delay must be at least {MIN_DELAY} seconds (arXiv API terms of use)")
    if not 1 <= args.page_size <= MAX_PAGE_SIZE:
        ap.error(f"--page-size must be between 1 and {MAX_PAGE_SIZE}")
    end = dt.date.fromisoformat(args.end)
    if args.start:
        start = dt.date.fromisoformat(args.start)
    elif args.days:
        start = end - dt.timedelta(days=args.days - 1)
    else:
        ap.error("give --start or --days")
    start -= dt.timedelta(days=args.shift_days)
    end -= dt.timedelta(days=args.shift_days)
    if start > end:
        ap.error("window start is after its end")

    cats = sorted(set(args.category))
    cat_expr = " OR ".join(f"cat:{c}" for c in cats)
    if len(cats) > 1:
        cat_expr = f"({cat_expr})"
    cat_key = "+".join(cats)
    window = args.window or Path(args.out).stem
    out_path = Path(args.out)
    print(f"Harvesting {cat_key} submitted {start} to {end} (UTC) -> {out_path}")

    by_id: dict[str, dict] = {}
    expected = 0
    for s, e in daterange(start, end, args.slice_days):
        query = f"{cat_expr} AND submittedDate:[{s:%Y%m%d}0000 TO {e:%Y%m%d}2359]"
        offset, total = 0, None
        while total is None or offset < total:
            cache_file = Path(args.raw_dir) / cat_key / f"{s:%Y%m%d}_{e:%Y%m%d}_{offset:06d}_{args.page_size}.xml"
            total, records = get_page(query, offset, args.page_size, cache_file, args)
            for rec in records:
                by_id.setdefault(rec["arxiv_id"], rec)
            offset += args.page_size
        expected += total or 0
        print(f"  {s}{'' if s == e else ' to ' + str(e)}: {total} papers")

    papers = sorted(by_id.values(), key=lambda r: (r["published"], r["arxiv_id"]))
    for rec in papers:
        rec["window"] = window
        rec["harvest_categories"] = cats
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", encoding="utf-8") as fh:
        for rec in papers:
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")

    per_day = collections.Counter(r["published"][:10] for r in papers)
    quiet_weekdays = [str(d) for d, _ in daterange(start, end, 1)
                      if d.weekday() < 5 and per_day.get(str(d), 0) == 0]
    manifest = {
        "window": window,
        "categories": cats,
        "start": str(start),
        "end": str(end),
        "shift_days": args.shift_days,
        "n_papers": len(papers),
        "n_primary": sum(1 for r in papers if r["primary_category"] in cats),
        "api_total": expected,
        "per_day": dict(sorted(per_day.items())),
        "weekdays_with_no_papers": quiet_weekdays,
        "generated_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "source": "arXiv API (export.arxiv.org/api/query); metadata is CC0",
    }
    out_path.with_suffix(".manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    print(f"Wrote {len(papers)} papers ({manifest['n_primary']} with a harvested category as primary).")
    if expected != len(papers):
        print(f"WARNING: the API reported {expected} results but {len(papers)} unique papers were "
              f"collected. A small gap is normal (duplicates across slices); a large one means "
              f"missing pages. Re-run to retry.", file=sys.stderr)
    if quiet_weekdays:
        print(f"WARNING: no papers on these weekdays, check for gaps: {', '.join(quiet_weekdays)}",
              file=sys.stderr)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except HarvestError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
