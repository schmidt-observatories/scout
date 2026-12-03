---
name: science-domain-tagger
description: Tag preprints with the science domain they apply AI to (astronomy, biology, chemistry, materials, earth and climate, medicine, mathematics and more) and the AI method family they use, then build the method-by-domain matrix of year-over-year change. Use this whenever Scout needs to show how AI is being applied across the sciences, build or refresh the domain heatmap or the domain filter, answer "how much AI-for-astronomy (or any field) is there and is it growing", check or improve tagging quality, or edit the list of domains and methods.
---

# Science domain tagger

Answers the second half of Scout's question: not only which topics are growing, but **which
sciences AI is moving into, and with which methods**. It labels every paper with zero or more
science domains and AI method families, then counts each combination now and a year ago.

Run commands from the repo root.

## Quick start

```bash
python skills/science-domain-tagger/scripts/tag_papers.py \
    --papers data/papers/now.jsonl data/papers/then.jsonl
```

Writes `data/tags.jsonl` (one line per paper) and `data/domain_matrix.json`, and prints the
domains ordered by growth. If `data/assignments.jsonl` exists, the matrix file also gets each
cluster's domain mix, which the site uses for its domain filter.

## How a paper gets a domain

1. **arXiv categories first.** A paper cross-listed to `astro-ph.IM` is tagged astronomy. This is
   the most trustworthy signal because the authors chose it.
2. **Keywords second,** for the many applied papers that only carry computer-science categories.
   A domain is added when one of its keywords appears in the title, or two different keywords
   appear in the abstract. One keyword in the abstract is not enough: words like "protein" or
   "climate" turn up in passing as examples.

Every tag records its evidence (`category:astro-ph.IM` or `keywords:galaxy,telescope`), so any
single tag can be explained.

Methods are tagged by keyword only (one hit anywhere), since method terms are less ambiguous.

The domain and method lists, with their categories and keywords, live in one file:
`assets/taxonomy.json`. Edit that file to add a domain, split one, or fix a keyword. Nothing else
needs to change.

## Know what this is and is not

This is a transparent first pass, not a classifier. Expect it to be good on categories and rough
on keywords. Typical errors:

- **False positives:** general-purpose papers that use a science dataset as a benchmark; "medical"
  or "molecular" appearing as a motivating example.
- **False negatives:** applied papers that describe the science in specialist terms the keyword
  list does not contain.
- **Direction is not captured.** "Quantum computing for machine learning" and "machine learning
  for quantum experiments" both get the quantum tag.
- **Some math categories are deliberately left out** (optimisation, statistics, probability,
  numerical analysis, information theory) because machine-learning theory papers are routinely
  cross-listed there and are not "AI applied to mathematics".

## Check quality before showing numbers

```bash
python skills/science-domain-tagger/scripts/tag_papers.py \
    --papers data/papers/now.jsonl data/papers/then.jsonl --review-sample 25
```

This also writes `data/tag_review.md` with 25 tagged and 25 untagged papers. Read them and count:

- among tagged papers, how many domain tags are wrong (precision);
- among untagged papers, how many clearly apply AI to a science (missed papers).

Report both numbers to the user alongside any domain chart. If more than about one tag in five
is wrong for a domain, fix its keywords in `assets/taxonomy.json` (remove the keyword that caused
most of the errors, or make it more specific) and re-run. Re-check after every taxonomy change,
because a keyword that fixes one domain can break another.

## Reading the matrix

`data/domain_matrix.json` contains:

- `totals.any_science_domain`: papers with at least one domain tag, now and a year ago. This is
  the headline "share of AI papers that are about a science".
- `domains` and `methods`: counts, shares and share growth with a 95% range for each.
- `cells`: the same for each method-and-domain pair that has any papers. This feeds the heatmap.
- `cluster_domains`: for each cluster, the domains that at least 15% of its current papers carry.

Growth uses the same share-ratio formula as trend-detect (see
`skills/trend-detect/references/methodology.md`). Cells are small, so their ranges are wide:
colour a heatmap by `growth_low`, not `growth`, or a cell that went from 0 papers to 3 will
dominate the picture. A pair with no papers in either window has no growth value.

## Going beyond rules

When the rule-based tags are not good enough, the next step is to have a language model label
papers against the same taxonomy. Two sensible scopes:

- **Per cluster** (cheap): for each flagged cluster, read its packet from `cluster-brief` and
  assign domains to the cluster as a whole. A few dozen judgments in total.
- **Per paper** (thorough): send each title and abstract with the taxonomy to a small, cheap
  model and store the answer in the same `tags.jsonl` format with evidence `model:<name>`. For
  two windows this is on the order of ten thousand short calls.

Per-paper model tagging is not built yet.

NEEDS INPUT: the taxonomy is a first draft and reflects no particular organisation's priorities.
The team should review the domain list, and decide whether per-paper model tagging is worth an
API key and budget. See the open questions in `skills/README.md`.
