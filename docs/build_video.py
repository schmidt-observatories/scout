"""Build the narrated videos shown on the How it works page.

    python docs/build_video.py              # the 40-second explainer; needs the site running locally,
                                            # edge-tts, matplotlib and ffmpeg
    python docs/build_video.py --insights   # the 3-minute "what Scout found" video
    python docs/build_video.py --pitch      # the 90-second pitch video, with a worked example
    python docs/build_video.py --preview    # one still per scene in data/video/, no narration

Numbers on screen and in the narration come from the site's API, not from this file. The narration
is spoken by edge-tts (voice en-US-AndrewNeural), which sends the text to Microsoft's speech service.
"""
import argparse
import asyncio
import hashlib
import json
import subprocess
import textwrap
import time
import urllib.request
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import Arc, FancyBboxPatch, Rectangle, Wedge

ROOT = Path(__file__).resolve().parent.parent
WORK = ROOT / "data" / "video"
STATIC = ROOT / "core" / "static" / "core"
INK, SIGNAL, SPARK, MIST = "#0e1a2b", "#2dd4bf", "#fbbf24", "#9db0c4"
PAD, VOICE = 0.6, "en-US-AndrewNeural"
plt.rcParams["font.family"] = ["Helvetica Neue", "Arial", "sans-serif"]


def get(api, path):
    with urllib.request.urlopen(api + path) as r:
        return json.load(r)


def canvas():
    fig = plt.figure(figsize=(19.2, 10.8), dpi=100, facecolor=INK)
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set(xlim=(0, 16), ylim=(0, 9))
    ax.axis("off")
    return fig, ax


def arcs(ax, cx=8, alpha=0.22):
    """The logo's arcs, rising from a point at the bottom."""
    for r in np.arange(1.5, 12, 1.5):
        ax.add_patch(Arc((cx, 0), 2 * r, 2 * r, theta1=0, theta2=180, color=SIGNAL, lw=2, alpha=alpha))


def heading(ax, text, sub=None):
    ax.text(0.9, 8.1, text, color="white", fontsize=44, fontweight="bold", va="top")
    if sub:
        ax.text(0.9, 7.0, sub, color=MIST, fontsize=26, va="top")


def scene_title(ax, p, d):
    arcs(ax)
    ax.add_patch(Wedge((8, 0), 12, 90 - 36 - 70 * (1 - p), 90 - 70 * (1 - p), color=SIGNAL, alpha=0.14))
    ax.add_patch(plt.Circle((8, 0.25), 0.22, color=SIGNAL))
    ax.text(8, 5.3, "scout", color="white", fontsize=150, fontweight="bold", ha="right")
    ax.text(8, 5.3, ".ai", color=SIGNAL, fontsize=150, fontweight="bold", ha="left")
    ax.text(8, 4.1, "Which areas of science are taking off?", color="white", fontsize=40, ha="center", alpha=min(1, 2 * p))


def scene_group(ax, p, d):
    heading(ax, "Read and group", f"{d['papers']:,} papers from arXiv, {d['first']} to {d['last']}")
    rng = np.random.default_rng(3)
    centres = rng.uniform([1.5, 0.9], [14.5, 5.6], (14, 2))
    which = rng.integers(0, 14, 900)
    scattered = rng.uniform([0.5, 0.4], [15.5, 6.1], (900, 2))
    grouped = centres[which] + rng.normal(0, 0.33, (900, 2))
    ease = min(1, p / 0.7) ** 2 * (3 - 2 * min(1, p / 0.7))
    xy = scattered + (grouped - scattered) * ease
    colours = np.where((which % 5 == 0)[:, None], matplotlib.colors.to_rgb(SPARK), matplotlib.colors.to_rgb(SIGNAL))
    grey = np.array(matplotlib.colors.to_rgb("#7e93a8"))
    ax.scatter(xy[:, 0], xy[:, 1], s=34, c=grey + (colours - grey) * ease, alpha=0.9, lw=0)
    if p > 0.75:
        ax.text(15.1, 8.1, f"{d['topics']} topics", color=SPARK, fontsize=44, fontweight="bold", va="top", ha="right")
    ax.text(15.1, 0.25, "Dots are an illustration", color=MIST, fontsize=16, ha="right")


def scene_count(ax, p, d):
    heading(ax, "Count, month by month", d["label"])
    counts, n = d["counts"], len(d["counts"])
    left, width, base, top = 1.2, 13.6 / n, 1.3, 4.6
    shown = int(np.ceil(n * min(1, p / 0.8)))
    for i, c in enumerate(counts[:shown]):
        ax.add_patch(Rectangle((left + i * width + 0.06, base), width - 0.12, top * c / max(counts), color=SIGNAL if i < n - 3 else SPARK))
    ax.plot([left, left + 13.6], [base, base], color="white", lw=2)
    ax.text(left, base - 0.5, d["months"][0], color=MIST, fontsize=22)
    ax.text(left + 13.6, base - 0.5, d["months"][-1], color=MIST, fontsize=22, ha="right")
    ax.text(left + 6.8, base - 0.5, "Papers per month", color=MIST, fontsize=22, ha="center")
    if p > 0.5:
        ax.text(left + 12 * width, base + 0.5 + top * d["then"] / max(counts), f"about {d['then']} a month", color="white",
                fontsize=26, ha="center")
    if p > 0.85:
        ax.text(left + 13.4, base + top + 0.25, f"about {d['now']} a month", color=SPARK, fontsize=30, fontweight="bold", ha="right")


