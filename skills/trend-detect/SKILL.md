---
name: trend-detect
description: Compare the current window of preprints with the same window a year ago, cluster them into topics, and rank the topics by how much their share of the field has grown, with confidence bounds. Use this whenever Scout needs to find emerging, growing or cooling research areas, recompute clusters after a new harvest, tune what counts as "emerging", explain why a topic was or was not flagged, or list phrases that are newly common this year. Use it after arxiv-harvest and before cluster-brief.
---

# Trend detection

Turns two paper files into `data/clusters.json`: a ranked list of topic clusters with counts,
share growth, a status, keywords and example papers. The counting is done in code so the numbers
are reproducible. Naming and explaining clusters is left to the `cluster-brief` skill.

Run commands from the repo root. Needs `numpy` and `scikit-learn` (`pip install -r skills/requirements.txt`).

## Quick start

```bash
python skills/trend-detect/scripts/detect_trends.py \
    --now data/papers/now.jsonl --then data/papers/then.jsonl \
    --out data/clusters.json --assignments data/assignments.jsonl
```

It prints the status counts and the ten fastest-growing clusters. Runs in seconds for a few
thousand papers with the default embedder.

## How it decides, in plain terms

1. **Both windows are clustered together.** A paper from this year and a paper from last year
   land in the same cluster if they are about the same thing, so "then" and "now" are compared
   like for like. Clustering each year separately would need a fragile matching step.
2. **Growth is measured in share, not count.** cs.AI as a whole grows every year, so nearly every
   topic has more papers than last year. What matters is whether a topic takes up a larger
   fraction of the field: `share = papers in cluster / papers in window`, `growth = share now / share then`.
3. **Ranking uses the cautious end of the estimate.** A cluster going from 1 paper to 6 has the
   same ratio as one going from 20 to 120, but far less evidence behind it. Each cluster gets a
   95% confidence interval on its growth, and clusters are ranked by the lower bound
   (`growth_low`). Small, noisy clusters sink; well-supported ones rise.
4. **Status** comes from that interval:

   | Status | Rule (defaults) |
   |---|---|
   | `new` | growing, and at most 2 papers a year ago |
   | `emerging` | lower bound of growth is at least 1.5x |
   | `growing` | lower bound is above 1.0x |
   | `cooling` | upper bound is below 1.0x |
   | `steady` | everything else |

   `new`, `emerging` and `growing` also need at least 10 papers in the current window.

The formulas, their caveats and the reasons for these defaults are in `references/methodology.md`.
Read it before changing thresholds or answering "why was X not flagged?".

## Choices to make per run

- **Embedder.** `--embedder tfidf` (default) needs no downloads and is fine for a first pass and
  for testing. `--embedder st` uses a sentence-transformers model and groups papers by meaning
  rather than shared vocabulary, which gives cleaner topics, but needs
  `pip install sentence-transformers` and a one-off model download. Use `st` for anything shown to
  people if the machine can download the model.
- **Number of clusters.** `--k auto` gives about one cluster per 75 papers. Too few clusters and
  an emerging topic is buried inside a big steady one; too many and each is too small to trust.
  If the top clusters look like mixtures of unrelated papers, raise `--k`; if one topic is split
  across several near-identical clusters, lower it.
- **Primary only.** `--primary cs.AI` drops cross-listed papers. Keep cross-lists (the default)
  when the question is how AI is spreading into other sciences.

## Check the result before handing it on

1. The status counts should be mostly `steady`. If a third of the clusters are `emerging`,
   suspect the windows (different lengths, a harvest gap) before believing the result.
2. Read the keywords of the top ten clusters. Each should look like one topic.
3. Open two or three top clusters' `examples_now` and confirm the papers belong together.
4. Look at `rising_terms`: phrases found in a much larger share of abstracts than a year ago. It
   is a cheap cross-check on the clusters and often surfaces new method or model names.
5. A cluster that is really a paper type (surveys, benchmarks, workshop reports) is not a
   research area. Leave it in the data; `cluster-brief` marks it as not coherent.

## Output

`data/clusters.json` (schema in `references/clusters-schema.md`) and `data/assignments.jsonl`
(one line per paper: `arxiv_id`, `window`, `cluster_id`, `distance` to the cluster centre).

Cluster IDs are not stable between runs: `c012` this week is not `c012` next week. Anything that
needs to follow a topic over time has to match clusters by content, which is not built yet.

NEEDS INPUT: the thresholds (`--min-now`, `--emerging-low`, `--new-max-then`) and window length
are sensible defaults, not decisions. See the open questions in `skills/README.md`.
