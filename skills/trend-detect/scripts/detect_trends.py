#!/usr/bin/env python3
"""Find topic clusters whose share of the preprint stream has grown year over year.

Reads two JSONL files written by arxiv-harvest (the current window and the same
window a year ago), clusters both together, and ranks clusters by how much their
share of the window grew, using a conservative (lower confidence bound) estimate.

    python skills/trend-detect/scripts/detect_trends.py \
        --now data/papers/now.jsonl --then data/papers/then.jsonl \
        --out data/clusters.json --assignments data/assignments.jsonl

Needs numpy and scikit-learn. sentence-transformers is optional (--embedder st).
"""
from __future__ import annotations

import argparse
import collections
import datetime as dt
import hashlib
import json
import math
import sys
from pathlib import Path

import numpy as np
from sklearn.cluster import KMeans
from sklearn.decomposition import TruncatedSVD
from sklearn.feature_extraction.text import CountVectorizer, TfidfVectorizer
from sklearn.preprocessing import normalize

# Words that are frequent in abstracts but say nothing about the topic.
BOILERPLATE = {
    "paper", "propose", "proposed", "proposes", "approach", "approaches", "method", "methods",
    "results", "result", "show", "shows", "shown", "demonstrate", "demonstrates", "novel",
    "based", "using", "used", "use", "existing", "work", "study", "new", "present", "presents",
    "introduce", "introduces", "problem", "problems", "performance", "state", "art",
    "experiments", "experimental", "extensive", "evaluate", "evaluation", "achieve", "achieves",
    "significantly", "however", "furthermore", "moreover", "et", "al", "code", "available",
    "github", "https", "http", "com",
}


def load_papers(path: str, window: str, primary: str | None) -> list[dict]:
    papers = []
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            if not line.strip():
                continue
            rec = json.loads(line)
            if primary and rec.get("primary_category") != primary:
                continue
            rec["window"] = window
            papers.append(rec)
    return papers


def paper_text(rec: dict) -> str:
    return f"{rec.get('title', '')}. {rec.get('abstract', '')}"


def stop_words() -> list[str]:
    from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS
    return sorted(ENGLISH_STOP_WORDS | BOILERPLATE)


def embed_tfidf(texts: list[str], seed: int, dims: int) -> np.ndarray:
    """Latent semantic analysis: TF-IDF then SVD. No downloads, runs anywhere."""
    min_df = 3 if len(texts) >= 300 else 1
    vec = TfidfVectorizer(sublinear_tf=True, min_df=min_df, max_df=0.6, ngram_range=(1, 2),
                          stop_words=stop_words(), max_features=80000)
    X = vec.fit_transform(texts)
    dims = max(2, min(dims, X.shape[1] - 1, X.shape[0] - 1))
    Z = TruncatedSVD(n_components=dims, random_state=seed).fit_transform(X)
    return normalize(Z)


def embed_st(texts: list[str], model_name: str) -> np.ndarray:
    try:
        from sentence_transformers import SentenceTransformer
    except ImportError:
        sys.exit("--embedder st needs: pip install sentence-transformers (or use --embedder tfidf)")
    model = SentenceTransformer(model_name)
    return np.asarray(model.encode(texts, batch_size=64, normalize_embeddings=True,
                                   show_progress_bar=True))


def embed(papers: list[dict], args) -> np.ndarray:
    texts = [paper_text(p) for p in papers]
    key = hashlib.sha1(("|".join([args.embedder, args.model, str(args.dims), str(args.seed)])
                        + "".join(p["arxiv_id"] for p in papers)).encode()).hexdigest()[:16]
    cache = Path(args.cache_dir) / f"emb_{key}.npy" if args.cache_dir else None
    if cache and cache.exists():
        return np.load(cache)
    Z = embed_st(texts, args.model) if args.embedder == "st" else embed_tfidf(texts, args.seed, args.dims)
    if cache:
        cache.parent.mkdir(parents=True, exist_ok=True)
        np.save(cache, Z)
    return Z


def share_growth(n_now: int, N_now: int, n_then: int, N_then: int, z: float) -> dict:
    """Ratio of shares (now / then) with a confidence interval on the log scale.

    0.5 is added to each count so a cluster that was absent a year ago still gets
    a finite ratio and a wide interval, rather than an infinite one.
    """
    a, b = n_now + 0.5, n_then + 0.5
    A, B = N_now + 0.5, N_then + 0.5
    ratio = (a / A) / (b / B)
    se = math.sqrt(max(1e-12, 1 / a - 1 / A + 1 / b - 1 / B))
    return {
        "growth": round(ratio, 3),
        "growth_low": round(math.exp(math.log(ratio) - z * se), 3),
        "growth_high": round(math.exp(math.log(ratio) + z * se), 3),
    }