def scene_brief(ax, p, d):
    heading(ax, "Describe and connect")
    ax.add_patch(FancyBboxPatch((0.9, 0.7), 14.2, 5.9, boxstyle="round,pad=0,rounding_size=0.25", color="white"))
    ax.text(1.4, 6.05, d["label"], color=INK, fontsize=32, fontweight="bold", va="top")
    lines = textwrap.wrap(d["brief"], 86)[:7]
    text = "\n".join(lines)
    ax.text(1.4, 4.55, text[:int(len(text) * min(1, p / 0.75))], color=INK, fontsize=23, va="top", linespacing=1.45,
            family="serif")
    if d["center"] and p > 0.4:
        ax.text(1.4, 5.15, f" {d['center']} ", color="white", fontsize=21, va="center",
                bbox=dict(boxstyle="round,pad=0.35", fc=INK, ec="none"))
    ax.text(15.1, 0.25, "Brief written by Claude", color=MIST, fontsize=16, ha="right")


def scene_close(ax, p, d):
    arcs(ax)
    for i, (x, y, name, colour) in enumerate([(4.2, 5.6, "Ranked list", SPARK), (8, 6.9, "Topic map", SIGNAL),
                                              (11.8, 5.6, "Connections", SIGNAL)]):
        if p > 0.15 + 0.2 * i:
            ax.add_patch(plt.Circle((x, y), 0.2, color=colour))
            ax.text(x, y - 0.75, name, color="white", fontsize=34, fontweight="bold", ha="center")
    ax.text(8, 2.6, "See what is emerging", color="white", fontsize=54, fontweight="bold", ha="center")
    ax.text(8, 1.5, "scout", color=MIST, fontsize=34, fontweight="bold", ha="right")
    ax.text(8, 1.5, ".ai", color=SIGNAL, fontsize=34, fontweight="bold", ha="left")


def scenes(d):
    return [
        ("title", scene_title, "Thousands of papers appear every week. Scout shows which areas of science are taking off."),
        ("group", scene_group, f"It reads two years of arXiv preprints, about {round(d['papers'] / 1000)} thousand papers, "
                               f"and groups papers on the same subject into {d['topics']} topics."),
        ("count", scene_count, f"Then it counts each topic month by month. This one went from about {d['then']} papers a month "
                               f"to about {d['now']} in a year."),
        ("brief", scene_brief, "Claude writes a short brief on the fastest-rising topics, and links each one to a "
                               "Schmidt Sciences center."),
        ("close", scene_close, "Explore the list, the map, and the connections, and see what is emerging."),
    ]


# ---- the 3-minute "what Scout found" video -------------------------------------------------

WATCH = ("audit", "diagnos", "monitor", "verif", "failure")  # topics about checking AI systems
pct = lambda g: f"{'+' if g >= 0 else '−'}{abs(g):.0%}"
say_pct = lambda g: f"{'plus' if g >= 0 else 'minus'} {abs(g) * 100:.0f} percent"


def bars(ax, counts, months, p=1, base=1.3, top=4.4, hot=3, span=13.6):
    """Monthly bars across the lower part of the frame, revealed left to right, the last `hot` months in amber."""
    n, left = len(counts), 1.2
    width = span / n
    for i, c in enumerate(counts[:int(np.ceil(n * min(1, p / 0.8)))]):
        ax.add_patch(Rectangle((left + i * width + 0.06, base), width - 0.12, top * c / (max(counts) or 1), color=SIGNAL if i < n - hot else SPARK))
    ax.plot([left, left + span], [base, base], color="white", lw=2)
    ax.text(left, base - 0.5, months[0], color=MIST, fontsize=22)
    ax.text(left + span, base - 0.5, months[-1], color=MIST, fontsize=22, ha="right")
    ax.text(left + span / 2, base - 0.5, "Papers per month", color=MIST, fontsize=22, ha="center")


def ranked(ax, rows, p, top=6.6, step=0.62, scale=None):
    """A list of (label, growth, highlighted) with a bar for each, revealed one by one."""
    scale = scale or max(abs(g) for _, g, _ in rows)
    for i, (label, g, lit) in enumerate(rows[:int(np.ceil(len(rows) * min(1, p / 0.7)))]):
        y = top - i * step
        ax.text(0.9, y, label if len(label) < 52 else label[:50] + "…", color="white" if lit else MIST, fontsize=23, va="center")
        ax.add_patch(Rectangle((9.6, y - 0.16), 4.2 * abs(g) / scale, 0.32, color=SPARK if lit else (SIGNAL if g >= 0 else "#62768e")))
        ax.text(15.1, y, pct(g), color="white", fontsize=23, va="center", ha="right")


def i_title(ax, p, d):
    arcs(ax)
    ax.add_patch(plt.Circle((8, 0.25), 0.22, color=SIGNAL))
    ax.text(8, 5.4, "What Scout found", color="white", fontsize=96, fontweight="bold", ha="center")
    ax.text(8, 4.2, f"{d['papers']:,} papers, {d['first']} to {d['last']}", color=MIST, fontsize=36, ha="center")


def i_volume(ax, p, d):
    heading(ax, "1. The flood is rising", "All papers in the fields Scout tracks")
    bars(ax, d["totals"], d["months"], p)
    if p > 0.85:
        ax.text(1.2, 6.2, f"about {d['vol_then']:,} a month", color="white", fontsize=28)
        ax.text(14.8, 6.2, f"about {d['vol_now']:,} a month", color=SPARK, fontsize=30, fontweight="bold", ha="right")


