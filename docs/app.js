// NYC evacuation-center equity dashboard (NYCEM-only core).
// Reads docs/data/bundle.js (window.DATA) or the JSON files, all written by analysis/build_dashboard_data.py
const fmtPct = v => (v == null ? "–" : Math.round(v * 100) + "%");
const fmtInt = d3.format(",");
const fmtUsd = v => (v == null ? "–" : "$" + d3.format(",.0f")(v));
const RED = "#d1495b", BLUE = "#1f5f99", GREY = "#a9b4c0", INK = "#1b2430", GOLD = "#e9a23b";

let tracts, S, map;
const LAYERS = () => [
  { id: "fvi", label: "Flood Vulnerability Index (2050s)", desc: "FVI class for 2050s storm surge / tidal flooding. 0 = no residential exposure; 1–5 = vulnerability class among exposed tracts.",
    fixed: [0.5, 1.5, 2.5, 3.5, 4.5], colors: ["#f2f2ef", "#dbe7f2", "#a9c7e2", "#6a9ccb", "#2f6aa6", "#0c3d70"], ticks: ["0", "1", "2", "3", "4", "5"] },
  { id: "fshri", label: "Social susceptibility (FSHRI)", desc: "FVI's social component: income, age, disability, language, tenure, race (1–5). Scored for every tract.",
    fixed: [1.5, 2.5, 3.5, 4.5], colors: ["#f6f1f7", "#dcc9e2", "#b495c6", "#8a62a6", "#5e3a80"], ticks: ["1", "2", "3", "4", "5"] },
  { id: "med_hh_income", label: "Median household income", desc: "ACS 2020–24 5-year estimate.",
    colors: ["#f6f3ea", "#e2e6c9", "#b8d1a3", "#7fb184", "#468c6b", "#1f6150"], fmt: v => "$" + d3.format(".2s")(v) },
  { id: "rent_val", label: `${S.rent_short} share`, desc: `Share of ${S.rent_label}.`,
    colors: ["#fbf3ea", "#f6dcc0", "#eebc8f", "#e29a5f", "#cc7438", "#a2531f"], fmt: fmtPct },
  { id: "mi_to_center", label: "Miles to nearest evacuation center", desc: "Straight-line distance from the tract's interior point to the closest NYCEM evacuation center.",
    fixed: [0.5, 1, 2, 3, 5], colors: ["#f7f4f9", "#e0d6ea", "#c0abd5", "#9a7dba", "#74539c", "#4b2f74"], ticks: ["0", "½", "1", "2", "3", "5+"] },
  { id: "gap", label: "Need − coverage gap", desc: `Red = farther from a center than need suggests. Need = FVI + low income + ${S.rent_short.toLowerCase()} share (percentiles).`,
    fixed: [-0.4, -0.15, 0.15, 0.4], colors: ["#2f6f9f", "#a9c6dd", "#eceeef", "#f0a898", "#b5281c"], ticks: ["better covered", "", "", "", "", "under-covered"] },
];

(window.DATA ? Promise.resolve(window.DATA) : Promise.all(["tracts", "centers", "proposed_centers", "zones", "summary"].map(f =>
  fetch(`data/${f}.${f === "summary" ? "json" : "geojson"}`).then(r => r.json())))
  .then(([tracts, centers, prop, zones, summary]) => ({ tracts, centers, prop, zones, summary })))
.then(D => {
  tracts = D.tracts; S = D.summary; window._prop = D.prop;
  fillText(); buildStats(); buildMap(D);
  chartBoro(); chartCoverage(); chartScatter(); buildTable(); buildCases(); buildProposals(); chartTimeline();
}).catch(e => {
  console.error(e);
  document.body.insertAdjacentHTML("afterbegin", `<div style="padding:14px;background:#fff3cd;font-family:monospace">Couldn't load data: ${e}</div>`);
});

