// NYC Flood Response Equity dashboard. Reads docs/data/*.json(geojson), written by analysis/build_dashboard_data.py
const fmtPct = v => (v == null ? "–" : Math.round(v * 100) + "%");
const fmtInt = d3.format(",");
const fmtUsd = v => (v == null ? "–" : "$" + d3.format(",.0f")(v));
const Q_COLORS = { Q1: "#d1495b", Q2: "#e9a23b", Q3: "#8ab0d0", Q4: "#1f5f99" };

const LAYERS = [
  { id: "flood_vuln", label: "Flood vulnerability (composite)", desc: "Mean percentile of coastal FVI 2050s, 311 flood complaints per capita, and FSHRI social susceptibility.",
    colors: ["#eef3f8", "#c6d9ea", "#8db4d6", "#4f86b8", "#1f5f99", "#0d3a66"], fmt: v => v.toFixed(2) },
  { id: "flood311_per_1k_yr", label: "311 flood complaints / 1k / yr", desc: "Sewer backups, street flooding, catch basins and manhole overflows, 2020–2026.",
    colors: ["#f1f4f7", "#cfe0ea", "#9ec3d6", "#5e9ab8", "#2f6f93", "#14465f"], fmt: v => v.toFixed(1) },
  { id: "med_hh_income", label: "Median household income", desc: "ACS 2020–24 5-year estimate.",
    colors: ["#f6f3ea", "#e2e6c9", "#b8d1a3", "#7fb184", "#468c6b", "#1f6150"], fmt: v => "$" + d3.format(".0s")(v) },
  { id: "mi_to_center", label: "Miles to nearest evacuation center", desc: "Straight-line distance from the tract to the closest NYCEM hurricane evacuation center.",
    colors: ["#f7f4f9", "#e0d6ea", "#c0abd5", "#9a7dba", "#74539c", "#4b2f74"], fmt: v => v.toFixed(1) },
  { id: "gap", label: "Need − resources gap", desc: "Red = less served than need suggests. Need = vulnerability + poverty + renters; resources = center proximity + green infrastructure + sensors.",
    colors: ["#2f6f9f", "#8fb6d3", "#e9ecef", "#f0b2a5", "#d9604f", "#a2241c"], fmt: v => v.toFixed(2), diverging: true },
];

let tracts, summary, map, active = LAYERS[0];

(window.DATA ? Promise.resolve([DATA.tracts, DATA.centers, DATA.prop, DATA.summary]) : Promise.all([
  fetch("data/tracts.geojson").then(r => r.json()),
  fetch("data/centers.geojson").then(r => r.json()),
  fetch("data/proposed_centers.geojson").then(r => r.json()),
  fetch("data/summary.json").then(r => r.json()),
])).then(([t, centers, prop, s]) => {
  tracts = t; summary = s;
  fillText(s); buildStats(s); buildMap(t, centers, prop);
  chartTimeline(s); chartCoverage(s); chartScatter(t); buildTable(s); buildCases(s); buildProposals(s);
}).catch(e => {
  document.body.insertAdjacentHTML("afterbegin",
    `<div style="padding:14px;background:#fff3cd;font-family:monospace">Couldn't load data (${e}). Serve this folder over http, e.g. <b>python -m http.server</b> in docs/ or VS Code "Live Server". Opening index.html directly won't work.</div>`);
});