def i_top(ax, p, d):
    t = d["top"]
    heading(ax, "2. The fastest riser", t["label"])
    bars(ax, t["counts"], d["months"], p)
    if p > 0.85:
        ax.text(14.8, 6.2, f"about {t['then']} a month a year ago, about {t['now']} now", color=SPARK, fontsize=30, fontweight="bold", ha="right")


def i_wave(ax, p, d):
    heading(ax, "3. It is a wave, not one topic", f"The ten fastest-rising topics. {d['wave']} are about checking AI systems.")
    ranked(ax, [(t["label"], t["growth"], t["watch"]) for t in d["top10"]], p, top=6.2, step=0.56)


def i_second(ax, p, d):
    t = d["second"]
    heading(ax, "4. Agents that learn from experience", t["label"])
    bars(ax, t["counts"], d["months"], p)
    if p > 0.85:
        ax.text(14.8, 6.2, f"about {t['then']} a month a year ago, about {t['now']} now", color=SPARK, fontsize=30, fontweight="bold", ha="right")


def i_map(ax, p, d):
    heading(ax, "5. New areas form as islands" if d["islands"] else "5. Where the fast risers sit",
            f"All {d['topics']} topics. Amber: share at least doubling each year.")
    xy = np.array([(t["x"], t["y"]) for t in d["all"]])
    lo, hi = xy.min(0), xy.max(0)
    pos = (xy - lo) / (hi - lo) * [13.6, 5.4] + [1.2, 0.6]
    hot = np.array([t["growth"] >= 1 for t in d["all"]])
    size = np.array([t["recent"] for t in d["all"]]) / 2.2
    ax.scatter(pos[~hot, 0], pos[~hot, 1], s=size[~hot], color="#62768e", alpha=0.7, lw=0)
    ax.scatter(pos[hot, 0], pos[hot, 1], s=size[hot], color=SPARK, alpha=min(1, p / 0.5), lw=0)


def i_cooling(ax, p, d):
    heading(ax, "6. Most topics are losing share", f"{d['shrinking']} of {d['topics']} topics have a shrinking slice of the whole")
    ranked(ax, [(t["label"], t["growth"], False) for t in d["bottom"]], p, top=5.9, step=0.75, scale=1)
    ax.text(0.9, 0.5, "A shrinking share means slower growth than the field, not necessarily fewer papers", color=MIST, fontsize=20)


def i_robots(ax, p, d):
    heading(ax, "7. Beyond core AI", "The fastest-rising topics in other fields")
    ranked(ax, [(t["label"], t["growth"], False) for t in d["other"]], p, top=5.9, step=0.75)


def i_astro(ax, p, d):
    heading(ax, "8. Astronomy moves at a different pace", f"The fastest-rising of {d['n_astro']} astronomy topics")
    ranked(ax, [(t["label"], t["growth"], i == 0) for i, t in enumerate(d["astro"])], p, top=5.9, step=0.75)
    ax.text(0.9, 0.5, "Measured against a total dominated by AI papers, so these rates look lower than they would on their own",
            color=MIST, fontsize=20)


def i_centers(ax, p, d):
    heading(ax, "9. Linked to Schmidt Sciences centers", "Topics matched to each center by Claude")
    peak = max(n for _, n in d["centers"]) or 1
    for i, (name, n) in enumerate(d["centers"][:int(np.ceil(5 * min(1, p / 0.6)))]):
        y = 5.9 - i * 0.95
        ax.text(0.9, y, name, color="white", fontsize=28, va="center")
        ax.add_patch(Rectangle((7.2, y - 0.2), max(0.03, 6.4 * n / peak), 0.4, color=SIGNAL))
        ax.text(15.1, y, f"{n} topic{'' if n == 1 else 's'}", color="white", fontsize=28, va="center", ha="right")


def i_close(ax, p, d):
    arcs(ax)
    ax.text(8, 5.6, "A shortlist, not a verdict", color="white", fontsize=72, fontweight="bold", ha="center")
    for i, line in enumerate(["Topic boundaries are drawn by an algorithm", "A huge rate can come from a tiny start",
                              "Open the topics and read the papers"]):
        if p > 0.2 + 0.2 * i:
            ax.text(8, 4.2 - i * 0.8, line, color=MIST, fontsize=34, ha="center")
    ax.text(8, 1.0, "scout", color=MIST, fontsize=34, fontweight="bold", ha="right")
    ax.text(8, 1.0, ".ai", color=SIGNAL, fontsize=34, fontweight="bold", ha="left")