// ---------- text + tiles
const grp = name => S.comparison.find(d => d.group.startsWith(name));
function fillText() {
  const hv = grp("High FVI (classes"), none = grp("No flood"), ex = grp("Any flood"), q1 = grp("Lowest-income"), q4 = grp("Highest-income"),
        hvl = grp("High FVI + below"), bk = S.hv_by_boro.find(b => b.boroname === "Brooklyn"), F = S.future;
  const k = {
    n_centers: S.n_centers, n_tracts: fmtInt(S.n_tracts), rent_word: S.rent_short.toLowerCase().replace("renters", "renter"),
    n_exposed: fmtInt(ex.tracts), n_hv: hv.tracts, pop_hv: fmtInt(hv.pop),
    cov_hv: hv.pct_pop_within_1mi + "%", cov_none: none.pct_pop_within_1mi + "%", mi_hv: hv.median_mi_to_center, mi_none: none.median_mi_to_center,
    over2_hv: Math.round(hv.pct_tracts_over_2mi) + "%", cov_bk: bk.pct_within_1mi + "%",
    cov_q1: q1.pct_pop_within_1mi + "%", cov_q4: q4.pct_pop_within_1mi + "%", rho_inc_ex: S.spearman_exposed.income.toFixed(2),
    pop_hvlow: fmtInt(hvl.pop), cov_hvlow: hvl.pct_pop_within_1mi + "%",
    site_before: fmtPct(S.siting.hv_pop_covered_now / S.siting.hv_pop), site_after: fmtPct(S.siting.hv_pop_covered_after / S.siting.hv_pop),
    site_max: fmtPct(S.siting.hv_pop_max_coverable / S.siting.hv_pop),
    n_311: fmtInt(F.n_311), pct311_nofvi: F.pct_311_no_fvi + "%", pct311_outz: F.pct_311_outside_zones + "%",
    sens80: S.sensitivity.fvi80_high_pct_within_1mi + "%",
  };
  document.querySelectorAll("[data-k]").forEach(el => (el.textContent = k[el.dataset.k] ?? "–"));
}
function buildStats() {
  const hv = grp("High FVI (classes"), none = grp("No flood"), bk = S.hv_by_boro.find(b => b.boroname === "Brooklyn");
  const tiles = [
    [hv.pct_pop_within_1mi + "%", "red", "of High-FVI residents live within 1 mile of an evacuation center"],
    [none.pct_pop_within_1mi + "%", "blue", "of residents with no flood exposure do"],
    [bk.pct_within_1mi + "%", "red", "of High-FVI residents in Brooklyn, home to the most High-FVI residents"],
    [fmtPct(S.siting.hv_pop_max_coverable / S.siting.hv_pop), "", "maximum reachable within 1 mile from dry sites, so transportation has to close the rest"],
  ];
  document.getElementById("stats").innerHTML = tiles.map(([v, c, l]) => `<div class="stat"><div class="v ${c}">${v}</div><div class="l">${l}</div></div>`).join("");
}