// ---------- text + stat tiles
const grp = (s, name) => s.comparison.find(d => d.group.startsWith(name));
function fillText(s) {
  const hv = grp(s, "High flood"), lv = grp(s, "Low flood"), q1 = grp(s, "Lowest-income"), q4 = grp(s, "Highest-income"),
        dz = grp(s, "High vulnerability AND"), z = grp(s, "In evacuation");
  const k = {
    n_centers: s.n_centers, n_311: fmtInt(s.n_311), years: s.years, n_tracts: fmtInt(s.n_tracts),
    storm0: `${d3.timeFormat("%b %-d, %Y")(new Date(s.storm_days[0].date + "T12:00"))} (${fmtInt(s.storm_days[0].n)} complaints, Hurricane Ida)`,
    cov_hv: hv.pct_pop_within_1mi + "%", cov_lv: lv.pct_pop_within_1mi + "%", mi_hv: hv.median_mi_to_center, mi_lv: lv.median_mi_to_center,
    cov_zone: z.pct_pop_within_1mi + "%", cov_q1: q1.pct_pop_within_1mi + "%", cov_q4: q4.pct_pop_within_1mi + "%",
    n_double: dz.tracts, pop_double: fmtInt(dz.pop), cov_double: dz.pct_pop_within_1mi + "%",
    ratio311: (q4.flood311_per_1k_yr / q1.flood311_per_1k_yr).toFixed(1),
    site_before: fmtPct(s.siting.hv_pop_covered_now / s.siting.hv_pop), site_after: fmtPct(s.siting.hv_pop_covered_after / s.siting.hv_pop),
  };
  document.querySelectorAll("[data-k]").forEach(el => (el.textContent = k[el.dataset.k] ?? "–"));
}
function buildStats(s) {
  const hv = grp(s, "High flood"), lv = grp(s, "Low flood"), z = grp(s, "In evacuation");
  const tiles = [
    [hv.pct_pop_within_1mi + "%", "red", "of high-vulnerability residents live within 1 mi of an evacuation center"],
    [lv.pct_pop_within_1mi + "%", "blue", "of low-vulnerability residents do"],
    [z.pct_pop_within_1mi + "%", "", "of evacuation-zone (1–6) residents are within 1 mi"],
    ["+" + fmtInt(s.siting.hv_pop_covered_after - s.siting.hv_pop_covered_now), "", "high-vulnerability residents covered by 5 well-placed new centers"],
  ];
  document.getElementById("stats").innerHTML = tiles.map(([v, c, l]) => `<div class="stat"><div class="v ${c}">${v}</div><div class="l">${l}</div></div>`).join("");
}

