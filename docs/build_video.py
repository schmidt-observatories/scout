"""Build the narrated videos shown on the How it works page.

    python docs/build_video.py              # the 40-second explainer; needs the site running locally,
                                            # edge-tts, matplotlib and ffmpeg
    python docs/build_video.py --insights   # the 3-minute "what Scout found" video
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


def bars(ax, counts, months, p=1, base=1.3, top=4.4, hot=3):
    """Monthly bars across the lower part of the frame, revealed left to right, the last `hot` months in amber."""
    n, left = len(counts), 1.2
    width = 13.6 / n
    for i, c in enumerate(counts[:int(np.ceil(n * min(1, p / 0.8)))]):
        ax.add_patch(Rectangle((left + i * width + 0.06, base), width - 0.12, top * c / (max(counts) or 1), color=SIGNAL if i < n - hot else SPARK))
    ax.plot([left, left + 13.6], [base, base], color="white", lw=2)
    ax.text(left, base - 0.5, months[0], color=MIST, fontsize=22)
    ax.text(left + 13.6, base - 0.5, months[-1], color=MIST, fontsize=22, ha="right")
    ax.text(left + 6.8, base - 0.5, "Papers per month", color=MIST, fontsize=22, ha="center")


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
    ap.add_argument("--insights", action="store_true", help='build the 3-minute "what Scout found" video')
    a = ap.parse_args()
    WORK.mkdir(parents=True, exist_ok=True)

    listing = get(a.api, "/api/clusters")
    if a.insights:
        d = insight_data(a.api, listing)
        scene_list, stem, fps = insight_scenes(d), "insights", 5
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
            draw(ax, 1, d)
            fig.savefig(WORK / f"preview_{name}.png")
            plt.close(fig)
        print("previews in", WORK, "\n" + "\n".join(text for _, _, text in scene_list))
        return
    render(scene_list, d, stem, fps)


if __name__ == "__main__":
    main()