// ---------- map
function fillExpr(L) {
  let b = L.fixed;
  if (!b) {
    const vals = tracts.features.map(f => f.properties[L.id]).filter(v => v != null).sort(d3.ascending);
    b = [1, 2, 3, 4, 5].map(i => d3.quantileSorted(vals, i / 6));
    L.ticks = [L.fmt(vals[0]), ...b.map(L.fmt), L.fmt(vals[vals.length - 1])];
  }
  const e = ["step", ["coalesce", ["get", L.id], -9999], "#eeeeee", -9998, L.colors[0]];
  b.forEach((x, i) => e.push(x, L.colors[i + 1]));
  return e;
}
function setLayer(id) {
  const L = map._layers.find(l => l.id === id);
  document.querySelectorAll(".layers button").forEach(b => b.classList.toggle("on", b.dataset.id === id));
  map.setPaintProperty("tract-fill", "fill-color", fillExpr(L));
  document.getElementById("layerDesc").textContent = L.desc;
  const n = L.colors.length, t = L.ticks || [];
  const lab = t.length === n + 1 ? t.map(x => `<span>${x}</span>`).join("")
            : t.map(x => `<span>${x}</span>`).join("");
  document.getElementById("legend").innerHTML = `<div class="legend">${L.colors.map(c => `<span style="background:${c}"></span>`).join("")}</div>
     <div class="legend-labels">${t.length === n ? t.map(x => `<span style="flex:1;text-align:center">${x}</span>`).join("") : lab}</div>`;
}
function buildMap(D) {
  const layers = LAYERS();
  document.getElementById("layers").innerHTML = layers.map(L => `<button data-id="${L.id}">${L.label}</button>`).join("");
  map = new maplibregl.Map({ container: "mapEl", style: "https://basemaps.cartocdn.com/gl/positron-gl-style/style.json",
    center: [-73.94, 40.68], zoom: 9.9, attributionControl: { compact: true }, cooperativeGestures: true });
  map._layers = layers;
  map.addControl(new maplibregl.NavigationControl({ showCompass: false }), "top-right");
  const buffers = { type: "FeatureCollection", features: D.centers.features.map(f => turf.circle(f.geometry.coordinates, 1, { units: "miles", steps: 48 })) };
  map.on("load", () => {
    const firstLabel = map.getStyle().layers.find(l => l.type === "symbol")?.id;
    map.addSource("tracts", { type: "geojson", data: D.tracts, promoteId: "GEOID" });
    map.addSource("zones", { type: "geojson", data: D.zones });
    map.addSource("centers", { type: "geojson", data: D.centers });
    map.addSource("buffers", { type: "geojson", data: buffers });
    map.addSource("prop", { type: "geojson", data: D.prop });
    map.addLayer({ id: "tract-fill", type: "fill", source: "tracts", paint: { "fill-color": "#ddd", "fill-opacity": 0.85 } }, firstLabel);
    map.addLayer({ id: "tract-line", type: "line", source: "tracts", paint: { "line-color": "#fff", "line-width": 0.3 } }, firstLabel);
    map.addLayer({ id: "zones", type: "fill", source: "zones", layout: { visibility: "none" },
      paint: { "fill-color": ["interpolate", ["linear"], ["get", "zone"], 1, "#e9a23b", 6, "#f7e3bf"], "fill-opacity": 0.45 } });
    map.addLayer({ id: "zones-line", type: "line", source: "zones", layout: { visibility: "none" }, paint: { "line-color": "#c98419", "line-width": 0.6 } });
    map.addLayer({ id: "tract-hv", type: "line", source: "tracts", filter: [">=", ["get", "fvi"], 4], layout: { visibility: "none" },
      paint: { "line-color": RED, "line-width": 1.3 } });
    map.addLayer({ id: "tract-hover", type: "line", source: "tracts",
      paint: { "line-color": INK, "line-width": ["case", ["boolean", ["feature-state", "hover"], false], 2, 0] } });
    map.addLayer({ id: "buffers", type: "fill", source: "buffers", layout: { visibility: "none" }, paint: { "fill-color": BLUE, "fill-opacity": 0.1, "fill-outline-color": BLUE } });
    map.addLayer({ id: "centers", type: "circle", source: "centers",
      paint: { "circle-radius": ["interpolate", ["linear"], ["zoom"], 9, 3.5, 13, 7], "circle-color": "#fff", "circle-stroke-color": INK, "circle-stroke-width": 2 } });
    map.addLayer({ id: "prop", type: "circle", source: "prop", layout: { visibility: "none" },
      paint: { "circle-radius": 9, "circle-color": GOLD, "circle-stroke-color": "#fff", "circle-stroke-width": 2 } });
    map.addLayer({ id: "prop-label", type: "symbol", source: "prop", layout: { visibility: "none", "text-field": ["to-string", ["get", "rank"]], "text-size": 11,
      "text-font": ["Open Sans Bold"], "text-allow-overlap": true }, paint: { "text-color": "#fff" } });
    setLayer("fvi");

    let hovered = null;
    map.on("mousemove", "tract-fill", e => {
      const f = e.features[0];
      if (hovered !== null) map.setFeatureState({ source: "tracts", id: hovered }, { hover: false });
      hovered = f.id; map.setFeatureState({ source: "tracts", id: hovered }, { hover: true });
      readout(f.properties);
    });
    map.on("mouseleave", "tract-fill", () => { if (hovered !== null) map.setFeatureState({ source: "tracts", id: hovered }, { hover: false }); hovered = null; });
    map.on("click", "centers", e => {
      const p = e.features[0].properties;
      new maplibregl.Popup({ offset: 8 }).setLngLat(e.lngLat).setHTML(`<b>${p.bldg_name}</b><br>${p.bldg_add}, ${p.city}`).addTo(map);
    });
    map.on("mouseenter", "centers", () => (map.getCanvas().style.cursor = "pointer"));
    map.on("mouseleave", "centers", () => (map.getCanvas().style.cursor = ""));
  });
  document.querySelectorAll(".layers button").forEach(b => (b.onclick = () => setLayer(b.dataset.id)));
  const vis = (ids, on) => ids.forEach(id => map.setLayoutProperty(id, "visibility", on ? "visible" : "none"));
  tgCenters.onchange = e => vis(["centers"], e.target.checked);
  tgBuffers.onchange = e => vis(["buffers"], e.target.checked);
  tgZones.onchange = e => vis(["zones", "zones-line"], e.target.checked);
  tgHV.onchange = e => vis(["tract-hv"], e.target.checked);
  tgProp.onchange = e => vis(["prop", "prop-label"], e.target.checked);
}
function readout(p) {
  document.getElementById("readout").innerHTML = `<div class="t">${p.ntaname}</div>
  <div class="muted">${p.boroname} · tract ${p.GEOID.slice(5)} · ${p.evac_zone ? "evac zone " + p.evac_zone : "outside evac zones"}</div>
  <dl><dt>Population</dt><dd>${fmtInt(p.pop)}</dd>
  <dt>FVI 2050s / 2080s</dt><dd>${p.fvi} / ${p.fvi_80s}</dd><dt>Social susceptibility</dt><dd>${p.fshri ?? "–"}</dd>
  <dt>Median income</dt><dd>${fmtUsd(p.med_hh_income)}</dd><dt>${S.rent_short}</dt><dd>${fmtPct(p.rent_val)}</dd>
  <dt>Age 65+</dt><dd>${fmtPct(p.pct_65plus)}</dd>
  <dt>Miles to center</dt><dd>${(+p.mi_to_center).toFixed(2)}</dd><dt>Centers within 2 mi</dt><dd>${p.centers_within_2mi}</dd>
  <dt>Gap score</dt><dd style="color:${p.gap > 0.15 ? RED : "inherit"}">${(+p.gap).toFixed(2)}</dd></dl>`;
}
function flyToNTA(nta) {
  const fs = tracts.features.filter(f => f.properties.ntaname === nta);
  if (!fs.length) return;
  document.getElementById("map").scrollIntoView({ behavior: "smooth" });
  setLayer("gap");
  setTimeout(() => map.fitBounds(turf.bbox({ type: "FeatureCollection", features: fs }), { padding: 80, maxZoom: 13.5 }), 450);
}