// ---------- map
function breaks(prop, diverging) {
  const vals = tracts.features.map(f => f.properties[prop]).filter(v => v != null).sort(d3.ascending);
  if (diverging) { const m = d3.max(vals.map(Math.abs)); return [-0.3, -0.15, -0.03, 0.03, 0.15].map(x => x * (m / 0.6)); }
  return [1, 2, 3, 4, 5].map(i => d3.quantileSorted(vals, i / 6));
}
function fillExpr(L) {
  const b = breaks(L.id, L.diverging), e = ["step", ["coalesce", ["get", L.id], -9999], "#f0f0f0", -9998, L.colors[0]];
  b.forEach((x, i) => e.push(x, L.colors[i + 1]));
  L._breaks = b; return e;
}
function setLayer(L) {
  active = L;
  document.querySelectorAll(".layers button").forEach(b => b.classList.toggle("on", b.dataset.id === L.id));
  map.setPaintProperty("tract-fill", "fill-color", fillExpr(L));
  document.getElementById("layerDesc").textContent = L.desc;
  document.getElementById("legend").outerHTML =
    `<div id="legend"><div class="legend">${L.colors.map(c => `<span style="background:${c}"></span>`).join("")}</div>
     <div class="legend-labels"><span>${L.diverging ? "better served" : "low"}</span>${L._breaks.filter((_, i) => i % 2 === 0).map(v => `<span>${L.fmt(v)}</span>`).join("")}<span>${L.diverging ? "under-served" : "high"}</span></div></div>`;
}
function buildMap(t, centers, prop) {
  document.getElementById("layers").innerHTML = LAYERS.map(L => `<button data-id="${L.id}">${L.label}</button>`).join("");
  document.querySelectorAll(".layers button").forEach(b => b.onclick = () => setLayer(LAYERS.find(L => L.id === b.dataset.id)));
  map = new maplibregl.Map({ container: "mapEl", style: "https://basemaps.cartocdn.com/gl/positron-gl-style/style.json",
    center: [-73.94, 40.68], zoom: 9.9, attributionControl: { compact: true }, scrollZoom: false });
  map.addControl(new maplibregl.NavigationControl({ showCompass: false }), "top-right");
  map.on("click", () => map.scrollZoom.enable());
  const buffers = { type: "FeatureCollection", features: centers.features.map(f => turf.circle(f.geometry.coordinates, 1, { units: "miles", steps: 48 })) };
  map.on("load", () => {
    const firstLabel = map.getStyle().layers.find(l => l.type === "symbol")?.id;
    map.addSource("tracts", { type: "geojson", data: t, promoteId: "GEOID" });
    map.addSource("centers", { type: "geojson", data: centers });
    map.addSource("buffers", { type: "geojson", data: buffers });
    map.addSource("prop", { type: "geojson", data: prop });
    map.addLayer({ id: "tract-fill", type: "fill", source: "tracts", paint: { "fill-color": "#ddd", "fill-opacity": 0.82 } }, firstLabel);
    map.addLayer({ id: "tract-line", type: "line", source: "tracts", paint: { "line-color": "#fff", "line-width": 0.3 } }, firstLabel);
    map.addLayer({ id: "tract-hv", type: "line", source: "tracts", filter: ["==", ["get", "fv_q"], "Q4"], layout: { visibility: "none" },
      paint: { "line-color": "#d1495b", "line-width": 1.2 } });
    map.addLayer({ id: "tract-hover", type: "line", source: "tracts",
      paint: { "line-color": "#1b2430", "line-width": ["case", ["boolean", ["feature-state", "hover"], false], 2, 0] } });
    map.addLayer({ id: "buffers", type: "fill", source: "buffers", layout: { visibility: "none" }, paint: { "fill-color": "#1f5f99", "fill-opacity": 0.1, "fill-outline-color": "#1f5f99" } });
    map.addLayer({ id: "centers", type: "circle", source: "centers",
      paint: { "circle-radius": ["interpolate", ["linear"], ["zoom"], 9, 3.5, 13, 7], "circle-color": "#fff", "circle-stroke-color": "#1b2430", "circle-stroke-width": 2 } });
    map.addLayer({ id: "prop", type: "symbol", source: "prop", layout: { visibility: "none", "text-field": ["to-string", ["get", "rank"]], "text-size": 12,
      "text-font": ["Open Sans Bold"], "text-allow-overlap": true }, paint: { "text-color": "#fff", "text-halo-color": "#e9a23b", "text-halo-width": 6 } });
    setLayer(LAYERS[0]);

    let hovered = null;
    map.on("mousemove", "tract-fill", e => {
      const f = e.features[0];
      if (hovered !== null) map.setFeatureState({ source: "tracts", id: hovered }, { hover: false });
      hovered = f.id; map.setFeatureState({ source: "tracts", id: hovered }, { hover: true });
      readout(f.properties);
    });
    map.on("mouseleave", "tract-fill", () => { if (hovered !== null) map.setFeatureState({ source: "tracts", id: hovered }, { hover: false }); hovered = null; });
    map.on("click", "centers", e => new maplibregl.Popup({ offset: 8 }).setLngLat(e.lngLat)
      .setHTML(`<b>${e.features[0].properties.bldg_name}</b><br>${e.features[0].properties.bldg_add}, ${e.features[0].properties.city}<br>Accessible: ${e.features[0].properties.accessible}`).addTo(map));
    map.on("mouseenter", "centers", () => (map.getCanvas().style.cursor = "pointer"));
    map.on("mouseleave", "centers", () => (map.getCanvas().style.cursor = ""));
  });
  const vis = (id, on) => map.setLayoutProperty(id, "visibility", on ? "visible" : "none");
  tgCenters.onchange = e => vis("centers", e.target.checked);
  tgBuffers.onchange = e => vis("buffers", e.target.checked);
  tgHV.onchange = e => vis("tract-hv", e.target.checked);
  tgProp.onchange = e => vis("prop", e.target.checked);
}
function readout(p) {
  document.getElementById("readout").innerHTML = `<div class="t">${p.ntaname}</div><div class="muted">${p.boroname} · tract ${p.GEOID.slice(5)}${p.evac_zone ? " · evac zone " + p.evac_zone : ""}</div>
  <dl><dt>Population</dt><dd>${fmtInt(p.pop)}</dd><dt>Median income</dt><dd>${fmtUsd(p.med_hh_income)}</dd>
  <dt>Poverty</dt><dd>${fmtPct(p.pct_poverty)}</dd><dt>Renters</dt><dd>${fmtPct(p.pct_renter)}</dd>
  <dt>Flood vulnerability</dt><dd>${(+p.flood_vuln).toFixed(2)} (${p.fv_q})</dd><dt>Coastal FVI 2050s</dt><dd>${p.fvi_coastal || "none"}</dd>
  <dt>311 flood / 1k / yr</dt><dd>${(+p.flood311_per_1k_yr).toFixed(1)}</dd><dt>Median hrs to close</dt><dd>${p.median_response_hrs ?? "–"}</dd>
  <dt>Miles to center</dt><dd>${(+p.mi_to_center).toFixed(2)}</dd><dt>Green infra / 1k</dt><dd>${(+p.gi_per_1k).toFixed(1)}</dd>
  <dt>Gap score</dt><dd style="color:${p.gap > 0.15 ? "#d1495b" : "inherit"}">${(+p.gap).toFixed(2)}</dd></dl>`;
}
function flyToNTA(nta) {
  const fs = tracts.features.filter(f => f.properties.ntaname === nta);
  if (!fs.length) return;
  const bb = turf.bbox({ type: "FeatureCollection", features: fs });
  document.getElementById("map").scrollIntoView({ behavior: "smooth" });
  const L = LAYERS.find(l => l.id === "gap"); setLayer(L);
  setTimeout(() => map.fitBounds(bb, { padding: 80, maxZoom: 13.5 }), 450);
}

