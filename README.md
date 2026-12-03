<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="core/static/core/logo-dark.svg">
    <img src="core/static/core/logo.svg" alt="scout.ai" width="420">
  </picture>
</p>

# scout

Thousands of research papers appear on arXiv every week, far more than anyone can read. Scout sorts
them into topics and shows which topics are taking off.

It answers three questions:

- **What is growing?** A ranked list of research topics by how fast their share of new papers is rising.
- **What is it about?** A short brief on each fast-rising topic, written by Claude, with links to the papers.
- **Who should care?** Each topic is matched to the Schmidt Sciences center and program it relates to.

## Watch

Two short narrated videos. Click a picture to play it.

| How Scout works (35 seconds) | What Scout found (3 minutes) |
|---|---|
| [![How Scout works](docs/explainer_poster.jpg)](core/static/core/explainer.mp4) | [![What Scout found](docs/insights_poster.jpg)](core/static/core/insights.mp4) |

## How it works

```mermaid
flowchart TD
    A[arXiv papers, last two years] --> B[1. Collect titles and abstracts]
    B --> C[2. Read: place each paper on a map of subjects]
    C --> D[3. Group: nearby papers become a topic]
    D --> E[4. Count papers per topic, month by month]
    E --> F[5. Describe: Claude names and briefs the top topics]
    F --> G[(Database)]
    G --> I[Front page: what is growing fastest]
    G --> J[Explore: ranked list, filters, charts]
    G --> K[Connections: how topics and centers link]
```

In plain terms:

1. **Collect.** Download every paper posted to arXiv in the chosen fields over the last two years.
2. **Read.** A language model reads each title and abstract and places the paper on a map of
   subjects, so papers about the same thing land close together.
3. **Group.** Each clump of nearby papers becomes a topic.
4. **Count.** Count each topic's papers month by month and see which topics are taking a bigger
   slice of everything published. Using the slice, not the raw count, matters because arXiv as a
   whole grows every year.
5. **Describe.** Claude reads about twenty typical papers from each fast-rising topic, names it,
   writes a short brief, and says which Schmidt Sciences center it relates to.

Nothing on the website updates by itself. You run the pipeline, it fills a small database, and the
website shows what the last run stored.

## Run it locally

```bash
uv venv --python 3.12 .venv
uv pip install -p .venv -r requirements-pipeline.txt
.venv/bin/python manage.py migrate

# download and build (see the options below); the first run takes a while
.venv/bin/python manage.py scout_run --categories cs.AI --pause 10

.venv/bin/python manage.py runserver        # then open http://127.0.0.1:8000
```

The names and briefs are written by the `claude` command-line tool (`claude -p`), so you need to be
logged in to Claude Code. No API key is needed. If `claude` is missing or a call fails, the topic
keeps an automatic keyword label and has no brief.

### Pipeline options

| Option | Default | Meaning |
|---|---|---|
| `--categories` | `cs.AI` | Comma-separated fields. Each is one arXiv category, or several joined with `+`, e.g. `cs.AI,astro-ph.IM+astro-ph.EP`. Each field gets its own topics and growth is measured within it |
| `--months` | `24` | How many complete months to cover |
| `--weeks` | `1` | Weeks per arXiv request. Raise it for small categories to make fewer requests |
| `--pause` | `3` | Seconds between arXiv requests. Use 10 or more to stay clear of rate limits |
| `--papers-per-topic` | `150` | Aim for one topic per this many papers, up to 200 topics in each field |
| `--briefs` | `10` | How many top topics in each field get a brief |
| `--model` | `sonnet` | Model passed to `claude` |
| `--ingest-only` | off | Download papers and stop |
| `--skip-ingest` | off | Rebuild topics from the papers already stored |

Downloads are cached week by week in `data/arxiv/`, and embeddings in `data/embeddings.npz`, so a
run that stops part-way picks up where it left off and rebuilds do not contact arXiv again.

## The pages

- **Front page** (`/`): the fastest-growing topics and a summary by Schmidt Sciences center.
- **Explore** (`/explore`): the ranked list with filters, a topic map, and a chart of each topic's
  papers per month.
- **Connections** (`/connections`): topics joined to the topics most like them, and to the centers,
  in a flat or 3D view.
- **How it works** (`/about`): the explanation above with a worked example from the live data.

## Things to keep in mind

- A topic that barely existed a year ago can show an enormous growth rate. Look at its papers
  before trusting the number.
- Topic boundaries are drawn by an algorithm, so one real research area can be split across two or
  three topics, and topics are redrawn on every rebuild.
- The match to a Schmidt Sciences center is Claude's judgement from the center's published focus.

## API

- `GET /api/clusters?category=&domain=&center=&window=&min_growth=` ranked topics
- `GET /api/clusters/<id>` one topic with monthly counts, papers and related topics
- `GET /api/map` position, size and growth of every topic
- `GET /api/graph` topics and centers as nodes and links
- `GET /api/search?q=` topics and papers matching a keyword

## Tests

```bash
.venv/bin/python manage.py test
```

## Deploy to Heroku

The website only reads the database, so the pipeline never runs on Heroku. You build the data on
your own machine and ship a slimmed copy of the database with the app. `requirements.txt` holds
only what the website needs, which keeps the app far below Heroku's size limit.

```bash
heroku git:remote -a <your-app>
heroku config:set DJANGO_SECRET_KEY="$(python -c 'import secrets; print(secrets.token_urlsafe(50))')"

# make a copy of the database without abstracts (only the pipeline uses them)
sqlite3 db.sqlite3 ".backup deploy.sqlite3"
sqlite3 deploy.sqlite3 "update core_paper set abstract=''; vacuum;"

# push it on a throwaway branch, so the database never goes to GitHub
git checkout -B heroku-deploy
git add -f deploy.sqlite3 && git commit -m "Data for deployment"
git push -f heroku heroku-deploy:main
git checkout -
```

Repeat the second block after each rebuild of the data.

## The videos

`core/static/core/explainer.mp4` and `core/static/core/insights.mp4` are also shown on the How it
works page. `docs/build_video.py` regenerates the first from the live data, and
`docs/build_video.py --insights` the second.
