const $ = (id) => document.getElementById(id);
const INK = "#0e1a2b", SOFT = "#4a5b70", SIGNAL = "#2dd4bf", DEEP = "#0b7468", SPARK = "#fbbf24";
const FONT = { family: '"Schibsted Grotesk", "Helvetica Neue", Arial, sans-serif', size: 13 };
const PLOT = { displayModeBar: false, responsive: true };

const START = new URLSearchParams(location.search);  // links from the front page: ?topic=3 or ?center=Climate
let period = 12, detail = null, clusters = [], selected = +START.get("topic") || null, facetsDrawn = false;

const el = (tag, props = {}, ...kids) => {
  const node = Object.assign(document.createElement(tag), props);
  node.append(...kids.filter((k) => k != null));
  return node;
};
const pct = (g) => (g >= 0 ? "+" : "−") + Math.round(Math.abs(g) * 100) + "%";
const getJSON = (url) => fetch(url).then((r) => { if (!r.ok) throw new Error(r.status); return r.json(); });

function query() {
  return new URLSearchParams(new FormData($("filters"))).toString();
}

const month = (ym) => new Date(ym + "-01T00:00").toLocaleDateString("en-GB", { month: "short", year: "numeric" });

// a topic's share of its field's papers, month by month
function sparkline(share) {
  const W = 150, H = 38, pts = share.map((v, i) => [i, v]).filter(([, v]) => v != null);
  const max = Math.max(1e-9, ...pts.map(([, v]) => v));
  const d = pts.map(([i, v], n) =>
    `${n ? "L" : "M"}${(i / Math.max(1, share.length - 1) * (W - 4) + 2).toFixed(1)} ${(H - 3 - v / max * (H - 6)).toFixed(1)}`).join("");
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
  svg.setAttribute("class", "spark");
  svg.setAttribute("role", "img");
  svg.setAttribute("aria-label", "Share of its field's papers, month by month");
  svg.innerHTML = `<path d="${d}" fill="none" stroke="${DEEP}" stroke-width="2" stroke-linejoin="round"/>`;
  return svg;
}

function paperLinks(papers) {
  return el("ul", { className: "papers" }, ...papers.map((p) =>
    el("li", {}, el("a", { href: p.link, target: "_blank", rel: "noopener", textContent: p.title, title: `${p.title}\n${p.authors}` }))));
}

function drawFacets(data) {
  const boxes = (id, name, values, min = 2) => {
    if (values.length < min) return;
    $(id).hidden = false;
    $(id).append(...values.map((v) => el("label", {}, el("input", { type: "checkbox", name, value: v }), v)));
  };
  boxes("f-center", "center", data.facets.centers, 1);
  for (const box of $("f-center").querySelectorAll("input")) {
    if (data.facets.center_counts[box.value]) continue;
    box.disabled = true;  // a center with no matched topics yet, shown so it is clear it was considered
    box.parentElement.append(" (none yet)");
    box.parentElement.classList.add("off");
  }
  boxes("f-field", "field", data.facets.fields);
  boxes("f-category", "category", data.facets.categories);
  boxes("f-domain", "domain", data.facets.domains);
  const periods = [6, 12, 24].filter((m) => m <= data.run.months);
  const preset = periods.includes(12) ? 12 : periods.at(-1);
  $("f-window").append(...periods.map((m) => el("label", {},
    el("input", { type: "radio", name: "window", value: m, checked: m === preset, defaultChecked: m === preset }), `Last ${m} months`)));
  for (const box of $("filters").querySelectorAll("[type=checkbox]")) box.checked = START.getAll(box.name).includes(box.value);
  if (START.has("min_growth")) $("min-growth").value = START.get("min_growth");
  if (START.has("topic")) $("min-growth").value = -100;
  showGrowthSetting();
  facetsDrawn = true;
}

function drawList() {
  const list = $("list");
  if (!clusters.length) {
    list.replaceChildren(el("li", { className: "empty", textContent: "No topics match these filters. Lower the minimum growth or clear the filters." }));
    return;
  }
  list.replaceChildren(...clusters.map((c, i) => {
    const title = el("h3", {}, el("button", { type: "button", textContent: c.label }));
    const body = el("div", {},
      title,
      el("p", { className: "meta", textContent: `${c.domain[0].toUpperCase() + c.domain.slice(1)}, ${c.recent.toLocaleString()} papers in the last ${period} months` +
          (c.field.includes("cs.AI") ? "" : `, ${Math.round(c.ai_share * 100)}% of them also listed in an AI category`) }),
      c.centers.length ? el("p", { className: "centers" }, ...c.centers.map((m) =>
        el("span", { textContent: m.program ? `${m.center}: ${m.program}` : m.center }))) : null,
      c.brief ? el("p", { className: "brief", textContent: c.brief }) : null,
      paperLinks(c.papers),
      el("div", { className: "extra" }));
    const side = el("div", { className: "side" },
      el("span", { className: "growth" + (c.growth >= 1 ? " hot" : c.growth > 0 ? " up" : ""), textContent: pct(c.growth), title: "Yearly growth in the topic's share of its field's papers" }),
      el("span", { className: "per", textContent: "a year" }),
      sparkline(c.share));
    const li = el("li", { className: "area", id: "area-" + c.id }, el("span", { className: "rank", textContent: i + 1 }), body, side);
    li.addEventListener("click", (e) => { if (!e.target.closest("a, summary, .extra")) select(c.id); });
    return li;
  }));
}