// ---------- charts
const W = el => document.getElementById(el).clientWidth || 520;
function chartTimeline(s) {
  const kinds = Object.keys(s.monthly).filter(k => k !== "months");
  const data = s.monthly.months.flatMap((m, i) => kinds.map(k => ({ date: new Date(m + "-01T12:00"), kind: k, n: s.monthly[k][i] })));
  const el = Plot.plot({
    width: W("chartTimeline"), height: 280, marginLeft: 44, style: { fontSize: "11px" },
    color: { legend: true, domain: ["Sewer Backup", "Catch Basin Clogged/Flooding", "Street Flooding", "Manhole Overflow", "Highway Flooding"],
      range: ["#1f5f99", "#7fa9cf", "#2a9d8f", "#e9a23b", "#c7cdd4"] },
    y: { label: "complaints / month", grid: true }, x: { label: null },
    marks: [Plot.areaY(data, { x: "date", y: "n", fill: "kind", curve: "step" }),
      Plot.text([{ d: new Date("2021-09-01"), t: "Ida" }, { d: new Date("2023-09-01"), t: "Sep 29 storm" }], { x: "d", frameAnchor: "top", text: "t", dy: 6, fill: "#1b2430", fontWeight: 500 }),
      Plot.ruleY([0])],
  });
  document.getElementById("chartTimeline").append(el);
}
function chartCoverage(s) {
  const order = ["Low flood", "Highest-income", "All NYC", "Lowest-income", "Most r", "Most older", "In evacuation", "High vulnerability AND", "High flood"];
  const data = order.map(o => grp(s, o));
  const color = d => d.group.startsWith("High") ? "#d1495b" : d.group.startsWith("Low flood") ? "#1f5f99" : d.group.startsWith("All") ? "#1b2430" : "#a9b4c0";
  document.getElementById("chartCoverage").append(Plot.plot({
    width: W("chartCoverage"), height: 320, marginLeft: 250, style: { fontSize: "12px" },
    x: { domain: [0, 100], label: "% of residents within 1 mi →", grid: true }, y: { label: null, domain: data.map(d => d.group) },
    marks: [Plot.barX(data, { y: "group", x: "pct_pop_within_1mi", fill: color }),
      Plot.text(data, { y: "group", x: "pct_pop_within_1mi", text: d => d.pct_pop_within_1mi + "%", dx: 4, textAnchor: "start", fontFamily: "IBM Plex Mono" }),
      Plot.ruleX([0])],
  }));
}
function chartScatter(t) {
  const data = t.features.map(f => f.properties).filter(p => p.inc_q && p.need != null);
  document.getElementById("chartScatter").append(Plot.plot({
    width: W("chartScatter"), height: 340, marginLeft: 44, style: { fontSize: "11px" }, grid: true,
    x: { label: "Need (percentile composite) →", domain: [0, 1] }, y: { label: "↑ Resources", domain: [0, 1] },
    color: { legend: true, domain: ["Q1", "Q2", "Q3", "Q4"], range: Object.values(Q_COLORS), tickFormat: d => ({ Q1: "Lowest income", Q2: "Q2", Q3: "Q3", Q4: "Highest income" })[d] },
    marks: [Plot.line([[0, 0], [1, 1]], { stroke: "#8a94a3", strokeDasharray: "4,3" }),
      Plot.dot(data, { x: "need", y: "resources", fill: "inc_q", r: 1.8, fillOpacity: 0.55,
        title: d => `${d.ntaname}\nneed ${d.need.toFixed(2)} · resources ${d.resources.toFixed(2)}` }),
      Plot.text([{ x: 0.93, y: 0.06, t: "under-served" }], { x: "x", y: "y", text: "t", fill: "#d1495b", fontWeight: 600 })],
  }));
}
function buildTable(s) {
  const cols = [["group", "Group"], ["tracts", "Tracts"], ["pop", "Residents"], ["pct_pop_within_1mi", "% ≤1 mi"], ["median_mi_to_center", "Median mi"],
    ["flood311_per_1k_yr", "311 / 1k / yr"], ["median_close_hrs", "Hrs to close"], ["gi_per_1k", "GI / 1k"], ["sensors_per_100k", "Sensors / 100k"], ["median_income", "Median income"]];
  const f = (k, v) => k === "pop" ? fmtInt(v) : k === "median_income" ? fmtUsd(v) : v;
  document.getElementById("cmpTable").innerHTML = `<thead><tr>${cols.map(c => `<th>${c[1]}</th>`).join("")}</tr></thead><tbody>${
    s.comparison.map(r => `<tr class="${r.group.startsWith("High") ? "key" : ""}">${cols.map(([k]) => `<td>${f(k, r[k])}</td>`).join("")}</tr>`).join("")}</tbody>`;
}
function buildCases(s) {
  const blurb = {
    "Brighton Beach": "Dense, older, lower-income coastal neighborhood that was hard-hit by Sandy, but the nearest centers are well inland.",
    "Far Rockaway-Bayswater": "Peninsula with a single bridge access. Residents are miles from any center, so evacuating there depends on cars or transit.",
    "Melrose": "Inland and low-income, with frequent sewer and street flooding but almost no green infrastructure or FloodNet sensors.",
  };
  document.getElementById("caseCards").innerHTML = s.cases.map(c => `<div class="card" data-nta="${c.ntaname}">
    <div class="type">${c.type} · ${c.boroname}</div><h3>${c.ntaname}</h3>
    <p style="font-size:.88rem;color:var(--ink2)">${blurb[c.ntaname] || ""}</p>
    <dl><dt>Residents</dt><dd>${fmtInt(c.pop)}</dd><dt>Median income</dt><dd>${fmtUsd(c.inc)}</dd><dt>Poverty</dt><dd>${fmtPct(c.pov)}</dd>
    <dt>Median mi to center</dt><dd>${c.mi.toFixed(1)}</dd><dt>311 / 1k / yr</dt><dd>${c.c311.toFixed(1)}</dd><dt>Gap score</dt><dd style="color:#d1495b">${c.gap.toFixed(2)}</dd></dl>
    <div class="go">→ show on map</div></div>`).join("");
  document.querySelectorAll(".card").forEach(el => el.onclick = () => flyToNTA(el.dataset.nta));
}
function buildProposals(s) {
  document.getElementById("propList").innerHTML = s.proposals.map(p => `<li data-nta="${p.nta}"><span class="r">${p.rank}</span>
    <span><span class="n">${p.nta}</span><br><span class="b">${p.boro} · ${p.tracts_covered} tracts</span></span><span class="p">+${fmtInt(p.new_pop_covered)}</span></li>`).join("");
  document.querySelectorAll(".proposals li").forEach(el => el.onclick = () => { tgProp.checked = true; map.setLayoutProperty("prop", "visibility", "visible"); flyToNTA(el.dataset.nta); });
}
