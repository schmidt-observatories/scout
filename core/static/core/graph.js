const $ = (id) => document.getElementById(id);
const el = (tag, props = {}, ...kids) => {
  const node = Object.assign(document.createElement(tag), props);
  node.append(...kids.filter((k) => k != null));
  return node;
};
const pct = (g) => (g >= 0 ? "+" : "−") + Math.round(Math.abs(g) * 100) + "%";
const CENTER_COLORS = {
  "AI & Advanced Computing": "#2dd4bf", "Astrophysics & Space": "#a78bfa", "Biosciences": "#86efac",
  "Climate": "#60a5fa", "Science Systems": "#fb7185",
};
const DIM = "#22324a", GREY = "#62768e";

let data, graph, focus = null, lit = new Set();
const opt = () => Object.fromEntries(new FormData($("controls")));

// slate (shrinking) to teal (growing) to amber (doubling or more), as on the topic map
function growthColor(g) {
  const stops = [[-0.5, [98, 118, 142]], [0, [126, 147, 168]], [0.6, [45, 212, 191]], [1.5, [251, 191, 36]]];
  const x = Math.max(-0.5, Math.min(1.5, g));
  const i = Math.max(1, stops.findIndex(([v]) => v >= x));
  const [a, ca] = stops[i - 1], [b, cb] = stops[i], t = (x - a) / (b - a);
  return `rgb(${ca.map((c, k) => Math.round(c + (cb[k] - c) * t)).join(",")})`;
}
function color(n) {
  if (focus && !lit.has(n.id)) return DIM;
  if (n.center) return CENTER_COLORS[n.center];
  if (opt().color === "center") return n.nearest ? CENTER_COLORS[n.nearest] : GREY;
  return growthColor(n.growth);
}
const id = (end) => (typeof end === "object" ? end.id : end);
function linkColor(l) {
  if (focus && !(lit.has(id(l.source)) && lit.has(id(l.target)) && (id(l.source) === focus.id || id(l.target) === focus.id)))
    return "rgba(120,140,165,0.06)";
  if (l.kind === "topic") return "rgba(190,205,220,0.35)";
  if (l.kind === "bridge") return "rgba(251,191,36,0.55)";
  const c = CENTER_COLORS[id(l.source).slice(1)];
  return c + (l.kind === "tagged" ? "aa" : "55");
}

function build() {
  const o = opt(), box = $("graph");
  if (graph) graph._destructor?.();
  box.replaceChildren();
  const links = data.links.filter((l) => l.kind === "topic" || o[l.kind]).map((l) => ({ ...l, source: id(l.source), target: id(l.target) }));
  const G = (o.view === "3d" ? ForceGraph3D() : ForceGraph())(box)
    .width(box.clientWidth).height(box.clientHeight).backgroundColor("#0e1a2b")
    .graphData({ nodes: data.nodes.map((n) => ({ ...n })), links })
    .nodeVal((n) => (n.center ? 40 : Math.max(2, n.recent / 12)))
    .nodeLabel((n) => (n.center ? n.label : `${n.label}<br>${pct(n.growth)} a year, ${n.recent} papers`))
    .nodeColor(color).linkColor(linkColor)
    .linkWidth((l) => (l.kind === "topic" ? 0.6 + Math.max(0, l.sim - 0.5) * 5 : l.kind === "tagged" || l.kind === "bridge" ? 0.8 : 0.5))
    .onNodeClick((n) => select(n.id))
    .onBackgroundClick(() => select(null));
  // topic-to-topic lines shape the islands; lines to centers only tug gently so they don't collapse them
  G.d3Force("link").strength((l) => (l.kind === "topic" ? 0.6 : l.kind === "bridge" ? 0.05 : 0.015));
  G.d3Force("charge").strength(-90);
  let fitted = false;  // frame the whole graph once it has settled, then leave the camera to the reader
  G.cooldownTime(4000).onEngineStop(() => { if (!fitted) G.zoomToFit(600, 50); fitted = true; });
  if (o.view !== "3d") {
    G.linkLineDash((l) => (l.kind === "near" ? [2, 2] : l.kind === "bridge" ? [5, 3] : null))
      .nodeCanvasObjectMode(() => "after")
      .nodeCanvasObject((n, ctx, scale) => {
        const r = Math.sqrt(n.center ? 40 : Math.max(2, n.recent / 12)) * 4;
        if (n.center) {
          ctx.beginPath(); ctx.arc(n.x, n.y, r + 3, 0, 2 * Math.PI);
          ctx.strokeStyle = focus && !lit.has(n.id) ? DIM : "#fff"; ctx.lineWidth = 1.5; ctx.stroke();
        }
        // with many neighbours lit the labels pile up, and the side panel lists them anyway
        const named = n.center || scale > 2.4 || (focus && lit.has(n.id) && (lit.size <= 12 || n.id === focus.id));
        if (!named || (focus && !lit.has(n.id))) return;
        const size = (n.center ? 13 : 11) / scale;
        ctx.font = `${n.center ? 600 : 500} ${size}px "Schibsted Grotesk", sans-serif`;
        ctx.textAlign = "center"; ctx.textBaseline = "top"; ctx.fillStyle = "#fff";
        ctx.fillText(n.label, n.x, n.y + r + 5 / scale);
      });
  }
  graph = G;
}

