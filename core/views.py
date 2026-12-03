from collections import Counter
from datetime import timedelta

from django.db.models import Q
from django.http import Http404, JsonResponse
from django.shortcuts import render

from .models import CENTERS, Cluster, Paper, Run, trend


def _pct(g):
    return f"{'+' if g >= 0 else '−'}{abs(g):.0%}"


def home(request):
    run, rows, _ = _ranked(request)
    for r in rows:
        r["pct"] = _pct(r["growth"])
    centers = []
    for name in CENTERS:
        matched = [r for r in rows if any(m["center"] == name for m in r["centers"])]
        centers.append({"name": name, "count": len(matched), "top": matched[0] if matched else None})
    papers = f"{sum(run.monthly):,}" if run else ""
    return render(request, "core/home.html", {"run": run, "top": rows[:5], "centers": centers if run else [],
                                              "papers": papers})


def explore(request):
    return render(request, "core/explore.html")


def connections(request):
    return render(request, "core/graph.html")


def graph(request):
    """Topics and Schmidt Sciences centers as a network: who sits next to whom."""
    run, rows, everything = _ranked(request)
    stored = {c.id: c for c in everything}
    nodes = [{"id": f"t{r['id']}", "topic": r["id"], "label": r["label"], "growth": r["growth"], "recent": r["recent"],
              "domain": r["domain"], "brief": r["brief"], "centers": r["centers"],
              "affinity": stored[r["id"]].affinity, "field": r["field"], "ai_share": r["ai_share"]} for r in rows]
    shown = {r["id"] for r in rows}
    pairs = {}
    for c in everything:
        for other, sim in c.links:
            if c.id in shown and other in shown:
                pairs[tuple(sorted((c.id, other)))] = sim
    links = [{"source": f"t{a}", "target": f"t{b}", "sim": sim, "kind": "topic"} for (a, b), sim in pairs.items()]
    # one extra line per topic to its nearest topic in another field, so fields are not left as separate islands
    links += [{"source": f"t{c.id}", "target": f"t{c.bridge[0]}", "sim": c.bridge[1], "kind": "bridge"}
              for c in everything if c.bridge and c.id in shown and c.bridge[0] in shown
              and tuple(sorted((c.id, c.bridge[0]))) not in pairs]
    for name, info in CENTERS.items():
        nodes.append({"id": f"c{name}", "center": name, "label": name, **info})
        tagged = {r["id"] for r in rows if any(m["center"] == name for m in r["centers"])}
        # ponytail: "near" is the five closest topics by text similarity, whatever the absolute score;
        # switch to a threshold once more categories are ingested and the scores spread out.
        near = sorted((r["id"] for r in rows if r["id"] not in tagged),
                      key=lambda i: -stored[i].affinity.get(name, 0))[:5]
        links += [{"source": f"c{name}", "target": f"t{i}", "kind": "tagged"} for i in tagged]
        links += [{"source": f"c{name}", "target": f"t{i}", "kind": "near"} for i in near]
    return JsonResponse({"nodes": nodes, "links": links})


def about(request):
    run, rows, everything = _ranked(request)
    ctx = {"run": run}
    if run and rows:
        # a worked example from the live data: the fastest-growing topic that has a brief
        top = next((r for r in rows if r["brief"]), rows[0])
        counts = next(c for c in everything if c.id == top["id"]).monthly
        peak = max(counts) or 1
        ctx.update(
            papers=f"{sum(run.monthly):,}", topics=len(everything), n_months=len(run.months), example=top,
            bars=[{"month": m, "n": n, "h": round(100 * n / peak, 1)} for m, n in zip(run.months, counts)],
            then=round(sum(counts[-12:-9]) / 3), now=round(sum(counts[-3:]) / 3),
            share_now=f"{top['share'][-1] or 0:.1f}", hundred=range(100),
            fields=[{"name": name, "papers": f"{sum(m):,}", "topics": sum(c.field == name for c in everything)}
                    for name, m in run.field_monthly.items()],
            centers=[{"name": name, "count": sum(any(m["center"] == name for m in c.centers) for c in everything)}
                     for name in CENTERS])
    return render(request, "core/about.html", ctx)


def _number(request, name, default):
    try:
        return float(request.GET.get(name, default))
    except ValueError:
        return default


def _period(request, run):
    """How many months back the trend is fitted over."""
    return int(max(3, min(_number(request, "window", 12), len(run.months))))


def _share(counts, totals):
    """A topic's monthly papers as a percentage of all papers that month."""
    return [round(100 * n / t, 4) if t else None for n, t in zip(counts, totals)]


