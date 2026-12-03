#!/usr/bin/env python3
"""Run the Scout pipeline end to end.

    python skills/scout-refresh/scripts/refresh.py prepare    # harvest, cluster, tag, build packets
    #   ... write the briefs with the cluster-brief skill ...
    python skills/scout-refresh/scripts/refresh.py publish    # validate briefs, write the site data
    python skills/scout-refresh/scripts/refresh.py status     # what exists, and what is next

Settings come from scout.config.json in the repo root if present, otherwise from
skills/scout-refresh/assets/config.example.json. Run from the repo root.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import shutil
import subprocess
import sys
from pathlib import Path

SKILLS = Path(__file__).resolve().parents[2]
EXAMPLE_CONFIG = SKILLS / "scout-refresh" / "assets" / "config.example.json"
HARVEST = SKILLS / "arxiv-harvest" / "scripts" / "harvest.py"
TRENDS = SKILLS / "trend-detect" / "scripts" / "detect_trends.py"
TAGGER = SKILLS / "science-domain-tagger" / "scripts" / "tag_papers.py"
TAXONOMY = SKILLS / "science-domain-tagger" / "assets" / "taxonomy.json"
BRIEFS = SKILLS / "cluster-brief" / "scripts" / "briefs.py"
DEMO = SKILLS / "scout-refresh" / "scripts" / "make_demo_data.py"


def load_config(path: str | None) -> dict:
    config = json.loads(EXAMPLE_CONFIG.read_text(encoding="utf-8"))
    chosen = Path(path) if path else Path("scout.config.json")
    if chosen.exists():
        config.update(json.loads(chosen.read_text(encoding="utf-8")))
        print(f"Using settings from {chosen}")
    elif path:
        sys.exit(f"Config file not found: {path}")
    else:
        print(f"No scout.config.json found; using defaults from {EXAMPLE_CONFIG}")
    return {k: v for k, v in config.items() if not k.startswith("_")}


def paths(config: dict) -> dict:
    data = Path(config["data_dir"])
    return {"data": data, "now": data / "papers" / "now.jsonl", "then": data / "papers" / "then.jsonl",
            "clusters": data / "clusters.json", "assignments": data / "assignments.jsonl",
            "tags": data / "tags.jsonl", "matrix": data / "domain_matrix.json",
            "packets": data / "packets", "briefs": data / "briefs.json",
            "raw": data / "raw", "cache": data / "cache", "site": Path(config["site_data"])}


def run(step: str, cmd: list) -> None:
    print(f"\n== {step} ==")
    result = subprocess.run([sys.executable, *map(str, cmd)])
    if result.returncode != 0:
        sys.exit(f"Step failed: {step}. Fix the problem above and run the command again; "
                 f"finished steps are cached or quick to repeat.")


def window_dates(config: dict) -> tuple[dt.date, dt.date]:
    if config.get("end_date"):
        end = dt.date.fromisoformat(config["end_date"])
    else:
        # Recent submissions are not searchable until announced, so stay a few days back.
        end = dt.datetime.now(dt.timezone.utc).date() - dt.timedelta(days=config["lag_days"])
    return end - dt.timedelta(days=config["window_days"] - 1), end


def cmd_prepare(args) -> int:
    config = load_config(args.config)
    p = paths(config)
    start, end = window_dates(config)
    print(f"Current window: {start} to {end} ({config['window_days']} days); "
          f"comparison window is {config['shift_days']} days earlier.")

    if args.demo:
        run("Generate SYNTHETIC demo papers (not real data)",
            [DEMO, "--out-dir", p["now"].parent, "--end", end, "--days", config["window_days"],
             "--shift-days", config["shift_days"]])
    elif args.skip_harvest:
        if not (p["now"].exists() and p["then"].exists()):
            sys.exit("--skip-harvest was given but the paper files do not exist yet.")
        print("Skipping the harvest; using the existing paper files.")
    else:
        if not config.get("contact"):
            print("NOTE: no 'contact' e-mail in the config. Add one so arXiv can reach the team.")
        for label, shift in (("now", 0), ("then", config["shift_days"])):
            cmd = [HARVEST, "--start", start, "--end", end, "--shift-days", shift,
                   "--out", p[label], "--raw-dir", p["raw"]]
            for cat in config["categories"]:
                cmd += ["--category", cat]
            if config.get("contact"):
                cmd += ["--contact", config["contact"]]
            run(f"Harvest the '{label}' window", cmd)

    cmd = [TRENDS, "--now", p["now"], "--then", p["then"], "--out", p["clusters"],
           "--assignments", p["assignments"], "--cache-dir", p["cache"],
           "--embedder", config["embedder"], "--k", config["k"], "--min-now", config["min_now"],
           "--emerging-low", config["emerging_low"], "--seed", config["seed"]]
    if config.get("primary_only"):
        cmd += ["--primary", config["primary_only"]]
    run("Detect trends", cmd)

    run("Tag science domains and methods",
        [TAGGER, "--papers", p["now"], p["then"], "--out", p["tags"], "--matrix", p["matrix"],
         "--assignments", p["assignments"]])

    # Clusters were recomputed, so their IDs changed and old briefs no longer apply.
    if p["briefs"].exists() and not args.keep_briefs:
        stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
        archived = p["briefs"].with_name(f"briefs.{stamp}.json")
        shutil.move(p["briefs"], archived)
        print(f"\nArchived the previous briefs to {archived} (cluster IDs change whenever the data or settings change).")
    if p["packets"].exists():
        shutil.rmtree(p["packets"])
    run("Build brief packets",
        [BRIEFS, "packet", "--clusters", p["clusters"], "--assignments", p["assignments"],
         "--papers", p["now"], p["then"], "--briefs", p["briefs"], "--out-dir", p["packets"],
         "--statuses", config["brief_statuses"], "--top", config["brief_top"]])

    print(f"\nPrepared. Next: write the briefs for the packets in {p['packets']}/ "
          f"(cluster-brief skill), then run: python skills/scout-refresh/scripts/refresh.py publish")
    return 0


def priority_for(cluster: dict, rules: dict) -> str:
    if cluster.get("coherent") is False:
        return "low"
    if cluster["status"] in rules.get("high", []):
        return "high"
    if cluster["status"] in rules.get("medium", []):
        return "medium"
    return "low"


def cmd_publish(args) -> int:
    config = load_config(args.config)
    p = paths(config)
    for needed in ("clusters", "matrix"):
        if not p[needed].exists():
            sys.exit(f"{p[needed]} is missing. Run 'prepare' first.")

    if p["briefs"].exists():
        run("Validate and merge briefs",
            [BRIEFS, "merge", "--clusters", p["clusters"], "--assignments", p["assignments"],
             "--papers", p["now"], p["then"], "--briefs", p["briefs"]])
    else:
        print("No briefs file found; publishing clusters without labels or briefs.")

    data = json.loads(p["clusters"].read_text(encoding="utf-8"))
    matrix = json.loads(p["matrix"].read_text(encoding="utf-8"))
    taxonomy = json.loads(TAXONOMY.read_text(encoding="utf-8"))
    cluster_domains = matrix.pop("cluster_domains", {})
    for c in data["clusters"]:
        c["domains"] = cluster_domains.get(c["id"], [])
        c["priority"] = priority_for(c, config["priority"])

    site = {
        "schema_version": 1,
        "generated_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "synthetic": bool(data.get("synthetic") or matrix.get("synthetic")),
        "source": "arXiv metadata (CC0). Scout is not affiliated with or endorsed by arXiv.",
        "categories": config["categories"],
        "windows": data["windows"],
        "params": data["params"],
        "status_counts": data["status_counts"],
        "clusters": data["clusters"],
        "rising_terms": data.get("rising_terms", []),
        "domain_matrix": matrix,
        "domain_names": {d["id"]: d["name"] for d in taxonomy["domains"]},
        "method_names": {m["id"]: m["name"] for m in taxonomy["methods"]},
    }

    out = p["site"]
    previous_labels = set()
    if out.exists():
        try:
            prev = json.loads(out.read_text(encoding="utf-8"))
            previous_labels = {c.get("label") for c in prev.get("clusters", [])
                               if c.get("priority") == "high" and c.get("label")}
        except json.JSONDecodeError:
            pass
        shutil.copy(out, out.with_name(out.stem + ".prev.json"))
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(site, indent=1, ensure_ascii=False), encoding="utf-8")

    high = [c for c in site["clusters"] if c["priority"] == "high"]
    unbriefed = [c["id"] for c in high if not c.get("brief")]
    print(f"\nPublished {out}: {len(site['clusters'])} clusters, {len(high)} high priority.")
    if site["synthetic"]:
        print("THIS IS SYNTHETIC DEMO DATA. The site must show that clearly.")
    for c in high:
        is_new = bool(previous_labels) and c.get("label") and c["label"] not in previous_labels
        marker = "  [new since last publish]" if is_new else ""
        print(f"  {c['id']} {c['status']:<9} x{c['growth']:.1f} (low x{c['growth_low']:.1f})  "
              f"{c.get('label') or '(no label yet): ' + ', '.join(c['keywords'][:3])}{marker}")
    if unbriefed:
        print(f"High-priority clusters still without a brief: {', '.join(unbriefed)}")
    return 0


def cmd_status(args) -> int:
    config = load_config(args.config)
    p = paths(config)
    for name in ("now", "then", "clusters", "tags", "matrix", "briefs", "site"):
        f = p[name]
        if f.exists():
            when = dt.datetime.fromtimestamp(f.stat().st_mtime).strftime("%Y-%m-%d %H:%M")
            print(f"  [x] {name:<9} {f}  (updated {when})")
        else:
            print(f"  [ ] {name:<9} {f}")
    if p["briefs"].exists():
        briefs = json.loads(p["briefs"].read_text(encoding="utf-8"))
        todo = [cid for cid, b in briefs.items() if not (b.get("label") or b.get("brief"))]
        print(f"Briefs written: {len(briefs) - len(todo)} of {len(briefs)}"
              + (f"; still to write: {', '.join(todo)}" if todo else ""))
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", help="path to a config JSON (default: scout.config.json if it exists)")
    sub = ap.add_subparsers(dest="command", required=True)
    prep = sub.add_parser("prepare", help="harvest, detect trends, tag domains, build brief packets")
    prep.add_argument("--demo", action="store_true", help="use SYNTHETIC papers instead of harvesting arXiv")
    prep.add_argument("--skip-harvest", action="store_true", help="reuse the existing paper files")
    prep.add_argument("--keep-briefs", action="store_true",
                      help="do not archive the existing briefs file (only safe if clusters did not change)")
    prep.set_defaults(func=cmd_prepare)
    sub.add_parser("publish", help="merge briefs and write the site data file").set_defaults(func=cmd_publish)
    sub.add_parser("status", help="show which pipeline outputs exist").set_defaults(func=cmd_status)
    args = ap.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