// ---------- charts
const W = id => document.getElementById(id).clientWidth || 520;
function chartBoro() {
  const data = S.hv_by_boro.flatMap(b => [
    { boro: b.boroname, part: "Within 1 mi", n: b.pop * b.pct_within_1mi / 100 },
    { boro: b.boroname, part: "Farther than 1 mi", n: b.pop * (1 - b.pct_within_1mi / 100) }]);
  const order = S.hv_by_boro.slice().sort((a, b) => b.pop - a.pop).map(d => d.boroname);
  document.getElementById("chartBoro").append(Plot.plot({
    width: W("chartBoro"), height: 250, marginLeft: 100, style: { fontSize: "12px" },
    x: { label: "High-FVI residents →", tickFormat: "s", grid: true }, y: { label: null, domain: order },
    color: { legend: true, domain: ["Within 1 mi", "Farther than 1 mi"], range: [BLUE, "#e3c3c8"] },
    marks: [Plot.barX(data, { y: "boro", x: "n", fill: "part", order: ["Within 1 mi", "Farther than 1 mi"] }),
      Plot.text(S.hv_by_boro, { y: "boroname", x: "pop", text: d => d.pct_within_1mi + "% covered", dx: 6, textAnchor: "start", fontFamily: "IBM Plex Mono" }),
      Plot.ruleX([0])],
  }));
}
function chartCoverage() {
  const order = ["No flood", "Highest-income", "All NYC", "Lowest-income", "Most r", "Least r", "In evacuation", "Any flood", "High FVI + above", "High FVI + below", "High FVI (classes"];
  const data = order.map(grp).filter(Boolean);
  const color = d => d.group.startsWith("High FVI") ? RED : d.group.startsWith("No flood") ? BLUE : d.group.startsWith("All") ? INK : GREY;
  document.getElementById("chartCoverage").append(Plot.plot({
    width: W("chartCoverage"), height: 360, marginLeft: 230, style: { fontSize: "12px" },
    x: { domain: [0, 100], label: "% of residents within 1 mi →", grid: true }, y: { label: null, domain: data.map(d => d.group) },
    marks: [Plot.barX(data, { y: "group", x: "pct_pop_within_1mi", fill: color }),
      Plot.text(data, { y: "group", x: "pct_pop_within_1mi", text: d => d.pct_pop_within_1mi + "%", dx: 4, textAnchor: "start", fontFamily: "IBM Plex Mono" }),
      Plot.ruleX([0])],
  }));
}
function chartScatter() {
  const data = tracts.features.map(f => f.properties).filter(p => p.fvi >= 1 && p.med_hh_income);
  document.getElementById("chartScatter").append(Plot.plot({
    width: W("chartScatter"), height: 340, marginLeft: 44, style: { fontSize: "11px" }, grid: true,
    x: { label: "Median household income →", tickFormat: d => "$" + d3.format("~s")(d) }, y: { label: "↑ Miles to nearest center" },
    color: { legend: true, domain: ["Moderate (FVI 1–3)", "High (FVI 4–5)"], range: ["#8fb3d6", RED] },
    marks: [Plot.ruleY([1], { stroke: INK, strokeDasharray: "4,3" }),
      Plot.text([{ y: 1, t: "1 mile" }], { y: "y", text: "t", frameAnchor: "right", dy: -7, fill: INK }),
      Plot.dot(data, { x: "med_hh_income", y: "mi_to_center", fill: "fvi_group", r: 2.4, fillOpacity: 0.7,
        title: d => `${d.ntaname}\n${fmtUsd(d.med_hh_income)} · ${d.mi_to_center.toFixed(1)} mi · FVI ${d.fvi}` }),
      Plot.linearRegressionY(data, { x: "med_hh_income", y: "mi_to_center", stroke: INK, strokeWidth: 1 })],
  }));
}
function buildTable() {
  const cols = [["group", "Group"], ["tracts", "Tracts"], ["pop", "Residents"], ["pct_pop_within_1mi", "% ≤ 1 mi"], ["median_mi_to_center", "Median mi"],
    ["pct_tracts_over_2mi", "% tracts > 2 mi"], ["median_income", "Median income"], ["pct_rent", "% " + S.rent_short.toLowerCase()], ["pct_65plus", "% 65+"]];
  const f = (k, v) => k === "pop" ? fmtInt(v) : k === "median_income" ? fmtUsd(v) : v;
  document.getElementById("cmpTable").innerHTML = `<thead><tr>${cols.map(c => `<th>${c[1]}</th>`).join("")}</tr></thead><tbody>${
    S.comparison.map(r => `<tr class="${r.group.startsWith("High FVI") ? "key" : ""}">${cols.map(([k]) => `<td>${f(k, r[k])}</td>`).join("")}</tr>`).join("")}</tbody>`;
}
function buildCases() {
  const blurb = {
    "Spring Creek-Starrett City": "Starrett City is one of the largest subsidized housing complexes in the US. It sits on Jamaica Bay in zone 2, and its residents are mostly low-income renters.",
    "Rockaway Beach-Arverne-Edgemere": "A zone-1 peninsula that was devastated by Sandy, with the highest FVI in the city. The nearest center is across the bay.",
    "East Harlem (South)": "Waterfront public housing in zone 1, with very high renter and poverty rates. It's close to centers in absolute terms, but need is the highest in Manhattan.",
  };
  document.getElementById("caseCards").innerHTML = S.cases.map(c => `<div class="card" data-nta="${c.ntaname}">
    <div class="type">${c.boroname} · evac zone ${c.zone ?? "–"}</div><h3>${c.ntaname}</h3>
    <p style="font-size:.88rem;color:var(--ink2)">${blurb[c.ntaname] || ""}</p>
    <dl><dt>Residents</dt><dd>${fmtInt(c.pop)}</dd><dt>Mean FVI (2050s)</dt><dd>${c.fvi.toFixed(1)}</dd><dt>Median income</dt><dd>${fmtUsd(c.inc)}</dd>
    <dt>${S.rent_short}</dt><dd>${fmtPct(c.rent)}</dd><dt>Median mi to center</dt><dd>${c.mi.toFixed(1)}</dd>
    <dt>Gap score</dt><dd style="color:${RED}">${c.gap.toFixed(2)}</dd></dl><div class="go">→ show on map</div></div>`).join("");
  document.querySelectorAll(".card").forEach(el => (el.onclick = () => flyToNTA(el.dataset.nta)));
}
function buildProposals() {
  document.getElementById("propList").innerHTML = S.proposals.map(p => `<li data-nta="${p.nta}"><span class="r">${p.rank}</span>
    <span><span class="n">near ${p.nta}</span><br><span class="b">${p.boro} · reaches ${p.tracts_covered} High-FVI tracts</span></span>
    <span class="p">+${fmtInt(p.new_pop_covered)}</span></li>`).join("");
  document.querySelectorAll(".proposals li").forEach(el => (el.onclick = () => {
    tgProp.checked = true; ["prop", "prop-label"].forEach(id => map.setLayoutProperty(id, "visibility", "visible"));
    tgHV.checked = true; map.setLayoutProperty("tract-hv", "visibility", "visible");
    document.getElementById("map").scrollIntoView({ behavior: "smooth" });
    const f = S.proposals.find(p => p.nta === el.dataset.nta);
    setTimeout(() => {
      const feat = window._prop.features.find(x => x.properties.rank === f.rank);
      if (feat) map.flyTo({ center: feat.geometry.coordinates, zoom: 12.5 });
    }, 450);
  }));
}
function chartTimeline() {
  const m = S.future.monthly, kinds = Object.keys(m).filter(k => k !== "months");
  const data = m.months.flatMap((mm, i) => kinds.map(k => ({ date: new Date(mm + "-01T12:00"), kind: k, n: m[k][i] })));
  document.getElementById("chartTimeline").append(Plot.plot({
    width: W("chartTimeline"), height: 260, marginLeft: 44, style: { fontSize: "11px" },
    color: { legend: true, domain: ["Sewer Backup", "Catch Basin Clogged/Flooding", "Street Flooding", "Manhole Overflow", "Highway Flooding"],
      range: [BLUE, "#7fa9cf", "#2a9d8f", GOLD, "#c7cdd4"] },
    y: { label: "complaints / month", grid: true }, x: { label: null },
    marks: [Plot.areaY(data, { x: "date", y: "n", fill: "kind", curve: "step" }),
      Plot.text([{ d: new Date("2021-09-01"), t: "Ida" }, { d: new Date("2023-09-01"), t: "Sep 29" }], { x: "d", frameAnchor: "top", text: "t", dy: 6, fill: INK, fontWeight: 500 }),
      Plot.ruleY([0])],
  }));
}