def insight_scenes(d):
    t, s2, a, cool, other = d["top"], d["second"], d["astro"], d["bottom"], d["other"]
    first = lambda text: text.split(". ")[0].rstrip(".") + "."
    counted = ", ".join(f"{n} to {name.replace('&', 'and')}" for name, n in d["centers"] if n)
    none = [name for name, n in d["centers"] if not n]
    return [
        ("i_title", i_title, f"Scout read about {round(d['papers'] / 1000)} thousand papers from the last two years. Here is what it found."),
        ("i_volume", i_volume, f"First, the flood is rising. Two years ago these fields produced about {d['vol_then']:,} papers a month. "
                               f"Now it is about {d['vol_now']:,}. That is why Scout ranks topics by their share of all papers, not by raw counts. "
                               "A topic has to grow faster than everything around it to stand out."),
        ("i_top", i_top, f"Second, the fastest riser. The topic is {t['label']}. A year ago it had about {t['then']} papers a month. "
                         f"Now it has about {t['now']}. Claude's brief on it begins: {first(t['brief'])}"),
        ("i_wave", i_wave, f"Third, this is a wave, not a single topic. {d['wave']} of the ten fastest-rising topics are about auditing, diagnosing, "
                           "or monitoring A I systems. The briefs point to one driver: A I agents are being given longer tasks, "
                           "and researchers need ways to check their work."),
        ("i_second", i_second, f"Fourth, a second example. {s2['label']} went from about {s2['then']} papers a month to about {s2['now']}. "
                               f"The brief begins: {first(s2['brief'])}"),
        ("i_map", i_map, (f"Fifth, new areas form as islands. On Scout's map of all {d['topics']} topics, the {d['doubling']} topics whose share is at least "
                          "doubling each year, shown in amber, mostly sit next to each other." if d["islands"] else
                          f"Fifth, where the fast risers sit. On Scout's map of all {d['topics']} topics, the {d['doubling']} topics whose share is at least "
                          "doubling each year, shown in amber, are spread across several regions.")),
        ("i_cooling", i_cooling, f"Sixth, most topics are losing share. {d['shrinking']} of {d['topics']} have a shrinking slice of the whole. "
                                 f"Among the steepest are {cool[0]['label']}, and {cool[1]['label']}. "
                                 "A shrinking share means slower growth than the field. It does not have to mean fewer papers."),
        ("i_robots", i_robots, f"Seventh, beyond core A I. The fastest-rising topic in another field is {other[0]['label']}, "
                               f"at {say_pct(other[0]['growth'])} a year, followed by {other[1]['label']}."),
        ("i_astro", i_astro, f"Eighth, astronomy moves at a different pace. The fastest-rising astronomy topic is {a[0]['label']}, "
                             f"at {say_pct(a[0]['growth'])} a year, followed by {a[1]['label']}. One caution. Astronomy topics are measured "
                             "against a total dominated by A I papers, so their rates look lower than they would on their own."),
        ("i_centers", i_centers, f"Ninth, each topic is linked to a Schmidt Sciences center where there is a real connection. {counted[0].upper() + counted[1:]}."
                                 + (f" {' and '.join(none)} {'has' if len(none) == 1 else 'have'} none yet, because no papers from {'that field' if len(none) == 1 else 'those fields'} are loaded." if none else "")),
        ("i_close", i_close, "Treat all of this as a shortlist, not a verdict. Topic boundaries are drawn by an algorithm, and a huge rate can come "
                             "from a tiny start. Open the topics, read the papers, and see what is emerging."),
    ]


def insight_data(api, listing):
    topics = get(api, "/api/clusters?min_growth=-100000")["clusters"]
    run_ = listing["run"]

    def with_counts(t):
        c = get(api, f"/api/clusters/{t['id']}")
        return {**t, "counts": c["counts"], "then": round(sum(c["counts"][-12:-9]) / 3), "now": round(sum(c["counts"][-3:]) / 3),
                "totals": c["totals"], "months": c["months"]}

    briefed = [t for t in topics if t["brief"]]
    top, second = with_counts(briefed[0]), with_counts(briefed[1])
    for t in topics:
        t["watch"] = any(w in t["label"].lower() for w in WATCH)
    xy = np.array([(t["x"], t["y"]) for t in topics])
    hot = np.array([t["growth"] >= 1 for t in topics])
    dist = np.linalg.norm(xy[:, None] - xy[None], axis=2) + np.eye(len(topics)) * 1e9
    near_hot = hot[dist.argsort(1)[:, :3]].any(1)[hot].mean() if hot.any() else 0  # hot topics with a hot topic among their 3 nearest
    astro = [t for t in topics if t["domain"] == "astronomy"]
    centers = ["AI & Advanced Computing", "Astrophysics & Space", "Biosciences", "Climate", "Science Systems"]
    return {**run_, "top": top, "second": second, "totals": top["totals"], "months": top["months"],
            "vol_then": int(round(sum(top["totals"][:3]) / 3, -2)), "vol_now": int(round(sum(top["totals"][-3:]) / 3, -2)),
            "top10": topics[:10], "wave": sum(t["watch"] for t in topics[:10]), "all": topics, "doubling": int(hot.sum()),
            "islands": near_hot >= 0.6, "shrinking": sum(t["growth"] < 0 for t in topics), "bottom": topics[::-1][:5],
            "other": [t for t in topics if t["domain"] not in ("core AI", "astronomy")][:5], "astro": astro[:5], "n_astro": len(astro),
            "centers": [(n, sum(any(m["center"] == n for m in t["centers"]) for t in topics)) for n in centers]}


# ---- the 90-second pitch video ---------------------------------------------------------------

PANEL = "#16263b"
STEPS = [("Collect", "every new\narXiv paper"), ("Read", "place each on a\nmap of ideas"), ("Group", "neighbours\nbecome topics"),
         ("Count", "share of all papers,\nmonth by month"), ("Describe", "Claude briefs\nwhat is rising")]


def ramp(p, a, b):
    """0 before a, 1 after b, smooth in between."""
    t = float(np.clip((p - a) / (b - a), 0, 1))
    return t * t * (3 - 2 * t)


def box(ax, x, y, w, h, fc=PANEL, ec=SIGNAL, alpha=1.0, ls="-"):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0,rounding_size=0.18", fc=fc, ec=ec, lw=2.5, alpha=alpha, ls=ls))


def arrow(ax, x0, y0, x1, y1, colour=MIST, alpha=1.0, ls="-", bend=0.0):
    ax.annotate("", (x1, y1), (x0, y0), arrowprops=dict(arrowstyle="-|>", color=colour, lw=3, alpha=alpha, ls=ls, mutation_scale=28,
                                                        connectionstyle=f"arc3,rad={bend}"))