def classify(n_now: int, n_then: int, g: dict, args) -> str:
    if n_now >= args.min_now and g["growth_low"] > 1.0:
        if n_then <= args.new_max_then:
            return "new"
        if g["growth_low"] >= args.emerging_low:
            return "emerging"
        return "growing"
    if g["growth_high"] < 1.0:
        return "cooling"
    return "steady"


def distinct_terms(scored: list[tuple[str, float]], limit: int) -> list[str]:
    """Keep the best-scoring terms, dropping ones that only repeat a kept term's words."""
    kept: list[tuple[str, set]] = []
    for term, _ in scored:
        tokens = set(term.split())
        if any(tokens <= other or other <= tokens for _, other in kept):
            continue
        kept.append((term, tokens))
        if len(kept) == limit:
            break
    return [t for t, _ in kept]


def cluster_keywords(texts: list[str], labels: np.ndarray, k: int, limit: int) -> dict[int, list[str]]:
    min_df = 3 if len(texts) >= 300 else 1
    vec = TfidfVectorizer(sublinear_tf=True, min_df=min_df, max_df=0.5, ngram_range=(1, 3),
                          stop_words=stop_words(), max_features=120000)
    X = vec.fit_transform(texts)
    vocab = np.asarray(vec.get_feature_names_out())
    overall = np.asarray(X.mean(axis=0)).ravel()
    # Phrases make better labels than single words, so give multi-word terms a head start.
    phrase_bonus = np.array([1.0 + 0.5 * t.count(" ") for t in vocab])
    out = {}
    for c in range(k):
        rows = np.where(labels == c)[0]
        if len(rows) == 0:
            out[c] = []
            continue
        lift = (np.asarray(X[rows].mean(axis=0)).ravel() - overall) * phrase_bonus
        top = np.argsort(-lift)[: limit * 6]
        out[c] = distinct_terms([(vocab[i], lift[i]) for i in top if lift[i] > 0], limit)
    return out


def rising_terms(texts_now: list[str], texts_then: list[str], z: float, limit: int) -> list[dict]:
    """Phrases that appear in a much larger share of abstracts now than a year ago."""
    N_now, N_then = len(texts_now), len(texts_then)
    min_now = max(8, round(0.002 * N_now))
    vec = CountVectorizer(binary=True, ngram_range=(1, 3), stop_words=stop_words(),
                          min_df=min(min_now, max(1, N_now)), max_features=200000)
    try:
        X_now = vec.fit_transform(texts_now)
    except ValueError:
        return []
    df_now = np.asarray(X_now.sum(axis=0)).ravel()
    df_then = np.asarray(vec.transform(texts_then).sum(axis=0)).ravel()
    vocab = vec.get_feature_names_out()
    rows = []
    for i in np.where(df_now >= min_now)[0]:
        g = share_growth(int(df_now[i]), N_now, int(df_then[i]), N_then, z)
        if g["growth_low"] >= 2.0:
            rows.append({"term": vocab[i], "papers_now": int(df_now[i]),
                         "papers_then": int(df_then[i]), **g})
    # Prefer phrases over the single words they are made of when growth is similar.
    rows.sort(key=lambda r: -r["growth_low"] * (1.0 + 0.25 * r["term"].count(" ")))
    keep = set(distinct_terms([(r["term"], r["growth_low"]) for r in rows], limit))
    return [r for r in rows if r["term"] in keep][:limit]


def example(rec: dict) -> dict:
    return {"arxiv_id": rec["arxiv_id"], "title": rec.get("title", ""),
            "url": rec.get("abs_url") or f"https://arxiv.org/abs/{rec['arxiv_id']}",
            "published": (rec.get("published") or "")[:10],
            "primary_category": rec.get("primary_category")}


