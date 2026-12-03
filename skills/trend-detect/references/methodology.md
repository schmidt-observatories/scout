# Methodology: what "emerging" means in Scout

This doubles as the source text for a "How this works" section on the site.

## Definition

A topic is **emerging** when its share of the preprints in the current window is reliably at
least 1.5 times its share in the same window one year earlier.

- *Topic*: a cluster of papers with similar titles and abstracts, found by clustering both
  windows together.
- *Share*: papers in the topic divided by all papers in the window.
- *Reliably*: the lower end of a 95% confidence interval on the share ratio is at least 1.5.

## Formula

For a cluster with `n_now` of `N_now` papers now and `n_then` of `N_then` a year ago:

```
growth      = ((n_now + 0.5) / (N_now + 0.5)) / ((n_then + 0.5) / (N_then + 0.5))
se          = sqrt( 1/(n_now+0.5) - 1/(N_now+0.5) + 1/(n_then+0.5) - 1/(N_then+0.5) )
growth_low  = exp( ln(growth) - 1.96 * se )
growth_high = exp( ln(growth) + 1.96 * se )
```

This is the standard confidence interval for a ratio of two proportions. The added 0.5 keeps the
ratio finite when a topic had no papers a year ago.

## Why these choices

| Choice | Reason |
|---|---|
| Share instead of count | The whole field grows, so raw counts make everything look like a trend. |
| Same calendar window a year ago | Conference deadlines create spikes at fixed times of year. Comparing November with November cancels them; comparing November with June would not. |
| Shift of 364 days | 52 whole weeks keeps weekdays aligned between the windows. |
| Joint clustering | Guarantees "then" and "now" are measured against the same topic definition. |
| Rank by the lower bound | Rewards evidence, not just a large ratio from a handful of papers. |
| Minimum of 10 current papers | Below that, one research group's output can look like a field. |

## Known limits (say these out loud when presenting results)

- **Two points are not a trend line.** A one-off burst (a challenge, a special issue, one prolific
  group) looks the same as sustained growth. A monthly series per cluster would separate them and
  is a natural next feature.
- **Multiple comparisons.** With about 100 clusters and 95% intervals, two or three will be
  flagged `growing` by chance. `emerging` is much stricter, and `--ci-z 2.58` tightens everything.
- **Clusters depend on settings.** A different `--k`, embedder or seed moves boundaries. A real
  trend should survive a change of seed; check before making a strong claim.
- **Vocabulary shifts can pose as growth.** If a community renames something, the default
  embedder may see a new topic. The sentence-transformers embedder is less prone to this.
- **Cross-lists.** Including them measures "AI activity touching this topic"; a field starting to
  cross-list to cs.AI more often will look like growth even if its own output is flat.
- **arXiv is not all of science.** Fields that post elsewhere (bioRxiv, ChemRxiv, SSRN) are
  under-represented, so "AI for biology" will look smaller here than it is.
- **Submission date, not announcement date.** Papers are counted when version 1 was submitted.

## Tuning guide

| Symptom | Try |
|---|---|
| Too many clusters flagged | Raise `--emerging-low`, or use `--ci-z 2.58` |
| Nothing flagged | Lengthen the window (more papers narrow the intervals), or lower `--min-now` |
| Flagged clusters are grab-bags | Raise `--k`, or switch to `--embedder st` |
| One topic split into several clusters | Lower `--k` |
| Results change a lot between seeds | The window is too small for the number of clusters; lower `--k` or lengthen the window |