def logo(ax, y, size, colour="white"):
    ax.text(8, y, "scout", color=colour, fontsize=size, fontweight="bold", ha="right")
    ax.text(8, y, ".ai", color=SIGNAL, fontsize=size, fontweight="bold", ha="left")


def p_title(ax, p, d):
    arcs(ax)
    rng = np.random.default_rng(1)
    x, y, hot = rng.uniform(0.3, 15.7, 320), (rng.uniform(0, 9, 320) + rng.uniform(1, 3, 320) * p * 1.5) % 9, rng.random(320) < 0.06
    clear = ~((abs(x - 8) < 6.2) & (y > 3.4) & (y < 7.2))  # keep the papers drifting past off the wording
    ax.scatter(x[clear & ~hot], y[clear & ~hot], s=20, color=MIST, alpha=0.4, lw=0)
    ax.scatter(x[clear & hot], y[clear & hot], s=40 + 160 * ramp(p, 0.4, 0.8), color=SPARK, alpha=0.3 + 0.7 * ramp(p, 0.4, 0.8), lw=0)
    ax.add_patch(Wedge((8, 0), 12, 90 - 36 - 70 * (1 - p), 90 - 70 * (1 - p), color=SIGNAL, alpha=0.14))
    ax.add_patch(plt.Circle((8, 0.25), 0.22, color=SIGNAL))
    logo(ax, 5.3, 150)
    ax.text(8, 4.1, "Find the next big field, early", color="white", fontsize=44, ha="center", alpha=ramp(p, 0.45, 0.75))


def p_flood(ax, p, d):
    heading(ax, "The flood is rising", "Papers per month in the fields Scout tracks")
    bars(ax, d["totals"], d["months"], p, top=4.0)
    shown = int(np.ceil(len(d["totals"]) * min(1, p / 0.8)))
    ax.text(15.1, 8.1, f"{sum(d['totals'][:shown]):,}", color=SPARK, fontsize=64, fontweight="bold", va="top", ha="right")
    ax.text(15.1, 6.95, "papers in two years", color=MIST, fontsize=24, va="top", ha="right")
    if p > 0.85:
        ax.text(1.2, 4.3, f"about {d['vol_then']:,} a month", color="white", fontsize=28)
        ax.text(14.8, 5.6, f"about {d['vol_now']:,} a month", color=SPARK, fontsize=30, fontweight="bold", ha="right")


def icon(ax, i, cx, cy, a):
    """A small drawing for each pipeline step, centred on (cx, cy)."""
    rng = np.random.default_rng(7)
    if i == 0:  # a stack of pages
        for k in range(3):
            x, y = cx - 0.55 + 0.14 * k, cy - 0.45 - 0.1 * k + 0.2
            ax.add_patch(Rectangle((x, y), 0.85, 1.0, fc=PANEL, ec=SIGNAL, lw=2, alpha=a))
        for k in range(4):
            ax.plot([x + 0.14, x + 0.71 - 0.2 * (k == 3)], [y + 0.8 - 0.2 * k] * 2, color=MIST, lw=3, alpha=a)
    elif i == 1:  # one paper placed among the others
        pts = rng.uniform(-1, 1, (30, 2)) * [0.85, 0.6]
        ax.scatter(cx + pts[:, 0], cy + pts[:, 1], s=26, color="#62768e", alpha=a, lw=0)
        ax.scatter([cx + 0.2], [cy + 0.1], s=150, color=SPARK, alpha=a, lw=0)
        ax.add_patch(plt.Circle((cx + 0.2, cy + 0.1), 0.26, fc="none", ec=SPARK, lw=2, alpha=a))
    elif i == 2:  # clumps
        for (dx, dy), colour in zip([(-0.5, 0.25), (0.45, 0.3), (0.05, -0.35)], [SIGNAL, SIGNAL, SPARK]):
            pts = rng.normal(0, 0.14, (12, 2))
            ax.scatter(cx + dx + pts[:, 0], cy + dy + pts[:, 1], s=30, color=colour, alpha=a, lw=0)
    elif i == 3:  # rising bars
        for k, h in enumerate([0.15, 0.2, 0.18, 0.3, 0.45, 0.7, 1.1]):
            ax.add_patch(Rectangle((cx - 0.8 + 0.23 * k, cy - 0.55), 0.17, h, color=SIGNAL if k < 5 else SPARK, alpha=a))
    else:  # a written brief
        for k, w in enumerate([0.9, 1.5, 1.5, 1.1]):
            ax.plot([cx - 0.75, cx - 0.75 + w], [cy + 0.42 - 0.28 * k] * 2, color=SPARK if k == 0 else MIST, lw=5 if k == 0 else 3,
                    alpha=a, solid_capstyle="round")


def p_pipe(ax, p, d):
    heading(ax, "So Scout reads them all", "From raw papers to what is rising, in five steps")
    w, gap, y, h = 2.5, 0.45, 2.5, 3.3
    for i, (name, note) in enumerate(STEPS):
        a = ramp(p, 0.16 + 0.15 * i, 0.26 + 0.15 * i)
        if not a:
            continue
        x = 0.85 + i * (w + gap)
        box(ax, x, y, w, h, ec=SPARK if i == 4 else SIGNAL, alpha=a)
        ax.text(x + 0.22, y + h - 0.2, str(i + 1), color=MIST, fontsize=22, fontweight="bold", va="top", alpha=a)
        icon(ax, i, x + w / 2, y + 2.0, a)
        ax.text(x + w / 2, y + 0.35, name, color="white", fontsize=32, fontweight="bold", ha="center", alpha=a)
        ax.text(x + w / 2, y - 0.3, note, color=MIST, fontsize=22, ha="center", va="top", alpha=a, linespacing=1.3)
        if i:
            arrow(ax, x - gap - 0.02, y + h / 2, x + 0.04, y + h / 2, colour="white", alpha=a)