def window_info(papers: list[dict]) -> dict:
    days = sorted((p.get("published") or "")[:10] for p in papers if p.get("published"))
    return {"start": days[0] if days else None, "end": days[-1] if days else None,
            "n_papers": len(papers)}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--now", required=True, help="JSONL for the current window")
    ap.add_argument("--then", required=True, help="JSONL for the comparison window (a year ago)")
    ap.add_argument("--out", default="data/clusters.json")
    ap.add_argument("--assignments", default="data/assignments.jsonl")
    ap.add_argument("--primary", help="keep only papers with this primary category, e.g. cs.AI")
    ap.add_argument("--embedder", choices=["tfidf", "st"], default="tfidf",
                    help="tfidf: no downloads. st: sentence-transformers, better topics, needs a model download.")
    ap.add_argument("--model", default="all-MiniLM-L6-v2", help="sentence-transformers model for --embedder st")
    ap.add_argument("--dims", type=int, default=200, help="SVD dimensions for --embedder tfidf")
    ap.add_argument("--k", default="auto", help="number of clusters, or 'auto' (about one per 75 papers)")
    ap.add_argument("--min-now", type=int, default=10,
                    help="a cluster needs at least this many current papers to be flagged as growing")
    ap.add_argument("--new-max-then", type=int, default=2,
                    help="a growing cluster with at most this many papers a year ago is labelled 'new'")
    ap.add_argument("--emerging-low", type=float, default=1.5,
                    help="lower confidence bound on share growth needed for 'emerging'")
    ap.add_argument("--ci-z", type=float, default=1.96, help="z for the confidence interval (2.58 = 99%%)")
    ap.add_argument("--examples", type=int, default=8, help="example papers kept per cluster")
    ap.add_argument("--keywords", type=int, default=10)
    ap.add_argument("--cache-dir", default="data/cache", help="embedding cache ('' to disable)")
    ap.add_argument("--seed", type=int, default=0)
    args = ap.parse_args(argv)

    now = load_papers(args.now, "now", args.primary)
    then = load_papers(args.then, "then", args.primary)
    seen, papers = set(), []
    for rec in now + then:          # a paper belongs to the window it was first submitted in
        if rec["arxiv_id"] not in seen:
            seen.add(rec["arxiv_id"])
            papers.append(rec)
    N_now = sum(p["window"] == "now" for p in papers)
    N_then = len(papers) - N_now
    if N_now < 50 or N_then < 50:
        sys.exit(f"Too few papers to compare (now={N_now}, then={N_then}). Check the harvest.")

    k = max(8, min(200, round(len(papers) / 75))) if args.k == "auto" else int(args.k)
    print(f"{N_now} papers now, {N_then} a year ago; embedding with {args.embedder}, {k} clusters")
    Z = embed(papers, args)
    km = KMeans(n_clusters=k, n_init=5, random_state=args.seed).fit(Z)
    labels = km.labels_
    dist = np.linalg.norm(Z - km.cluster_centers_[labels], axis=1)

    texts = [paper_text(p) for p in papers]
    keywords = cluster_keywords(texts, labels, k, args.keywords)
    is_now = np.array([p["window"] == "now" for p in papers])

    clusters = []
    for c in range(k):
        members = np.where(labels == c)[0]
        idx_now = members[is_now[members]]
        idx_then = members[~is_now[members]]
        n_now, n_then = len(idx_now), len(idx_then)
        g = share_growth(n_now, N_now, n_then, N_then, args.ci_z)
        central_now = idx_now[np.argsort(dist[idx_now])][: args.examples]
        central_then = idx_then[np.argsort(dist[idx_then])][:3]
        cats = collections.Counter(papers[i].get("primary_category") for i in idx_now)
        clusters.append({
            "id": f"c{c:03d}",
            "label": None,                       # filled in by cluster-brief
            "keywords": keywords[c],
            "status": classify(n_now, n_then, g, args),
            "n_now": int(n_now), "n_then": int(n_then),
            "share_now": round(n_now / N_now, 5), "share_then": round(n_then / N_then, 5),
            **g,
            "top_categories_now": [{"category": cat, "n": n} for cat, n in cats.most_common(4)],
            "examples_now": [example(papers[i]) for i in central_now],
            "examples_then": [example(papers[i]) for i in central_then],
            "brief": None,                       # filled in by cluster-brief
        })
    clusters.sort(key=lambda c: -c["growth_low"])
    for rank, c in enumerate(clusters, 1):
        c["rank"] = rank

    result = {
        "schema_version": 1,
        "generated_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "synthetic": any(p.get("synthetic") for p in papers),
        "windows": {"now": window_info([p for p in papers if p["window"] == "now"]),
                    "then": window_info([p for p in papers if p["window"] == "then"])},
        "params": {"embedder": args.embedder, "model": args.model if args.embedder == "st" else None,
                   "k": k, "min_now": args.min_now, "new_max_then": args.new_max_then,
                   "emerging_low": args.emerging_low, "ci_z": args.ci_z, "primary": args.primary,
                   "seed": args.seed},
        "status_counts": dict(collections.Counter(c["status"] for c in clusters)),
        "clusters": clusters,
        "rising_terms": rising_terms([t for t, n in zip(texts, is_now) if n],
                                     [t for t, n in zip(texts, is_now) if not n], args.ci_z, 40),
    }
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=1, ensure_ascii=False), encoding="utf-8")
    assign = Path(args.assignments)
    assign.parent.mkdir(parents=True, exist_ok=True)
    with assign.open("w", encoding="utf-8") as fh:
        for p, lab, d in zip(papers, labels, dist):
            fh.write(json.dumps({"arxiv_id": p["arxiv_id"], "window": p["window"],
                                 "cluster_id": f"c{lab:03d}", "distance": round(float(d), 4)}) + "\n")

    print(f"Wrote {out} and {assign}")
    print("Status counts:", result["status_counts"])
    print("Top clusters by conservative share growth:")
    for c in clusters[:10]:
        print(f"  {c['id']} {c['status']:<9} now {c['n_now']:>4}  then {c['n_then']:>4}  "
              f"x{c['growth']:.1f} (low x{c['growth_low']:.1f})  {', '.join(c['keywords'][:5])}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
