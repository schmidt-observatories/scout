#!/usr/bin/env python3
"""Generate SYNTHETIC papers so the pipeline and the site can be built without arXiv access.

Nothing this script writes is a real paper. Every record carries "synthetic": true, a title
starting with "[SYNTHETIC]", an ID starting with "demo-", and a link to example.org. The flag is
carried through to clusters.json and the published site data so the page can show a banner.
Never mix these files with a real harvest, and never present them as findings.

    python skills/scout-refresh/scripts/make_demo_data.py --out-dir data/papers
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import random
from pathlib import Path

# name, primary category, cross-lists, papers a year ago, papers now, topic phrases
TOPICS = [
    ("lab-agents", "cs.AI", ["physics.chem-ph", "cond-mat.mtrl-sci"], 6, 70,
     ["autonomous laboratory", "LLM agents", "self-driving lab", "experiment planning",
      "robotic synthesis", "materials discovery", "closed-loop optimisation", "chemical synthesis",
      "tool-using agents", "catalyst screening"]),
    ("astro-foundation", "astro-ph.IM", ["cs.AI", "cs.LG"], 2, 28,
     ["foundation model", "time-domain survey", "light curves", "transient classification",
      "telescope alerts", "supernova", "galaxy spectra", "self-supervised pretraining",
      "astronomical survey", "anomaly detection"]),
    ("protein-diffusion", "q-bio.BM", ["cs.LG", "cs.AI"], 40, 85,
     ["protein design", "diffusion model", "protein structure", "binder design",
      "sequence generation", "enzyme engineering", "structure prediction", "antibody",
      "generative model", "protein folding"]),
    ("weather-operators", "physics.ao-ph", ["cs.LG", "cs.AI"], 30, 75,
     ["neural operator", "weather forecasting", "climate emulation", "global forecast",
      "precipitation", "data assimilation", "earth system model", "extreme events",
      "surrogate model", "ocean dynamics"]),
    ("auto-formalisation", "cs.AI", ["cs.LO", "math.HO"], 12, 48,
     ["theorem proving", "autoformalization", "Lean proofs", "formal verification",
      "proof search", "mathematical conjecture", "large language model", "proof assistant",
      "formal proof", "olympiad problems"]),
    ("llm-benchmarks", "cs.AI", ["cs.CL"], 150, 180,
     ["large language model", "reasoning benchmark", "evaluation suite", "chain of thought",
      "prompting strategy", "hallucination", "question answering", "instruction following",
      "model comparison", "human evaluation"]),
    ("robot-rl", "cs.RO", ["cs.AI", "cs.LG"], 140, 120,
     ["reinforcement learning", "robot manipulation", "policy learning", "sim-to-real transfer",
      "locomotion", "reward shaping", "imitation learning", "continuous control",
      "robot navigation", "sample efficiency"]),
    ("molecule-gnn", "cs.LG", ["physics.chem-ph", "cs.AI"], 90, 60,
     ["graph neural network", "molecular property prediction", "message passing", "molecule",
      "drug discovery", "quantum chemistry", "binding affinity", "molecular graph",
      "equivariant network", "chemical space"]),
    ("federated", "cs.LG", ["cs.AI", "cs.CR"], 110, 70,
     ["federated learning", "differential privacy", "client heterogeneity", "secure aggregation",
      "communication efficiency", "edge devices", "data silos", "privacy attack",
      "personalised model", "non-IID data"]),
    ("rag", "cs.CL", ["cs.AI", "cs.IR"], 100, 130,
     ["retrieval-augmented generation", "dense retrieval", "document ranking", "knowledge base",
      "context window", "citation grounding", "query rewriting", "vector search",
      "large language model", "open-domain question answering"]),
    ("medical-imaging", "eess.IV", ["cs.CV", "cs.AI"], 120, 125,
     ["medical image segmentation", "radiology", "MRI", "CT scans", "clinical diagnosis",
      "tumour detection", "patient outcomes", "pathology slides", "U-Net", "annotation scarcity"]),
    ("knowledge-graphs", "cs.AI", ["cs.DB"], 90, 80,
     ["knowledge graph", "symbolic reasoning", "ontology", "link prediction",
      "entity alignment", "logic rules", "neuro-symbolic", "graph embedding",
      "relational data", "query answering"]),
    ("multi-agent", "cs.MA", ["cs.AI", "cs.GT"], 80, 85,
     ["multi-agent system", "game theory", "cooperation", "negotiation", "mechanism design",
      "Nash equilibrium", "agent communication", "auction", "collective behaviour",
      "strategic interaction"]),
    ("image-generation", "cs.CV", ["cs.AI"], 110, 120,
     ["image generation", "diffusion model", "text-to-image", "video synthesis",
      "image editing", "latent space", "style transfer", "generative model",
      "visual quality", "controllable generation"]),
    ("cosmology-sbi", "astro-ph.CO", ["cs.LG", "stat.ML"], 15, 30,
     ["simulation-based inference", "cosmological parameters", "galaxy clustering",
      "weak lensing", "posterior estimation", "dark matter", "N-body simulation",
      "neural posterior", "cosmology", "field-level inference"]),
    ("interpretability", "cs.LG", ["cs.AI", "cs.CL"], 25, 70,
     ["mechanistic interpretability", "sparse autoencoder", "feature attribution", "circuits",
      "activation patching", "model internals", "probing", "steering vectors",
      "transformer", "representation analysis"]),
]

TEMPLATES = [
    "We study {a} in the context of {b}.",
    "Our framework combines {a} with {b} to improve {c}.",
    "Experiments on {a} show consistent gains for {b}.",
    "This addresses a key limitation of {a} when applied to {b}.",
    "We release a dataset for {a} and analyse {b}.",
    "Unlike earlier studies of {a}, we focus on {b} and {c}.",
    "The analysis reveals how {a} interacts with {b}.",
    "We find that {a} remains difficult without {b}.",
]


def make_paper(rng, topic, window: str, n: int, day: dt.date) -> dict:
    name, primary, cross, _, _, phrases = topic

    def pick():
        # A little cross-topic noise keeps the clusters from being trivially separable.
        source = rng.choice(TOPICS)[5] if rng.random() < 0.12 else phrases
        return rng.choice(source)

    sentences = [rng.choice(TEMPLATES).format(a=pick(), b=pick(), c=pick())
                 for _ in range(rng.randint(5, 7))]
    a, b = rng.sample(phrases, 2)
    paper_id = f"demo-{window}-{n:05d}"
    stamp = dt.datetime.combine(day, dt.time(rng.randint(0, 23), rng.randint(0, 59)),
                                dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return {
        "arxiv_id": paper_id, "version": 1,
        "title": f"[SYNTHETIC] {a.capitalize()} for {b}",
        "abstract": "Synthetic abstract, not a real paper. " + " ".join(sentences),
        "authors": ["Synthetic Author"],
        "published": stamp, "updated": stamp,
        "primary_category": primary, "categories": [primary] + cross,
        "abs_url": f"https://example.org/synthetic/{paper_id}",
        "doi": None, "comment": None, "journal_ref": None,
        "window": window, "harvest_categories": ["cs.AI"],
        "synthetic": True, "demo_topic": name,
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out-dir", default="data/papers")
    ap.add_argument("--end", default="2026-11-30", help="last day of the current window")
    ap.add_argument("--days", type=int, default=30)
    ap.add_argument("--shift-days", type=int, default=364)
    ap.add_argument("--scale", type=float, default=1.0, help="multiply every topic's paper count")
    ap.add_argument("--seed", type=int, default=0)
    args = ap.parse_args(argv)

    rng = random.Random(args.seed)
    end = dt.date.fromisoformat(args.end)
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    for window, shift in (("now", 0), ("then", args.shift_days)):
        w_end = end - dt.timedelta(days=shift)
        weekdays = [d for d in (w_end - dt.timedelta(days=i) for i in range(args.days)) if d.weekday() < 5]
        papers, n = [], 0
        for topic in TOPICS:
            count = round((topic[4] if window == "now" else topic[3]) * args.scale)
            for _ in range(count):
                n += 1
                papers.append(make_paper(rng, topic, window, n, rng.choice(weekdays)))
        papers.sort(key=lambda r: (r["published"], r["arxiv_id"]))
        path = out_dir / f"{window}.jsonl"
        with path.open("w", encoding="utf-8") as fh:
            for rec in papers:
                fh.write(json.dumps(rec) + "\n")
        manifest = {"window": window, "synthetic": True, "n_papers": len(papers),
                    "start": str(min(weekdays)), "end": str(w_end), "categories": ["cs.AI"]}
        path.with_suffix(".manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        print(f"Wrote {len(papers)} SYNTHETIC papers to {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