def p_map(ax, p, d):
    heading(ax, "A living map of science", f"{d['papers']:,} papers, {d['topics']} topics. Each dot is a topic.")
    xy = np.array([(t["x"], t["y"]) for t in d["all"]])
    lo, hi = xy.min(0), xy.max(0)
    pos = (xy - lo) / (hi - lo) * [13.2, 5.0] + [1.4, 0.7]
    start = np.random.default_rng(2).uniform([0.5, 0.4], [15.5, 6.2], pos.shape)
    cur = start + (pos - start) * ramp(p, 0, 0.4)
    hot = np.array([t["growth"] >= 1 for t in d["all"]])
    size = np.array([t["recent"] for t in d["all"]]) / 1.6
    glow = ramp(p, 0.5, 0.75)
    grey, amber = np.array(matplotlib.colors.to_rgb("#62768e")), np.array(matplotlib.colors.to_rgb(SPARK))
    ax.scatter(cur[~hot, 0], cur[~hot, 1], s=size[~hot], color=SIGNAL, alpha=0.45, lw=0)
    ax.scatter(cur[hot, 0], cur[hot, 1], s=size[hot] * (1 + 0.5 * glow), color=[grey + (amber - grey) * glow], alpha=0.95, lw=0)
    if glow:
        ax.text(15.1, 8.1, f"{d['doubling']} topics", color=SPARK, fontsize=44, fontweight="bold", va="top", ha="right", alpha=glow)
        ax.text(15.1, 7.25, "at least doubling their share each year", color=SPARK, fontsize=22, va="top", ha="right", alpha=glow)
    a = ramp(p, 0.85, 0.95)
    if a:
        x, y = cur[[t["id"] for t in d["all"]].index(d["top"]["id"])]
        ax.add_patch(plt.Circle((x, y), 0.45, fc="none", ec="white", lw=3, alpha=a))
        ax.text(x + 0.65, y, "AI judges", color="white", fontsize=28, fontweight="bold", va="center", alpha=a)


def p_judge(ax, p, d):
    heading(ax, "One example: AI judges", "AI systems now grade the work of other AI systems")
    for x, name, role, colour, a in [(0.9, "AI agent", "does the work", SIGNAL, ramp(p, 0.04, 0.12)),
                                     (9.9, "AI judge", "grades the work", SPARK, ramp(p, 0.12, 0.2))]:
        box(ax, x, 3.9, 2.8, 1.6, ec=colour, alpha=a)
        ax.text(x + 1.4, 4.9, name, color="white", fontsize=32, fontweight="bold", ha="center", va="center", alpha=a)
        ax.text(x + 1.4, 4.3, role, color=MIST, fontsize=20, ha="center", va="center", alpha=a)
    a = ramp(p, 0.32, 0.4)
    if a:
        arrow(ax, 3.8, 4.7, 4.65, 4.7, colour="white", alpha=a)
        box(ax, 4.7, 3.7, 4.2, 2.0, fc="white", ec="white", alpha=a)
        ax.text(4.95, 5.4, "THE AGENT'S REPORT", color="#62768e", fontsize=15, fontweight="bold", va="center", alpha=a)
        ax.text(6.8, 4.5, "“Done. All 12\ntests pass.”", color=INK, fontsize=28, family="serif", ha="center", va="center", alpha=a)
        arrow(ax, 9.0, 4.7, 9.85, 4.7, colour="white", alpha=a)
    a = ramp(p, 0.56, 0.64)
    if a:
        arrow(ax, 12.8, 4.7, 13.5, 4.7, colour="white", alpha=a)
        ax.add_patch(plt.Circle((14.45, 4.7), 0.85, color=SIGNAL, alpha=a))
        ax.text(14.45, 4.7, "PASS", color=INK, fontsize=30, fontweight="bold", ha="center", va="center", alpha=a)
    a = ramp(p, 0.68, 0.76)
    if a:
        box(ax, 4.7, 1.0, 4.2, 1.6, ec=MIST, alpha=a, ls="--")
        ax.text(4.95, 2.3, "THE EVIDENCE: TEST LOG", color=MIST, fontsize=15, fontweight="bold", va="center", alpha=a)
        ax.text(6.8, 1.6, "3 of 12 tests failed", color="white", fontsize=28, ha="center", va="center", alpha=a)
    a = ramp(p, 0.8, 0.9)
    if a:
        arrow(ax, 9.0, 1.8, 11.3, 3.8, colour=SPARK, alpha=a, ls="--", bend=0.25)
        ax.text(11.2, 1.8, "Did the judge check this?", color=SPARK, fontsize=28, fontweight="bold", va="center", alpha=a)
    ax.text(15.1, 0.25, "Illustration", color=MIST, fontsize=16, ha="right")


