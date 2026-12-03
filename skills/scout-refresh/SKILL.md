---
name: scout-refresh
description: Run the whole Scout pipeline in order - harvest arXiv, detect growing topics, tag science domains, write cluster briefs, and publish the data file the website reads. Use this whenever the user asks to refresh or update Scout, run the pipeline, do the weekly or scheduled run, rebuild the site data, set Scout up on a new machine, produce demo data for the front end, run a backtest for an earlier date, or asks what state the pipeline is in. This is the entry point; it calls the other four skills.
---

# Scout refresh

One command prepares the data, Claude writes the briefs, one command publishes. The split exists
because the middle step needs reading and judgment, and the two ends are deterministic scripts.

```
arxiv-harvest -> trend-detect -> science-domain-tagger -> cluster-brief -> site data
      \_______________ prepare _______________/          (Claude)        publish
```

Run commands from the repo root. First time on a machine: `pip install -r skills/requirements.txt`.

## The run

1. **Check where things stand.**

   ```bash
   python skills/scout-refresh/scripts/refresh.py status
   ```

2. **Prepare.** Harvests both windows (cached, so repeats are free), clusters, tags, and builds
   the brief packets.

   ```bash
   python skills/scout-refresh/scripts/refresh.py prepare
   ```

   The harvest takes about three seconds per request by design; a 28-day window for one category
   is roughly five to ten minutes the first time. If the machine cannot reach arXiv, say so and
   stop rather than switching to demo data: a real refresh needs real papers.

3. **Sanity-check before writing anything.** Follow the checks in the `arxiv-harvest` and
   `trend-detect` skills: the two window totals are plausible, most clusters are `steady`, and
   the top clusters' keywords each look like one topic. If the result looks wrong, fix it now.
   Briefs written on a bad clustering are wasted, because re-clustering changes the cluster IDs.

4. **Write the briefs.** Use the `cluster-brief` skill for every packet in `data/packets/`.

5. **Publish.**

   ```bash
   python skills/scout-refresh/scripts/refresh.py publish
   ```

   This validates and merges the briefs, attaches each cluster's domains and priority, and writes
   `site/data/scout.json`. The previous file is kept as `scout.prev.json`. The command lists the
   high-priority clusters and marks labels that were not in the previous publish.

6. **Report to the user:** the window dates and paper totals, how many clusters are high
   priority and their labels, anything marked not coherent, the tagger's precision if it was
   checked, and any warnings left unresolved. Mention limits plainly; a short honest summary is
   more useful than a long confident one.

## Settings

Copy `skills/scout-refresh/assets/config.example.json` to `scout.config.json` in the repo root and
edit it. The ones that matter most:

| Setting | Default | Meaning |
|---|---|---|
| `categories` | `["cs.AI"]` | arXiv categories to harvest (cross-lists included) |
| `window_days` | 28 | length of each window; whole weeks keep weekdays balanced |
| `end_date` | today minus `lag_days` | fix this to reproduce a run or to backtest |
| `shift_days` | 364 | distance to the comparison window (52 weeks) |
| `embedder` | `tfidf` | `st` gives cleaner topics but needs a model download |
| `emerging_low`, `min_now` | 1.5, 10 | what counts as emerging (see trend-detect) |
| `priority` | new and emerging are high | which statuses map to high and medium priority |
| `contact` | none | e-mail sent to arXiv in the User-Agent header |

## Other ways to run it

- **Demo data for front-end work.** `refresh.py prepare --demo` generates synthetic papers so the
  site can be built before anyone has harvested. Everything it produces is flagged
  `"synthetic": true`, and the site must show a visible banner when that flag is set. Never
  present demo output as findings, and never mix it with a real harvest: delete `data/` when
  switching from demo to real.
- **Re-cluster without re-harvesting.** `refresh.py prepare --skip-harvest` after changing `k`,
  the embedder or the thresholds.
- **Backtest.** Set `end_date` to a date a year or more back and run the pipeline. Then compare
  what was flagged with what is large today. This is the most convincing check that Scout's
  signal means something, and a good demo. It needs a separate `data_dir` so it does not
  overwrite the current run.
- **Scheduled runs.** `prepare` and `publish` are safe to run unattended. The brief-writing step
  is not a script; an unattended run needs an agent session that follows this skill end to end.

## What gets committed

`data/` is ignored by git: raw API pages and intermediate files stay local. Only
`site/data/scout.json` is meant to be committed, because the site reads it.

## Not built yet

- The website itself. `site/data/scout.json` is its input; its shape is documented in
  `skills/trend-detect/references/clusters-schema.md` plus the `domain_matrix` block described in
  the `science-domain-tagger` skill.
- Following a topic across runs (cluster IDs are not stable), and so any "what changed since
  last week" beyond comparing labels.
- A monthly time series per cluster.

NEEDS INPUT: see the open questions in `skills/README.md`. The ones that block a first real run
are the contact e-mail and where the harvest will run.
