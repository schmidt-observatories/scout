---
name: cluster-brief
description: Name a research-topic cluster and write its one-paragraph Scout brief with linked example papers, grounded only in the cluster's own abstracts and computed numbers. Use this whenever clusters need labels or briefs, when asked to "write up the emerging areas", explain what a cluster is about, redo or tighten a brief, pick example papers for a topic, or judge whether a cluster is a real research area. Use it after trend-detect has produced clusters.json.
---

# Cluster briefs

Each flagged cluster gets a short name and one paragraph that tells a busy scientist what the
area is, what changed in a year, and how strong the evidence is. The reader will decide where to
look next based on these paragraphs and cannot check them against thousands of abstracts, so the
whole skill is built around one idea: **say only what the packet supports.**

Run commands from the repo root.

## Workflow

1. Build the reading packets:

   ```bash
   python skills/cluster-brief/scripts/briefs.py packet
   ```

   This writes `data/packets/<cluster>.md` for the top flagged clusters (new, emerging, growing;
   15 at most by default) and adds empty entries to `data/briefs.json`.

2. For each packet, one at a time: read it fully, then fill in that cluster's entry in
   `data/briefs.json`. Finish one cluster before opening the next. Reading several packets first
   blurs them together, and details from one topic leak into another's brief.

3. Validate, fix what it reports, then merge:

   ```bash
   python skills/cluster-brief/scripts/briefs.py merge --check
   python skills/cluster-brief/scripts/briefs.py merge
   ```

   Errors block the merge (an example paper that is not in the cluster, a missing label). Warnings
   are judgment calls (length, a number that is not in the packet); read each one and either fix
   it or be able to say why it is fine.

## What to write for each cluster

```json
"c012": {
  "label": "Short noun phrase",
  "brief": "One paragraph, 80 to 130 words.",
  "example_ids": ["2611.01234", "2611.04567", "2611.08910"],
  "coherent": true,
  "confidence": "high | medium | low",
  "caveats": "Anything the reader should know, or empty.",
  "relevance": []
}
```

### First decide: is this one research area?

Read the current abstracts and ask whether a researcher would recognise them as the same
conversation. A cluster is **not** a research area when it is:

- a type of paper (surveys, benchmarks, position papers, workshop summaries);
- papers that share a fashionable term but work on unrelated problems;
- two distinct topics that happened to be merged.

In those cases set `"coherent": false`, give a descriptive label such as "Mixed: surveys and
benchmarks", explain in `caveats` (and say if raising `--k` in trend-detect would likely split
it), and leave `brief` empty. Saying "this is not a real area" is a useful result. Inventing a
theme to fit the papers is the worst outcome this skill can have.

### The label

Two to six words that a researcher in the field would use themselves. Prefer the specific thing
("LLM agents for automated chemistry labs") over the generic container ("AI for science"). Do not
paste the keyword list; keywords are machine-generated hints.

### The paragraph

Write four moves, in this order, as flowing prose:

1. **What it is.** One sentence a scientist from another field can follow. Define any term that
   is less than a few years old.
2. **What changed.** Compare the year-ago abstracts with the current ones. Is it the same work at
   higher volume, a new method applied to an old problem, a move from proposals to results, a new
   application domain? If the cluster had no papers a year ago, say what the earliest current
   papers build on, if the abstracts say so.
3. **The evidence.** Quote the counts and the share growth from the packet's "Numbers you may
   quote" section, including the range. Use those figures exactly; do not compute new ones.
4. **What to watch.** One sentence on an open question or tension that the abstracts themselves
   raise. Phrase it as something to watch, not a prediction and not a funding recommendation.

Ground rules, and why:

- **Every claim must be traceable to an abstract in the packet.** Background knowledge about the
  field is useful for understanding the abstracts, but if a statement is not supported by them,
  leave it out. The site presents briefs as summaries of the data.
- **Never name or cite a paper that is not in the packet.** The merge step rejects IDs that are
  not in the cluster.
- **Abstracts overclaim.** Report what papers "report" or "propose". Do not restate an abstract's
  self-assessment as fact.
- **Plain wording.** No hype words (the validator lists the ones it catches). A reader should not
  be able to tell from the tone whether the writer is excited.
- **Same work, new name?** If the growth looks like relabelling of existing work under a new
  term, say so in the paragraph. That is a finding.

### Example papers

Choose three to five current papers that show the range of the area, not the three most similar
ones: ideally one that defines the approach, one application, and one that tests or questions it
(a benchmark, an evaluation, a negative result). Put their IDs in `example_ids`; the merge step
adds titles and links, so there is no need to list papers inside the paragraph.

### Confidence

- `high`: the abstracts are clearly one area, and the lower end of the growth range is well
  above 1.
- `medium`: one area, but a small cluster or a wide range; or solid numbers with fuzzy edges.
- `low`: the theme took effort to find, or the growth may be an artefact (one group, one event,
  relabelling). Explain in `caveats`.

## A worked example of the style

Invented, to show shape and tone only. The topic, numbers and IDs are placeholders.

> **LLM agents for automated chemistry labs.** These papers connect language-model agents to
> laboratory robots so that the system proposes an experiment, runs it, reads the result and
> chooses the next one. A year ago the handful of papers in this cluster were proposals and
> simulations; the current ones mostly report physical experiments, typically in synthesis or
> catalyst screening, and several add checks that stop the agent from issuing unsafe
> instructions. The cluster has 70 papers in the current window against 6 a year ago, and its
> share of the field grew about 8.8x (95% range 4.0x to 19.6x). Most results come from a single
> laboratory setup each, so it is worth watching whether findings are reproduced elsewhere.

What makes it work: the first sentence explains the area without jargon, the second gives the
change and not just the topic, the numbers are quoted exactly with their range, and the last
sentence is a specific thing to watch that a reader could verify.

A weak version of the same brief: "This rapidly exploding area uses AI to revolutionise chemistry.
Hundreds of labs are now adopting autonomous agents, which will transform discovery." It has
hype words, a number that is not in the packet, and claims no abstract supports.

## Relevance to the organisation's programs

`relevance` is an optional list of program areas a cluster touches. It is only meaningful once
`references/priority-lens.md` has been filled in by the team. Until then leave it empty; do not
guess the organisation's priorities.

NEEDS INPUT: the audience and length of the briefs, and the priority lens. See the open
questions in `skills/README.md`.
