#!/usr/bin/env python3
"""Tag each paper with science domains and AI method families, then count how each
method-by-domain combination has changed year over year.

    python skills/science-domain-tagger/scripts/tag_papers.py \
        --papers data/papers/now.jsonl data/papers/then.jsonl \
        --out data/tags.jsonl --matrix data/domain_matrix.json

Rules only (arXiv categories plus keyword matching): fast, free, and transparent, but
approximate. The SKILL.md explains how to check precision and when to escalate.
Standard library only. Run from the repo root.
"""
from __future__ import annotations

import argparse
import collections
import fnmatch
import json
import math
import random
import re
import sys
from pathlib import Path

DEFAULT_TAXONOMY = Path(__file__).resolve().parent.parent / "assets" / "taxonomy.json"


def keyword_regex(keyword: str) -> re.Pattern:
    """Whole-word, case-insensitive match. Trailing * matches any ending; spaces match hyphens."""
    stem = keyword.strip().lower()
    prefix = stem.endswith("*")
    parts = [re.escape(p) for p in re.split(r"[\s-]+", stem.rstrip("*")) if p]
    body = r"[\s-]+".join(parts) + (r"\w*" if prefix else "")
    return re.compile(r"(?<![\w-])" + body + r"(?![\w])", re.IGNORECASE)


def compile_taxonomy(path: Path) -> dict:
    tax = json.loads(path.read_text(encoding="utf-8"))
    for group in ("domains", "methods"):
        for item in tax[group]:
            item["_patterns"] = [(k, keyword_regex(k)) for k in item.get("keywords", [])]
    return tax


def hits(patterns, text: str) -> list[str]:
    return [k for k, rx in patterns if rx.search(text)]


def tag_paper(rec: dict, tax: dict) -> dict:
    title, abstract = rec.get("title", ""), rec.get("abstract", "")
    cats = rec.get("categories") or []
    domains, evidence = [], {}
    for d in tax["domains"]:
        cat_hit = next((c for c in cats for pat in d.get("categories", []) if fnmatch.fnmatch(c, pat)), None)
        if cat_hit:
            domains.append(d["id"])
            evidence[d["id"]] = f"category:{cat_hit}"
            continue
        # Keywords are noisier than categories, so ask for one hit in the title
        # or two different keywords in the abstract.
        in_title, in_abstract = hits(d["_patterns"], title), hits(d["_patterns"], abstract)
        if in_title or len(in_abstract) >= 2:
            domains.append(d["id"])
            evidence[d["id"]] = "keywords:" + ",".join((in_title + in_abstract)[:4])
    methods = [m["id"] for m in tax["methods"] if hits(m["_patterns"], f"{title}. {abstract}")]
    return {"arxiv_id": rec["arxiv_id"], "window": rec.get("window"),
            "domains": domains, "domain_evidence": evidence, "methods": methods}


def share_growth(n_now: int, N_now: int, n_then: int, N_then: int, z: float = 1.96) -> dict:
    """Same formula as trend-detect: ratio of shares with a 95% interval."""
    a, b, A, B = n_now + 0.5, n_then + 0.5, N_now + 0.5, N_then + 0.5
    ratio = (a / A) / (b / B)
    se = math.sqrt(max(1e-12, 1 / a - 1 / A + 1 / b - 1 / B))
    return {"growth": round(ratio, 3),
            "growth_low": round(math.exp(math.log(ratio) - z * se), 3),
            "growth_high": round(math.exp(math.log(ratio) + z * se), 3)}


