# Priority lens (NEEDS INPUT: this file is a template, not a decision)

Scout can rank areas by growth alone. To mark an area as relevant to the organisation, the brief
writer needs to know which program areas exist and what belongs in each. Fill in the table, then
remove this notice. Until then, `relevance` stays empty in every brief and priority is based on
growth only.

## Program areas

Give each area a short id, a one-line scope, and what does not belong, so borderline cases are
decided the same way every time.

| id | Program area | In scope | Not in scope |
|---|---|---|---|
| `example-astro` | (example row, replace) Astrophysics and space | AI methods for survey data, instrument control and scheduling, transient alerts | General computer vision with an astronomy demo image |
| | | | |
| | | | |

## How the lens is applied

- A cluster gets an area's id in `relevance` when at least a few of its current papers are in
  scope, judged from the abstracts in the packet.
- Relevance does not change the growth numbers or the status. It is a separate label the site
  can filter on.
- When unsure, leave it out and note the doubt in `caveats`.

## Questions for the team

1. Which program areas should Scout know about?
2. Should "high priority" mean fastest growth, or growth within these areas?
3. Are there topics to watch even when they are not growing (a standing watchlist)?