function drawMap() {
  const sel = clusters.map((c) => c.id === selected);
  Plotly.react("map", [{
    type: "scatter", mode: "markers",
    x: clusters.map((c) => c.x), y: clusters.map((c) => c.y), customdata: clusters.map((c) => c.id),
    text: clusters.map((c) => `${c.label}<br>${pct(c.growth)} a year, ${c.recent.toLocaleString()} papers`),
    hovertemplate: "%{text}<extra></extra>",
    marker: {
      size: clusters.map((c) => c.recent), sizemode: "area", sizemin: 4,
      sizeref: 2 * Math.max(1, ...clusters.map((c) => c.recent)) / 38 ** 2,
      color: clusters.map((c) => c.growth), cmin: -0.5, cmax: 1.5,
      colorscale: [[0, "#51677f"], [0.25, "#7e93a8"], [0.6, SIGNAL], [1, SPARK]],
      line: { color: sel.map((s) => (s ? "#fff" : "rgba(14,26,43,.6)")), width: sel.map((s) => (s ? 2.5 : 1)) },
      opacity: 0.92,
      colorbar: { thickness: 8, len: 0.7, outlinewidth: 0, tickformat: "+.0%", tickvals: [-0.5, 0, 0.5, 1, 1.5],
        tickfont: { color: "#9db0c4", size: 11 } },
    },
  }], {
    margin: { l: 6, r: 6, t: 8, b: 6 }, paper_bgcolor: "rgba(0,0,0,0)", plot_bgcolor: "rgba(0,0,0,0)", font: FONT,
    xaxis: { visible: false }, yaxis: { visible: false },
    hoverlabel: { bgcolor: "#fff", bordercolor: "#fff", font: { ...FONT, color: INK } },
  }, PLOT);
}

// The growth chart for the selected topic, as a share of its field's papers or as a count of papers.
function drawTrend() {
  const d = detail;
  if (!d) return;
  const counts = document.querySelector("[name=unit]:checked").value === "count";
  const x = d.months.map((m) => m + "-01");
  // months that have not been downloaded have no total, so they are gaps on both views
  const y = counts ? d.counts.map((n, i) => (d.totals[i] ? n : null)) : d.share;
  // the dashed line: an ordinary straight line through the points of the last `window` months, as if laid on with a ruler
  const from = y.length - d.window, pts = y.map((v, i) => [i, v]).filter(([i, v]) => i >= from && v != null);
  const mx = pts.reduce((t, [i]) => t + i, 0) / pts.length, my = pts.reduce((t, [, v]) => t + v, 0) / pts.length;
  const slope = pts.reduce((t, [i, v]) => t + (i - mx) * (v - my), 0) / (pts.reduce((t, [i]) => t + (i - mx) ** 2, 0) || 1);
  const fitted = y.map((_, i) => (pts.length > 1 && i >= pts[0][0] ? Math.max(0, my + slope * (i - mx)) : null));
  const show = (v) => (counts ? Math.round(v).toLocaleString() + " papers a month" : v.toFixed(2) + "% of its field's papers");
  const ends = fitted.filter((v) => v != null);
  $("trend-sub").textContent = `${d.label}. Solid line: ${counts ? "papers in this topic each month" : "this topic's share of all ${d.field} papers each month"}. ` +
    (ends.length ? `Dashed line: a straight line through the last ${d.window} months, to show the overall direction. It goes from about ${show(ends[0])} to about ${show(ends.at(-1))}.` : "");
  const axis = { linecolor: INK, linewidth: 1.5, ticks: "outside", tickcolor: INK, ticklen: 5, tickfont: { color: INK, size: 13 } };
  Plotly.react("trend", [
    { type: "scatter", mode: "lines+markers", name: counts ? "Papers" : "Share of papers", x, y, customdata: counts ? d.share : d.counts,
      line: { color: DEEP, width: 2.5 }, marker: { size: 5 },
      hovertemplate: counts ? "%{y} papers (%{customdata:.2f}% of its field)<extra></extra>" : "%{y:.2f}% of its field (%{customdata} papers)<extra></extra>" },
    { type: "scatter", mode: "lines", name: `Straight line through the last ${d.window} months`, x, y: fitted, line: { color: INK, width: 1.5, dash: "dash" }, hoverinfo: "skip" },
  ], {
    margin: { l: 78, r: 14, t: 8, b: 36 }, paper_bgcolor: "rgba(0,0,0,0)", plot_bgcolor: "rgba(0,0,0,0)",
    font: { ...FONT, color: SOFT }, legend: { orientation: "h", x: 0, y: 1.12 },
    xaxis: { ...axis, tickformat: "%b %Y", showgrid: false },
    yaxis: { ...axis, rangemode: "tozero", gridcolor: "#e6ebef", zeroline: false, ticksuffix: counts ? "" : "%",
      title: { text: counts ? "Papers per month" : "Share of its field's papers (%)", font: { size: 14, color: INK }, standoff: 10 } },
  }, PLOT);
}