def stat_row(n_now, n_then, N_now, N_then) -> dict:
    # With no papers in either window there is nothing to compare, so report no growth.
    growth = (share_growth(n_now, N_now, n_then, N_then) if n_now + n_then
              else {"growth": None, "growth_low": None, "growth_high": None})
    return {"n_now": n_now, "n_then": n_then,
            "share_now": round(n_now / N_now, 5) if N_now else 0,
            "share_then": round(n_then / N_then, 5) if N_then else 0,
            **growth}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--papers", nargs="+", default=["data/papers/now.jsonl", "data/papers/then.jsonl"])
    ap.add_argument("--taxonomy", default=str(DEFAULT_TAXONOMY))
    ap.add_argument("--out", default="data/tags.jsonl")
    ap.add_argument("--matrix", default="data/domain_matrix.json")
    ap.add_argument("--assignments", default="data/assignments.jsonl",
                    help="if present, also report each cluster's domain mix")
    ap.add_argument("--review-sample", type=int, default=0,
                    help="write this many tagged and untagged papers to a review file for a precision check")
    ap.add_argument("--review-out", default="data/tag_review.md")
    ap.add_argument("--seed", type=int, default=0)
    args = ap.parse_args(argv)

    tax = compile_taxonomy(Path(args.taxonomy))
    papers: dict[str, dict] = {}
    for path in args.papers:
        with open(path, encoding="utf-8") as fh:
            for line in fh:
                if line.strip():
                    rec = json.loads(line)
                    papers.setdefault(rec["arxiv_id"], rec)
    tags = {pid: tag_paper(rec, tax) for pid, rec in papers.items()}

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8") as fh:
        for t in tags.values():
            fh.write(json.dumps(t) + "\n")

    N = collections.Counter(t["window"] for t in tags.values())
    N_now, N_then = N.get("now", 0), N.get("then", 0)
    if not N_now or not N_then:
        sys.exit("Need papers labelled window=now and window=then. Check the --papers files.")
    dom, meth, cell, science = (collections.Counter() for _ in range(4))
    for t in tags.values():
        w = t["window"]
        if t["domains"]:
            science[w] += 1
        for d in t["domains"]:
            dom[d, w] += 1
            for m in t["methods"]:
                cell[m, d, w] += 1
        for m in t["methods"]:
            meth[m, w] += 1

    matrix = {
        "schema_version": 1,
        "note": "Rule-based tags (arXiv categories and keywords). Approximate; see the skill's QA step.",
        "synthetic": any(p.get("synthetic") for p in papers.values()),
        "totals": {"n_now": N_now, "n_then": N_then,
                   "any_science_domain": stat_row(science["now"], science["then"], N_now, N_then)},
        "domains": [{"id": d["id"], "name": d["name"],
                     **stat_row(dom[d["id"], "now"], dom[d["id"], "then"], N_now, N_then)}
                    for d in tax["domains"]],
        "methods": [{"id": m["id"], "name": m["name"],
                     **stat_row(meth[m["id"], "now"], meth[m["id"], "then"], N_now, N_then)}
                    for m in tax["methods"]],
        "cells": [{"method": m["id"], "domain": d["id"],
                   **stat_row(cell[m["id"], d["id"], "now"], cell[m["id"], d["id"], "then"], N_now, N_then)}
                  for m in tax["methods"] for d in tax["domains"]
                  if cell[m["id"], d["id"], "now"] + cell[m["id"], d["id"], "then"] > 0],
    }

    if Path(args.assignments).exists():
        per_cluster: dict[str, collections.Counter] = {}
        size = collections.Counter()
        with open(args.assignments, encoding="utf-8") as fh:
            for line in fh:
                row = json.loads(line)
                if row["window"] != "now" or row["arxiv_id"] not in tags:
                    continue
                size[row["cluster_id"]] += 1
                per_cluster.setdefault(row["cluster_id"], collections.Counter()).update(tags[row["arxiv_id"]]["domains"])
        matrix["cluster_domains"] = {
            cid: [{"domain": d, "n_now": n, "frac_now": round(n / size[cid], 3)}
                  for d, n in counts.most_common(3) if n / size[cid] >= 0.15]
            for cid, counts in sorted(per_cluster.items())}

    Path(args.matrix).write_text(json.dumps(matrix, indent=1), encoding="utf-8")

    if args.review_sample:
        rng = random.Random(args.seed)
        tagged = [t for t in tags.values() if t["domains"]]
        untagged = [t for t in tags.values() if not t["domains"]]
        lines = ["# Tag review sample", "",
                 "For each paper, decide whether the domain tags are right. Count wrong tags among the",
                 "tagged papers (precision) and missed science papers among the untagged ones (recall).", ""]
        for title, group in (("Tagged", tagged), ("Untagged", untagged)):
            lines += [f"## {title}", ""]
            for t in rng.sample(group, min(args.review_sample, len(group))):
                rec = papers[t["arxiv_id"]]
                lines += [f"### {t['arxiv_id']} | {rec.get('title', '')}",
                          f"categories: {', '.join(rec.get('categories') or [])}",
                          f"domains: {t['domains'] or 'none'} | evidence: {t['domain_evidence'] or 'none'} | methods: {t['methods'] or 'none'}",
                          "", (rec.get("abstract") or "")[:600], ""]
        Path(args.review_out).write_text("\n".join(lines), encoding="utf-8")
        print(f"Wrote a review sample to {args.review_out}")

    sci = matrix["totals"]["any_science_domain"]
    print(f"Tagged {len(tags)} papers -> {out}; matrix -> {args.matrix}")
    print(f"Papers with a science domain: now {sci['n_now']} ({sci['share_now']:.1%}), "
          f"a year ago {sci['n_then']} ({sci['share_then']:.1%})")
    print("Domains by conservative share growth:")
    for d in sorted(matrix["domains"], key=lambda r: -(r["growth_low"] or 0)):
        growth = f"x{d['growth']:.2f} (low x{d['growth_low']:.2f})" if d["growth"] is not None else "no papers"
        print(f"  {d['name']:<44} now {d['n_now']:>5}  then {d['n_then']:>5}  {growth}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