def _paper(p):
    return {"id": p.arxiv_id, "title": p.title, "authors": p.authors, "date": p.date, "link": p.link,
            "cluster": p.cluster_id}


def _ranked(request):
    """Latest run, its clusters with growth fitted over the requested period and filtered, and all clusters."""
    run = Run.objects.order_by("-id").first()
    if not run:
        return None, [], []
    w = _period(request, run)
    min_growth = _number(request, "min_growth", -1e9) / 100
    cats, domains = set(request.GET.getlist("category")), set(request.GET.getlist("domain"))
    centers, fields = set(request.GET.getlist("center")), set(request.GET.getlist("field"))
    everything, rows = list(Cluster.objects.all()), []
    for c in everything:
        totals = run.field_monthly.get(c.field) or run.monthly  # growth is measured within the topic's field
        g, _ = trend(c.monthly[-w:], totals[-w:])
        if fields and c.field not in fields:
            continue
        if g < min_growth or (cats and not cats & set(c.top_categories)) or (domains and c.domain not in domains) \
                or (centers and not centers & {m["center"] for m in c.centers}):
            continue
        rows.append({
            "id": c.id, "label": c.label, "brief": c.brief, "domain": c.domain, "growth": g,
            "recent": sum(c.monthly[-w:]), "x": c.x, "y": c.y, "categories": c.top_categories,
            "share": _share(c.monthly, totals), "representative": c.representative, "centers": c.centers,
            "field": c.field, "ai_share": c.ai_share,
        })
    rows.sort(key=lambda r: -r["growth"])
    return run, rows, everything


def clusters(request):
    run, rows, everything = _ranked(request)
    if not run:
        return JsonResponse({"run": None, "clusters": []})
    papers = Paper.objects.in_bulk([i for r in rows for i in r["representative"]])
    for r in rows:
        r["papers"] = [_paper(papers[i]) for i in r.pop("representative") if i in papers]
    cat_counts = Counter(cat for c in everything for cat in c.top_categories)
    return JsonResponse({
        "run": {"categories": run.categories, "months": len(run.months), "first": run.months[0],
                "last": run.months[-1], "papers": sum(run.monthly), "topics": len(everything),
                "window": _period(request, run)},
        "facets": {"categories": [c for c, _ in cat_counts.most_common(12)],
                   "domains": [d for d, _ in Counter(c.domain for c in everything).most_common()],
                   "centers": list(CENTERS), "fields": list(run.field_monthly),
                   "center_counts": Counter(m["center"] for c in everything for m in {m["center"]: m for m in c.centers}.values())},
        "clusters": rows,
    })


def topic_map(request):
    _, rows, _ = _ranked(request)
    return JsonResponse({"clusters": [
        {"id": r["id"], "label": r["label"], "x": r["x"], "y": r["y"], "size": r["recent"], "growth": r["growth"]}
        for r in rows]})


def cluster_detail(request, pk):
    run = Run.objects.order_by("-id").first()
    c = Cluster.objects.filter(pk=pk).first()
    if not run or not c:
        raise Http404
    w = _period(request, run)
    totals = run.field_monthly.get(c.field) or run.monthly
    g, fitted = trend(c.monthly[-w:], totals[-w:])
    papers = c.papers.filter(date__gte=run.end - timedelta(days=183)).order_by("dist")
    return JsonResponse({
        "id": c.id, "label": c.label, "brief": c.brief, "domain": c.domain, "keywords": c.keywords, "centers": c.centers,
        "growth": g, "recent": sum(c.monthly[-w:]), "window": w,
        "months": run.months, "counts": c.monthly, "totals": totals, "share": _share(c.monthly, totals), "field": c.field,
        # the fitted trend, as a percentage share, for the months it was fitted over
        "fitted": [None] * (len(run.months) - w) + [None if f is None else round(100 * f, 4) for f in fitted],
        "related": list(Cluster.objects.filter(id__in=c.related).values("id", "label")),
        "paper_count": papers.count(),
        "papers": [_paper(p) for p in papers[:100]],
    })


def search(request):
    q = request.GET.get("q", "").strip()
    if len(q) < 2:
        return JsonResponse({"clusters": [], "papers": []})
    found = Cluster.objects.filter(Q(label__icontains=q) | Q(keywords__icontains=q) | Q(brief__icontains=q))
    papers = Paper.objects.filter(title__icontains=q, cluster__isnull=False).order_by("-date")
    return JsonResponse({"clusters": list(found.values("id", "label")[:8]),
                         "papers": [_paper(p) for p in papers[:12]]})