async function select(id, scroll = false) {
  selected = id;
  document.querySelectorAll(".area").forEach((li) => {
    const on = li.id === "area-" + id;
    li.setAttribute("aria-current", on);
    if (!on) li.querySelector(".extra").replaceChildren();
    if (on && scroll) li.scrollIntoView({ block: "nearest", behavior: "smooth" });
  });
  drawMap();
  const d = await getJSON(`/api/clusters/${id}?${query()}`);
  if (selected !== id) return;

  detail = d;
  drawTrend();

  const extra = document.querySelector(`#area-${id} .extra`);
  if (!extra) return;
  const present = d.related.filter((r) => clusters.some((c) => c.id === r.id));
  extra.replaceChildren(...[
    present.length ? el("p", { className: "related" }, "Related: ",
      ...present.flatMap((r, i) => [i ? ", " : null, el("button", { type: "button", textContent: r.label, onclick: () => select(r.id, true) })])) : null,
    el("details", { className: "more" },
      el("summary", { textContent: d.paper_count > d.papers.length ? `The ${d.papers.length} most typical of ${d.paper_count.toLocaleString()} papers` : `All ${d.paper_count} papers` }),
      paperLinks(d.papers))].filter(Boolean));
}

async function load() {
  const data = await getJSON("/api/clusters?" + query());
  if (!data.run) {
    $("list").replaceChildren(el("li", { className: "empty" }, "No papers yet. Run ", el("code", { textContent: "python manage.py scout_run" }), " to fetch papers and build the topics, then reload."));
    return;
  }
  if (!facetsDrawn) {
    drawFacets(data);
    if ([...START.keys()].length) return load();  // fetch again with the filters the link asked for
  }
  clusters = data.clusters;
  period = data.run.window;
  $("summary").textContent = `${data.run.papers.toLocaleString()} papers from ${month(data.run.first)} to ${month(data.run.last)} ` +
    `in ${data.run.topics} topics, ranked by how fast each topic's share of its own field's papers is rising. Categories: ${data.run.categories.replaceAll(",", ", ")}.`;
  drawList();
  drawMap();
  if (!clusters.length) return;
  if (!$("map").dataset.bound) {
    $("map").on("plotly_click", (e) => select(e.points[0].customdata, true));
    $("map").dataset.bound = 1;
  }
  select(clusters.some((c) => c.id === selected) ? selected : clusters[0].id, true);
}

function showGrowthSetting() {
  const v = +$("min-growth").value;
  $("min-growth-out").textContent = v <= -100 ? "Any growth" : `${v >= 0 ? "+" : "−"}${Math.abs(v)}% or more`;
}

let timer;
$("q").addEventListener("input", () => {
  clearTimeout(timer);
  timer = setTimeout(async () => {
    const q = $("q").value.trim(), box = $("results");
    if (q.length < 2) { box.hidden = true; return; }
    const r = await getJSON("/api/search?q=" + encodeURIComponent(q));
    const go = (id) => async () => {
      box.hidden = true;
      $("filters").querySelectorAll("[type=checkbox]").forEach((c) => { c.checked = false; });
      $("min-growth").value = -100;
      showGrowthSetting();
      selected = id;
      await load();
      $("area-" + id)?.scrollIntoView({ block: "nearest", behavior: "smooth" });
    };
    box.replaceChildren(...[
      r.clusters.length ? el("h3", { textContent: "Topics" }) : null,
      ...r.clusters.map((c) => el("button", { type: "button", textContent: c.label, onclick: go(c.id) })),
      r.papers.length ? el("h3", { textContent: "Papers" }) : null,
      ...r.papers.map((p) => el("a", { href: p.link, target: "_blank", rel: "noopener", textContent: p.title })),
      !r.clusters.length && !r.papers.length ? el("p", { className: "none", textContent: `Nothing matches "${q}".` }) : null].filter(Boolean));
    box.hidden = false;
  }, 200);
});
document.addEventListener("click", (e) => { if (!e.target.closest(".search")) $("results").hidden = true; });
document.addEventListener("keydown", (e) => { if (e.key === "Escape") $("results").hidden = true; });

$("filters").addEventListener("input", () => { showGrowthSetting(); load(); });
$("unit").addEventListener("input", drawTrend);
$("filters").addEventListener("reset", () => setTimeout(() => { showGrowthSetting(); load(); }));
showGrowthSetting();
load();
