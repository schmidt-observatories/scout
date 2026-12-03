# Scout skills

Five skills that together turn arXiv listings into a ranked, explained list of fast-growing
research areas. Each folder has a `SKILL.md` (instructions for Claude) and the scripts it uses.

| Skill | What it does | Main output |
|---|---|---|
| [`arxiv-harvest`](arxiv-harvest/SKILL.md) | Fetch papers for a category and date window, politely and resumably | `data/papers/now.jsonl`, `then.jsonl` |
| [`trend-detect`](trend-detect/SKILL.md) | Cluster both windows together and rank topics by share growth | `data/clusters.json` |
| [`science-domain-tagger`](science-domain-tagger/SKILL.md) | Tag science domain and AI method; build the method-by-domain matrix | `data/domain_matrix.json` |
| [`cluster-brief`](cluster-brief/SKILL.md) | Name each flagged cluster and write its one-paragraph brief | labels and briefs in `data/clusters.json` |
| [`scout-refresh`](scout-refresh/SKILL.md) | Run all of the above in order and publish the site data | `site/data/scout.json` |

## Try it in two minutes (synthetic data, no arXiv access needed)

```bash
pip install -r skills/requirements.txt
python skills/scout-refresh/scripts/refresh.py prepare --demo
python skills/scout-refresh/scripts/refresh.py publish
```

This writes `site/data/scout.json` from invented papers, flagged `"synthetic": true`, so front-end
work can start before anyone has harvested. Delete `data/` before switching to real data.

## A real run

```bash
cp skills/scout-refresh/assets/config.example.json scout.config.json   # then edit it
python skills/scout-refresh/scripts/refresh.py prepare     # needs a machine that can reach arXiv
# ask Claude to "write the cluster briefs" (cluster-brief skill)
python skills/scout-refresh/scripts/refresh.py publish
```

## Using the skills with Claude

- **Claude Code:** project skills are read from `.claude/skills/`, so that folder holds one
  symlink per skill pointing here. Clone the repo and the skills are available. On Windows,
  symlinks need `git config core.symlinks true` (or copy the folders into `.claude/skills/`).
- **Claude apps:** zip a skill folder and upload it as a skill. The scripts expect to be run from
  a checkout of this repo, so the upload is mainly useful for `cluster-brief`.

All commands assume the repo root as the working directory.

## Where files go

```
data/                      ignored by git
  raw/                     cached arXiv API pages
  papers/now.jsonl         current window        (+ .manifest.json)
  papers/then.jsonl        same window a year ago
  clusters.json            ranked clusters; briefs are merged into it
  assignments.jsonl        paper -> cluster
  tags.jsonl               paper -> domains, methods
  domain_matrix.json       method-by-domain counts and growth
  packets/<cluster>.md     reading packets for brief writing
  briefs.json              written briefs, before merging
site/data/scout.json       the one file the website reads (commit this)
```

## What has and has not been tested

| Part | State |
|---|---|
| Harvest parser, caching, rebuild from cache | Tested against a fixture |
| Harvest against the live arXiv API | **Not run.** These skills were written where arXiv is unreachable. Start with a one-day window. |
| Trend detection, tagging, packets, validation, publish | Tested end to end on synthetic data |
| Trend detection with `--embedder st` | Not run (needs a model download) |
| Quality of clusters, tags and briefs on real papers | Unknown until the first real run |
| Skills triggering and being followed by Claude | Not evaluated; no test prompts have been run |

## Open questions (NEEDS INPUT)

Search the folder for `NEEDS INPUT` to find where each one bites.

**Blocking a first real run**

1. **Where does the harvest run?** It needs a machine that can reach `export.arxiv.org`: a laptop
   or CI. Cloud sandboxes often cannot.
2. **Contact e-mail** for the arXiv User-Agent (`contact` in the config).

**Decisions that change the results**

3. **What is "high priority"?** Today: status `new` or `emerging`, by growth alone. The
   alternative is growth weighted by relevance to the organisation's programs, which needs
   `cluster-brief/references/priority-lens.md` filled in.
4. **Scope.** Only `cs.AI` (with cross-lists) for now. Adding `cs.LG`, `cs.CL`, `stat.ML` and
   science categories with AI cross-lists would catch far more applied work, at the cost of a
   longer harvest and a noisier picture.
5. **Window.** 28 days against the same 28 days a year earlier. A quarter gives steadier numbers
   and catches slower trends; a month is fresher.
6. **Thresholds.** `emerging` means the cautious growth estimate is at least 1.5x with at least
   10 current papers. Reasonable defaults, not tuned on real data.
7. **Domain and method lists.** `science-domain-tagger/assets/taxonomy.json` is a first draft.
   Which domains matter, and is rule-based tagging good enough or is model-based tagging worth an
   API key and budget?
8. **Embedder.** The default needs no downloads but groups by shared vocabulary. The
   sentence-transformers option should give cleaner topics. Worth comparing on real data.

**Presentation**

9. **Audience and tone of briefs.** Written for a scientist outside the subfield, 80 to 130
   words, no recommendations. Adjust in `cluster-brief/SKILL.md`.
10. **Is `site/data/scout.json` committed,** and who builds the site that reads it?

## Known gaps

- No website yet. The data contract for it is `trend-detect/references/clusters-schema.md`.
- Cluster IDs change on every run, so a topic cannot yet be followed from week to week.
- Two time points only; no monthly series per cluster.
- arXiv only: no citations, affiliations, or non-arXiv fields (bioRxiv, ChemRxiv).