function redraw() {
  graph.nodeColor(graph.nodeColor()).linkColor(graph.linkColor());
}

function select(nodeId) {
  focus = data.nodes.find((n) => n.id === nodeId) || null;
  lit = new Set(focus ? [focus.id] : []);
  const o = opt(), around = [];
  if (focus) for (const l of data.links) {
    if (l.kind !== "topic" && !o[l.kind]) continue;
    const other = l.source === focus.id ? l.target : l.target === focus.id ? l.source : null;
    if (other) { lit.add(other); around.push({ node: data.nodes.find((n) => n.id === other), link: l }); }
  }
  redraw();
  const jump = (n) => el("button", { type: "button", textContent: n.label, onclick: () => select(n.id) });
  const list = (title, items) => (items.length ? el("div", {}, el("h3", { textContent: title }), el("ul", {}, ...items.map((i) => el("li", {}, jump(i.node))))) : null);
  const d = $("detail");
  if (!focus) {
    d.replaceChildren(el("p", { className: "hint", textContent: "Select a topic or a center to see what it connects to." }));
  } else if (focus.center) {
    d.replaceChildren(...[
      el("h2", { textContent: focus.label }),
      el("p", { className: "hint", textContent: "Focus: " + focus.focus + "." }),
      list("Topics Claude matched to this center", around.filter((a) => a.link.kind === "tagged")),
      list("Closest topics by wording", around.filter((a) => a.link.kind === "near")),
    ].filter(Boolean));
  } else {
    const best = Math.max(...Object.values(focus.affinity), 0.001);
    d.replaceChildren(...[
      el("h2", { textContent: focus.label }),
      el("p", { className: "hint", textContent: `Its share of ${focus.field} papers is changing by ${pct(focus.growth)} a year. ${focus.recent} papers in the last 12 months.` + (focus.field.includes("cs.AI") ? "" : ` ${Math.round(focus.ai_share * 100)}% of them are also listed in an AI category.`) }),
      focus.centers.length ? el("p", { className: "centers" }, ...focus.centers.map((m) => el("span", { textContent: m.program ? `${m.center}: ${m.program}` : m.center }))) : null,
      focus.brief ? el("p", { className: "brief", textContent: focus.brief }) : null,
      el("h3", { textContent: "Closeness to each center, by wording" }),
      el("div", { className: "bars" }, ...Object.entries(focus.affinity).sort((a, b) => b[1] - a[1]).flatMap(([name, v]) => [
        el("span", { textContent: name }),
        el("i", { style: `width:${Math.max(2, v / best * 100)}%;background:${CENTER_COLORS[name]}` })])),
      list("Connected topics", around.filter((a) => a.link.kind === "topic")),
      list("Closest topics in another field", around.filter((a) => a.link.kind === "bridge")),
      el("p", {}, el("a", { href: `/explore?topic=${focus.topic}`, textContent: "See its papers and growth in Explore" })),
    ].filter(Boolean));
  }
}

function legend() {
  const sw = (c, text) => el("span", {}, el("i", { style: `background:${c}` }), text);
  $("legend").replaceChildren(...(opt().color === "center"
    ? [...Object.entries(CENTER_COLORS).map(([n, c]) => sw(c, n)), sw(GREY, "No center nearby")]
    : [sw(growthColor(-0.5), "Shrinking"), sw(growthColor(0.6), "Growing"), sw(growthColor(1.5), "Doubled or more")]));
}

fetch("/api/graph").then((r) => r.json()).then((d) => {
  data = d;
  if (!data.nodes.some((n) => n.topic)) {
    $("graph").replaceChildren(el("p", { className: "empty", textContent: "No topics yet. Run python manage.py scout_run, then reload." }));
    return;
  }
  // a topic's nearest center: Claude's match first, otherwise a center that counts it among its five closest
  for (const n of data.nodes) if (n.topic) {
    const near = data.links.find((l) => l.kind === "near" && l.target === n.id);
    n.nearest = n.centers[0]?.center || (near ? near.source.slice(1) : null);
  }
  legend();
  build();
});
$("controls").addEventListener("input", (e) => {
  legend();
  if (e.target.name === "color") redraw(); else { build(); select(focus?.id ?? null); }
});
addEventListener("resize", () => graph?.width($("graph").clientWidth).height($("graph").clientHeight));