def p_rise(ax, p, d):
    t = d["top"]
    heading(ax, "Can we trust the judge?", t["label"])
    counts, n = t["counts"], len(t["counts"])
    bars(ax, counts, d["months"], p * 0.8 / 0.55, top=3.4, span=8.2)
    if p > 0.4:
        ax.text(1.2 + 12.5 * 8.2 / n, 1.3 + 0.35 + 3.4 * t["then"] / max(counts), f"about {t['then']} a month", color="white", fontsize=24, ha="center")
    if p > 0.6:
        ax.text(9.4, 5.0, f"about {t['now']} a month", color=SPARK, fontsize=28, fontweight="bold", ha="right")
    a = ramp(p, 0.7, 0.8)
    ax.text(1.2, 5.3, f"{round(t['now'] / max(1, t['then']))}× in a year", color=SPARK, fontsize=56, fontweight="bold", va="center", alpha=a)
    ax.text(10.1, 6.35, "PAPERS IN THIS TOPIC", color=MIST, fontsize=15, fontweight="bold")
    for i, paper in enumerate(sorted(t["papers"], key=lambda q: "judge" not in q["title"].lower())[:3]):
        a = ramp(p, 0.3 + 0.15 * i, 0.4 + 0.15 * i)
        if a:
            y = 4.6 - 1.65 * i + 0.3 * (1 - a)
            box(ax, 10.1, y, 5.0, 1.5, ec="#2a3f58", alpha=a)
            ax.text(10.35, y + 1.3, "\n".join(textwrap.wrap(paper["title"], 33, max_lines=3, placeholder="…")), color="white", fontsize=23,
                    va="top", alpha=a, linespacing=1.3)
            ax.text(14.9, y + 0.12, f"arXiv:{paper['id']}", color=SIGNAL, fontsize=13, ha="right", alpha=a)


def p_connect(ax, p, d):
    t = d["top"]
    match = t["centers"][0] if t["centers"] else {"center": "", "program": ""}
    heading(ax, "Described and connected", "Claude writes the brief and links it to the program that should care")
    box(ax, 0.9, 0.7, 8.7, 5.7, fc="white", ec="white")
    ax.text(1.3, 6.05, t["label"], color=INK, fontsize=27, fontweight="bold", va="top")
    text = "\n".join(textwrap.wrap(t["brief"], 58, max_lines=12, placeholder="…"))
    ax.text(1.3, 5.25, text[:int(len(text) * min(1, p / 0.6))], color=INK, fontsize=22, va="top", linespacing=1.4, family="serif")
    names = sorted((name for name, _ in d["centers"]), key=lambda name: name == match["center"])
    ax.text(10.6, 6.35, "SCHMIDT SCIENCES CENTERS", color=MIST, fontsize=15, fontweight="bold")
    for i, name in enumerate(names):
        lit = ramp(p, 0.55, 0.65) if name == match["center"] else 0
        y = 5.4 - 0.78 * i
        box(ax, 10.6, y, 4.5, 0.6, ec=SIGNAL if lit else "#2a3f58", fc=PANEL)
        ax.text(12.85, y + 0.3, name, color="white" if lit else "#62768e", fontsize=21, ha="center", va="center",
                fontweight="bold" if lit else "normal")
        if lit:
            arrow(ax, 9.65, y + 0.3, 10.55, y + 0.3, colour=SIGNAL, alpha=lit)
    a = ramp(p, 0.72, 0.82)
    if a and match["program"]:
        arrow(ax, 12.85, 5.4 - 0.78 * 4 - 0.02, 12.85, 1.45, colour=SPARK, alpha=a)
        box(ax, 10.6, 0.7, 4.5, 0.7, fc=SPARK, ec=SPARK, alpha=a)
        ax.text(12.85, 1.05, match["program"], color=INK, fontsize=20, fontweight="bold", ha="center", va="center", alpha=a)


def p_close(ax, p, d):
    arcs(ax)
    ax.add_patch(plt.Circle((8, 0.25), 0.22, color=SIGNAL))
    ax.text(8, 6.6, "See the next field", color="white", fontsize=92, fontweight="bold", ha="center", va="center")
    ax.text(8, 5.3, "while it is still forming", color=SPARK, fontsize=60, fontweight="bold", ha="center", va="center", alpha=ramp(p, 0.2, 0.45))
    for i, (big, small) in enumerate([(f"{d['papers']:,}", "papers read"), (d["topics"], "topics mapped"), (d["doubling"], "doubling each year")]):
        a = ramp(p, 0.4 + 0.12 * i, 0.55 + 0.12 * i)
        ax.text(3.6 + 4.4 * i, 3.4, big, color="white", fontsize=50, fontweight="bold", ha="center", alpha=a)
        ax.text(3.6 + 4.4 * i, 2.75, small, color=MIST, fontsize=24, ha="center", alpha=a)
    logo(ax, 1.2, 44)


def pitch_scenes(d):
    t = d["top"]
    program = t["centers"][0]["program"].replace("AI", "A I") if t["centers"] else ""
    return [
        ("p_title", p_title, "Every week, thousands of new research papers appear. Somewhere in that flood, the next big field is being born. "
                             "Scout finds it."),
        ("p_flood", p_flood, f"Two years ago, the fields Scout tracks produced about {d['vol_then']:,} papers a month. "
                             f"Today it is about {d['vol_now']:,}. No one can read that."),
        ("p_pipe", p_pipe, "So Scout reads them all. It collects every paper, reads each abstract, groups papers into topics, "
                           "counts them month by month, and asks Claude to describe what is rising."),
        ("p_map", p_map, f"The result is a living map of science. About {round(d['papers'] / 1000)} thousand papers, {d['topics']} topics. "
                         f"The {d['doubling']} in amber are at least doubling their share every year."),
        ("p_judge", p_judge, "Here is one. Today, A I systems grade the work of other A I systems. Say an agent writes code, and reports "
                             "that all 12 tests pass. An A I judge reads the report and says: pass. But the test log shows 3 failures. "
                             "Did the judge check the evidence, or just trust a confident answer?"),
        ("p_rise", p_rise, f"A year ago, about {t['then']} papers a month asked that question. Now it is about {t['now']}. "
                           f"That is {round(t['now'] / max(1, t['then']))} times more in a single year, "
                           "the fastest-rising topic on Scout's map."),
        ("p_connect", p_connect, "Claude reads the papers, writes a short brief, and links the topic to the Schmidt Sciences program that "
                                 f"should care." + (f" Here, the {program}." if program else "")),
        ("p_close", p_close, "Scout is a head start, not a verdict. Open the map, read the papers, and see the next field while it is still forming."),
    ]


