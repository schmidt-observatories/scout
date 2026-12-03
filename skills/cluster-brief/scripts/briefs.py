#!/usr/bin/env python3
"""Prepare reading packets for cluster briefs, then validate and merge the written briefs.

    # 1. One markdown packet per cluster worth briefing, plus a skeleton briefs file
    python skills/cluster-brief/scripts/briefs.py packet

    # 2. (Claude or a person fills in data/briefs.json)

    # 3. Check the briefs against the data, then merge them into clusters.json
    python skills/cluster-brief/scripts/briefs.py merge --check
    python skills/cluster-brief/scripts/briefs.py merge

Standard library only. Run from the repo root.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

HYPE = ["revolutionary", "groundbreaking", "game-changing", "game changer", "unprecedented",
        "breakthrough", "paradigm shift", "explosive", "skyrocket", "exploding", "transformative"]
ID_PATTERN = re.compile(r"\b(?:\d{4}\.\d{4,5}|demo-(?:now|then)-\d{5})\b")
NUMBER_PATTERN = re.compile(r"(?<![\w.-])\d[\d,]*(?:\.\d+)?")
CONFIDENCE = {"high", "medium", "low"}
EMPTY_BRIEF = {"label": "", "brief": "", "example_ids": [], "coherent": True,
               "confidence": "", "caveats": "", "relevance": []}


def read_jsonl(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as fh:
        return [json.loads(line) for line in fh if line.strip()]


def load_papers(paths: list[str]) -> dict[str, dict]:
    papers = {}
    for p in paths:
        if Path(p).exists():
            for rec in read_jsonl(Path(p)):
                papers.setdefault(rec["arxiv_id"], rec)
    return papers


def members_by_cluster(assignments_path: str) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {}
    for row in read_jsonl(Path(assignments_path)):
        out.setdefault(row["cluster_id"], []).append(row)
    for rows in out.values():
        rows.sort(key=lambda r: r["distance"])
    return out


def pct(share: float) -> str:
    return f"{share * 100:.1f}%"


def allowed_numbers(cluster: dict, windows: dict) -> dict[str, str]:
    """The only figures a brief may quote, already formatted."""
    return {
        "papers in the current window": str(cluster["n_now"]),
        "papers a year ago": str(cluster["n_then"]),
        "share of the current window": pct(cluster["share_now"]),
        "share a year ago": pct(cluster["share_then"]),
        "share growth": f"{cluster['growth']:.1f}x",
        "share growth, 95% range": f"{cluster['growth_low']:.1f}x to {cluster['growth_high']:.1f}x",
        "all papers in the current window": str(windows["now"]["n_papers"]),
        "all papers a year ago": str(windows["then"]["n_papers"]),
    }


def paper_block(rec: dict) -> str:
    cats = ", ".join(rec.get("categories") or [])
    return (f"### {rec['arxiv_id']} | {rec.get('title', '')}\n"
            f"submitted {(rec.get('published') or '')[:10]} | primary {rec.get('primary_category')} | {cats}\n\n"
            f"{rec.get('abstract', '')}\n")


def cmd_packet(args) -> int:
    data = json.loads(Path(args.clusters).read_text(encoding="utf-8"))
    papers = load_papers(args.papers)
    members = members_by_cluster(args.assignments)
    statuses = {s.strip() for s in args.statuses.split(",") if s.strip()}
    if args.ids:
        wanted = {i.strip() for i in args.ids.split(",")}
        chosen = [c for c in data["clusters"] if c["id"] in wanted]
    else:
        chosen = [c for c in data["clusters"] if c["status"] in statuses][: args.top]
    if not chosen:
        print("No clusters matched. Check --statuses or --ids.", file=sys.stderr)
        return 1

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    w = data["windows"]
    for c in chosen:
        rows = members.get(c["id"], [])
        now_ids = [r["arxiv_id"] for r in rows if r["window"] == "now"]
        then_ids = [r["arxiv_id"] for r in rows if r["window"] == "then"]
        lines = [
            f"# Packet for cluster {c['id']}",
            "",
            "SYNTHETIC DEMO DATA: these are not real papers.\n" if data.get("synthetic") else "",
            f"Status: **{c['status']}** (rank {c['rank']} of {len(data['clusters'])})",
            f"Current window: {w['now']['start']} to {w['now']['end']}. "
            f"Comparison window: {w['then']['start']} to {w['then']['end']}.",
            f"Keywords (machine-generated, for orientation): {', '.join(c['keywords'])}",
            "",
            "## Numbers you may quote (use these exact figures, nothing else)",
            "",
        ]
        lines += [f"- {name}: {value}" for name, value in allowed_numbers(c, w).items()]
        lines += ["", f"## Papers NOW: the {min(args.now_abstracts, len(now_ids))} most central of {len(now_ids)}", ""]
        lines += [paper_block(papers[i]) for i in now_ids[: args.now_abstracts] if i in papers]
        lines += [f"## Papers A YEAR AGO: the {min(args.then_abstracts, len(then_ids))} most central of {len(then_ids)}", ""]
        lines += [paper_block(papers[i]) for i in then_ids[: args.then_abstracts] if i in papers]
        if not then_ids:
            lines.append("(none: this cluster had no papers a year ago)\n")
        (out_dir / f"{c['id']}.md").write_text("\n".join(lines), encoding="utf-8")

    briefs_path = Path(args.briefs)
    briefs = json.loads(briefs_path.read_text(encoding="utf-8")) if briefs_path.exists() else {}
    for c in chosen:
        briefs.setdefault(c["id"], dict(EMPTY_BRIEF, example_ids=[], relevance=[]))
    briefs_path.parent.mkdir(parents=True, exist_ok=True)
    briefs_path.write_text(json.dumps(briefs, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Wrote {len(chosen)} packets to {out_dir}/ and a skeleton to {briefs_path}")
    print("Clusters to brief: " + ", ".join(c["id"] for c in chosen))
    return 0


def numbers_in(text: str) -> set[str]:
    return {m.group(0).replace(",", "").rstrip(".") for m in NUMBER_PATTERN.finditer(text)}


def validate(cid: str, b: dict, cluster: dict | None, member_ids: dict[str, str], windows: dict):
    errors, warnings = [], []
    if cluster is None:
        return [f"{cid}: no such cluster in clusters.json (clusters were probably recomputed; "
                f"IDs are not stable between runs)"], warnings
    coherent = b.get("coherent", True)
    label, brief = (b.get("label") or "").strip(), (b.get("brief") or "").strip()
    if not label:
        errors.append(f"{cid}: label is empty")
    if coherent and not brief:
        errors.append(f"{cid}: brief is empty (set coherent to false if this is not one research area)")
    if not coherent and not (b.get("caveats") or "").strip():
        errors.append(f"{cid}: coherent is false, so caveats must say why")
    if coherent and b.get("confidence") not in CONFIDENCE:
        errors.append(f"{cid}: confidence must be one of {sorted(CONFIDENCE)}")

    examples = b.get("example_ids") or []
    for ex in examples:
        if ex not in member_ids:
            errors.append(f"{cid}: example {ex} is not a paper in this cluster")
        elif member_ids[ex] != "now":
            warnings.append(f"{cid}: example {ex} is from a year ago; examples should be current papers")
    for mentioned in set(ID_PATTERN.findall(brief)):
        if mentioned not in member_ids:
            errors.append(f"{cid}: the brief mentions {mentioned}, which is not in this cluster")
    if coherent and not 3 <= len(examples) <= 5:
        warnings.append(f"{cid}: {len(examples)} examples; aim for 3 to 5")

    words = len(brief.split())
    if coherent and brief and not 60 <= words <= 150:
        warnings.append(f"{cid}: brief is {words} words; aim for 80 to 130")
    if len(label.split()) > 8 or label.endswith("."):
        warnings.append(f"{cid}: label should be a short noun phrase (at most 8 words, no full stop)")
    for word in HYPE:
        if word in brief.lower():
            warnings.append(f"{cid}: avoid hype wording: '{word}'")

    allowed = set()
    for value in allowed_numbers(cluster, windows).values():
        allowed |= numbers_in(value.replace("x", " ").replace("%", " "))
    allowed |= {"95"}
    for win in windows.values():
        allowed |= {str(win[k])[:4] for k in ("start", "end") if win.get(k)}
    stray = sorted(numbers_in(ID_PATTERN.sub(" ", brief)) - allowed)
    if stray:
        warnings.append(f"{cid}: numbers not found in the packet: {', '.join(stray)}. "
                        f"Quote only the packet's figures.")
    return errors, warnings


def cmd_merge(args) -> int:
    clusters_path = Path(args.clusters)
    data = json.loads(clusters_path.read_text(encoding="utf-8"))
    briefs = json.loads(Path(args.briefs).read_text(encoding="utf-8"))
    by_id = {c["id"]: c for c in data["clusters"]}
    members = members_by_cluster(args.assignments)
    papers = load_papers(args.papers)

    all_errors, all_warnings, merged, skipped = [], [], 0, []
    for cid, b in briefs.items():
        if not (b.get("label") or b.get("brief")):
            skipped.append(cid)          # skeleton entry nobody has written yet
            continue
        member_ids = {r["arxiv_id"]: r["window"] for r in members.get(cid, [])}
        errors, warnings = validate(cid, b, by_id.get(cid), member_ids, data["windows"])
        all_errors += errors
        all_warnings += warnings
        if errors or args.check:
            continue
        c = by_id[cid]
        c["label"] = b["label"].strip()
        c["brief"] = (b.get("brief") or "").strip() or None
        c["coherent"] = bool(b.get("coherent", True))
        c["confidence"] = b.get("confidence") or None
        c["caveats"] = (b.get("caveats") or "").strip() or None
        c["relevance"] = b.get("relevance") or []
        c["brief_examples"] = [
            {"arxiv_id": i, "title": papers.get(i, {}).get("title", ""),
             "url": papers.get(i, {}).get("abs_url") or f"https://arxiv.org/abs/{i}",
             "published": (papers.get(i, {}).get("published") or "")[:10],
             "primary_category": papers.get(i, {}).get("primary_category")}
            for i in b.get("example_ids") or []]
        merged += 1

    for w in all_warnings:
        print("warning:", w)
    for e in all_errors:
        print("ERROR:", e, file=sys.stderr)
    if skipped:
        print(f"Not yet written: {', '.join(skipped)}")
    if all_errors or (args.strict and all_warnings):
        print("Nothing was written. Fix the problems above and run again.", file=sys.stderr)
        return 1
    if args.check:
        print(f"Check passed with {len(all_warnings)} warning(s). Run without --check to merge.")
        return 0
    clusters_path.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
    print(f"Merged {merged} brief(s) into {clusters_path}")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="command", required=True)
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--clusters", default="data/clusters.json")
    common.add_argument("--assignments", default="data/assignments.jsonl")
    common.add_argument("--papers", nargs="+", default=["data/papers/now.jsonl", "data/papers/then.jsonl"])
    common.add_argument("--briefs", default="data/briefs.json")

    p = sub.add_parser("packet", parents=[common], help="write reading packets and a briefs skeleton")
    p.add_argument("--out-dir", default="data/packets")
    p.add_argument("--statuses", default="new,emerging,growing")
    p.add_argument("--top", type=int, default=15, help="at most this many clusters, best ranked first")
    p.add_argument("--ids", help="comma-separated cluster IDs to brief instead of using --statuses/--top")
    p.add_argument("--now-abstracts", type=int, default=12)
    p.add_argument("--then-abstracts", type=int, default=4)
    p.set_defaults(func=cmd_packet)

    m = sub.add_parser("merge", parents=[common], help="validate briefs and merge them into clusters.json")
    m.add_argument("--check", action="store_true", help="validate only, write nothing")
    m.add_argument("--strict", action="store_true", help="treat warnings as errors")
    m.set_defaults(func=cmd_merge)

    args = ap.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
