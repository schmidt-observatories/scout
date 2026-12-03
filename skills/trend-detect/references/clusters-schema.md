# `clusters.json` schema (version 1)

This file is the contract between the pipeline and the site. Change it deliberately: bump
`schema_version` and tell whoever is building the front end.

## Top level

| Field | Type | Notes |
|---|---|---|
| `schema_version` | int | currently 1 |
| `generated_at` | ISO timestamp (UTC) | |
| `synthetic` | bool | true when built from demo data; the site must show a banner |
| `windows.now`, `windows.then` | `{start, end, n_papers}` | dates are the first and last submission dates found |
| `params` | object | settings used for this run |
| `status_counts` | object | number of clusters per status |
| `clusters` | list | sorted by `growth_low`, highest first |
| `rising_terms` | list | `{term, papers_now, papers_then, growth, growth_low, growth_high}` |

## Each cluster

| Field | Written by | Notes |
|---|---|---|
| `id` | trend-detect | e.g. `c012`. Not stable between runs. |
| `rank` | trend-detect | 1 = highest `growth_low` |
| `keywords` | trend-detect | distinctive phrases, for orientation only |
| `status` | trend-detect | `new`, `emerging`, `growing`, `steady`, `cooling` |
| `n_now`, `n_then` | trend-detect | paper counts |
| `share_now`, `share_then` | trend-detect | fraction of the window, 0 to 1 |
| `growth`, `growth_low`, `growth_high` | trend-detect | share ratio and its 95% interval |
| `top_categories_now` | trend-detect | `[{category, n}]`, primary categories of current papers |
| `examples_now`, `examples_then` | trend-detect | `[{arxiv_id, title, url, published, primary_category}]`, most central first |
| `label` | cluster-brief | short human name, null until written |
| `brief` | cluster-brief | one paragraph, null until written |
| `brief_examples` | cluster-brief | papers cited by the brief, same shape as `examples_now` |
| `coherent` | cluster-brief | false when the cluster is not one research area |
| `confidence`, `caveats` | cluster-brief | writer's confidence and anything a reader should know |
| `domains` | scout-refresh (from science-domain-tagger) | `[{domain, n_now, frac_now}]` |
| `priority` | scout-refresh | `high`, `medium`, `low` |

## Companion file: `assignments.jsonl`

One line per paper: `{"arxiv_id", "window", "cluster_id", "distance"}`. Smaller `distance` means
closer to the cluster centre. Used to pull a cluster's full paper list.