# ---- shared rendering ----------------------------------------------------------------------

def run(*cmd):
    return subprocess.run(cmd, check=True, capture_output=True, text=True).stdout


def render(scene_list, d, stem, fps):
    """Narrate each scene, draw its frames, and write <stem>.mp4 plus subtitles and the script."""
    import edge_tts
    frame, t, srt, wavs = 0, 0.0, [], []
    frames = WORK / f"frames_{stem}"
    frames.mkdir(exist_ok=True)
    for f in frames.glob("*.png"):
        f.unlink()
    for i, (name, draw, text) in enumerate(scene_list):
        mp3 = WORK / f"{name}_{hashlib.md5((VOICE + text).encode()).hexdigest()[:8]}.mp3"
        for attempt in range(6):  # the speech service sometimes returns nothing; an empty file must not be cached
            if mp3.exists() and mp3.stat().st_size:
                break
            mp3.unlink(missing_ok=True)
            try:
                asyncio.run(edge_tts.Communicate(text, VOICE).save(str(mp3)))
            except edge_tts.exceptions.NoAudioReceived:
                if attempt == 5:
                    raise
                time.sleep(10)
        spoken = float(run("ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(mp3)))
        n = round((spoken + PAD) * fps)
        wav = WORK / f"{name}.wav"
        run("ffmpeg", "-y", "-i", str(mp3), "-af", "apad", "-t", f"{n / fps:.3f}", "-ar", "44100", "-ac", "2", str(wav))
        wavs.append(wav)
        for k in range(n):
            fig, ax = canvas()
            draw(ax, min(1, k / max(1, n - 1.5 * fps)), d)  # the build finishes 1.5 s before the scene ends
            edge, fade = min(k, n - 1 - k), round(0.2 * fps)  # a short fade through the background between scenes
            if edge < fade:
                ax.add_patch(Rectangle((0, 0), 16, 9, color=INK, alpha=1 - (edge + 1) / (fade + 1), zorder=99))
            fig.savefig(frames / f"{frame:05d}.png")
            plt.close(fig)
            frame += 1
        stamp = lambda s: f"{int(s // 3600):02d}:{int(s // 60 % 60):02d}:{s % 60:06.3f}".replace(".", ",")
        srt.append(f"{i + 1}\n{stamp(t)} --> {stamp(t + spoken)}\n{text}\n")
        t += n / fps
    (WORK / f"audio_{stem}.txt").write_text("".join(f"file '{w}'\n" for w in wavs))
    run("ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(WORK / f"audio_{stem}.txt"), "-c", "copy", str(WORK / f"audio_{stem}.wav"))
    out = STATIC / f"{stem}.mp4"
    run("ffmpeg", "-y", "-framerate", str(fps), "-i", str(frames / "%05d.png"), "-i", str(WORK / f"audio_{stem}.wav"),
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-r", "30", "-crf", "23", "-c:a", "aac", "-b:a", "128k",
        "-movflags", "+faststart", "-shortest", str(out))
    (ROOT / "docs" / f"{stem}.srt").write_text("\n".join(srt))
    (ROOT / "docs" / f"{stem}_narration.md").write_text(
        f"# Scout {stem} narration\n\n" + "\n\n".join(f"**{name}.** {text}" for name, _, text in scene_list) + "\n")
    print(f"{out} ({t:.1f} s)")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--api", default="http://localhost:8765")
    ap.add_argument("--preview", action="store_true")
    ap.add_argument("--at", type=float, default=1, help="with --preview, how far through each scene's build (0 to 1)")
    ap.add_argument("--insights", action="store_true", help='build the 3-minute "what Scout found" video')
    ap.add_argument("--pitch", action="store_true", help="build the 90-second pitch video")
    a = ap.parse_args()
    WORK.mkdir(parents=True, exist_ok=True)

    listing = get(a.api, "/api/clusters")
    if a.insights or a.pitch:
        d = insight_data(a.api, listing)
        scene_list, stem, fps = (pitch_scenes(d), "pitch", 15) if a.pitch else (insight_scenes(d), "insights", 5)
    else:
        top = next(c for c in listing["clusters"] if c["brief"])
        detail = get(a.api, f"/api/clusters/{top['id']}")
        counts = detail["counts"]
        d = {**listing["run"], "label": top["label"], "brief": top["brief"], "counts": counts, "months": detail["months"],
             "then": round(sum(counts[-12:-9]) / 3), "now": round(sum(counts[-3:]) / 3),
             "center": top["centers"][0]["center"] if top["centers"] else ""}
        scene_list, stem, fps = scenes(d), "explainer", 10

    if a.preview:
        for name, draw, text in scene_list:
            fig, ax = canvas()
            draw(ax, a.at, d)
            fig.savefig(WORK / f"preview_{name}.png")
            plt.close(fig)
        print("previews in", WORK, "\n" + "\n".join(text for _, _, text in scene_list))
        return
    render(scene_list, d, stem, fps)


if __name__ == "__main__":
    main()
