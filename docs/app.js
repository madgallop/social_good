// NYC evacuation-center equity dashboard (NYCEM-only core).
// Reads docs/data/bundle.js (window.DATA) or the JSON files, all written by analysis/build_dashboard_data.py
const fmtPct = v => (v == null ? "–" : Math.round(v * 100) + "%");
const fmtInt = d3.format(",");
const p1 = v => (+v).toFixed(1) + "%";   // one decimal for every percentage
const fmtUsd = v => (v == null ? "–" : "$" + d3.format(",.0f")(v));
const FVI = "#0a5fd6", FVI_LIGHT = "#8cc8ff", BASE = "#6b7078";   // FVI blue = map FVI layer; BASE = comparison gray
const RED = "#ff1f8e", BLUE = "#00b368", GREY = "#dcdcd6", MIDGREY = "#b9bcc1", INK = "#1d1630", GOLD = "#b6f000";   // y2k: hot pink / neon green / lime

let tracts, S, map;
const LAYERS = () => [
  { id: "fvi", label: "Flood Vulnerability Index (2050s)", desc: "FVI class for 2050s storm surge / tidal flooding. 0 = no residential exposure; 1–5 = vulnerability class among exposed tracts.",
    fixed: [0.5, 1.5, 2.5, 3.5, 4.5], colors: ["#f4f6f8", "#d3ecff", "#9fd2ff", "#5cb2ff", "#1f8bff", "#0a5fd6"], ticks: ["0", "1", "2", "3", "4", "5"] },
  { id: "mi_to_center", label: "Miles to nearest evacuation center", desc: "Straight-line distance from the tract's interior point to the closest NYCEM evacuation center.",
    fixed: [0.5, 1, 2, 3, 5], colors: ["#fff7ee", "#ffe0c2", "#ffbf85", "#ff9a47", "#f07116", "#b84d00"], ticks: ["0", "½", "1", "2", "3", "5+"] },
  { id: "gap", label: "Need − coverage gap", desc: `Red = farther from a center than need suggests. Need = FVI + low income + ${S.rent_short.toLowerCase()} share (percentiles).`,
    fixed: [-0.4, -0.15, 0.15, 0.4], colors: ["#00b368", "#9ff2b9", "#f3eff5", "#ff9fd0", "#ff1f8e"], ticks: ["better covered", "", "", "", "", "under-covered"] },
  { id: "med_hh_income", label: "Median household income", desc: "ACS 2020–24 5-year estimate.",
    colors: ["#f3fff0", "#cfffc2", "#93f77d", "#45e04a", "#00b368", "#007a47"], fmt: v => "$" + d3.format(".2s")(v) },
  { id: "rent_val", label: `${S.rent_short} share`, desc: `Share of ${S.rent_label}.`,
    colors: ["#fbffe8", "#effcb0", "#d6f56a", "#b6e32b", "#86b800", "#567a00"], fmt: fmtPct },
];

(window.DATA ? Promise.resolve(window.DATA) : Promise.all(["tracts", "centers", "proposed_centers", "zones", "summary"].map(f =>
  fetch(`data/${f}.${f === "summary" ? "json" : "geojson"}`).then(r => r.json())))
  .then(([tracts, centers, prop, zones, summary]) => ({ tracts, centers, prop, zones, summary })))
.then(D => {
  tracts = D.tracts; S = D.summary; window._prop = D.prop;
  fillText(); buildStats(); buildMap(D);
  chartBoro(); chartCoverage(); chartBox(); chartScatter(); buildTable(); buildCases(); buildProposals(); buildGapExamples();
}).catch(e => {
  console.error(e);
  document.body.insertAdjacentHTML("afterbegin", `<div style="padding:14px;background:#fff3cd;font-family:monospace">Couldn't load data: ${e}</div>`);
});

// ---------- text + tiles
const grp = name => S.comparison.find(d => d.group.startsWith(name));
function fillText() {
  const hv = grp("High FVI (classes"), none = grp("No flood"), ex = grp("Any flood"), q1 = grp("Lowest-income"), q4 = grp("Highest-income"),
        hvl = grp("High FVI + below"), bk = S.hv_by_boro.find(b => b.boroname === "Brooklyn");
  const k = {
    n_centers: S.n_centers, n_tracts: fmtInt(S.n_tracts), rent_word: S.rent_short.toLowerCase().replace("renters", "renter"),
    n_exposed: fmtInt(ex.tracts), n_hv: hv.tracts, pop_hv: fmtInt(hv.pop),
    cov_hv: p1(hv.pct_pop_within_1mi), cov_none: p1(none.pct_pop_within_1mi), mi_hv: hv.median_mi_to_center, mi_none: none.median_mi_to_center,
    over2_hv: Math.round(hv.pct_tracts_over_2mi) + "%", cov_bk: p1(bk.pct_within_1mi),
    cov_q1: p1(q1.pct_pop_within_1mi), cov_q4: p1(q4.pct_pop_within_1mi), r_fvi: S.corr.fvi.toFixed(2), r_inc: S.corr.income.toFixed(2), r_rent: S.corr.rent.toFixed(2),
    mi_rb_hi: grp("Most r").median_mi_to_center, mi_rb_lo: grp("Least r").median_mi_to_center,
    cov_hvrb: p1(grp("High FVI + above").pct_pop_within_1mi),
    car_hvlow: hvl.pct_no_vehicle != null ? p1(hvl.pct_no_vehicle) : "–", car_all: grp("All NYC").pct_no_vehicle != null ? p1(grp("All NYC").pct_no_vehicle) : "–",
    pop_hvlow: fmtInt(hvl.pop), cov_hvlow: p1(hvl.pct_pop_within_1mi),
    site_before: p1(100 * S.siting.hv_pop_covered_now / S.siting.hv_pop), site_after: p1(100 * S.siting.hv_pop_covered_after / S.siting.hv_pop),
    site_max: p1(100 * S.siting.hv_pop_max_coverable / S.siting.hv_pop),
    unreachable: p1(100 - 100 * S.siting.hv_pop_max_coverable / S.siting.hv_pop),
    sens80: p1(S.sensitivity.fvi80_high_pct_within_1mi), sens_cur: p1(S.sensitivity.fvi_cur_high_pct_within_1mi),
    n_cand: fmtInt(S.siting.n_candidates),
  };
  document.querySelectorAll("[data-k]").forEach(el => (el.textContent = k[el.dataset.k] ?? "–"));
}
function buildStats() {
  const hv = grp("High FVI (classes"), none = grp("No flood"), bk = S.hv_by_boro.find(b => b.boroname === "Brooklyn");
  const tiles = [
    [p1(hv.pct_pop_within_1mi), "fvi", "of residents in high flood-vulnerability tracts live within 1 mile of an evacuation center"],
    [p1(none.pct_pop_within_1mi), "base", "of residents in tracts with no flood exposure live within 1 mile of an evacuation center"],
    [p1(bk.pct_within_1mi), "fvi", "of high flood-vulnerability residents in Brooklyn, the borough with the most, live within 1 mile of a center"],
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
    center: [-73.94, 40.68], zoom: 9.9, minZoom: 9, maxZoom: 13.5,
    maxBounds: [[-74.6, 40.35], [-73.3, 41.05]], attributionControl: { compact: true }, cooperativeGestures: true });
  map._layers = layers;
  map.addControl(new maplibregl.NavigationControl({ showCompass: false }), "top-right");
  const buffers = { type: "FeatureCollection", features: D.centers.features.map(f => turf.circle(f.geometry.coordinates, 1, { units: "miles", steps: 48 })) };
  map.on("load", () => {
    // basemap clean-up: tract data is the story, so hide buildings, POIs, house numbers, road names, transit
    const KEEP_LABELS = /place|water|park_name/i;
    map.getStyle().layers.forEach(l => {
      if (/building|poi|housenumber|aeroway|transit|railway|rail|roadname|highway_name|road_label|landcover|landuse|park/i.test(l.id)
          && !KEEP_LABELS.test(l.id)) map.setLayoutProperty(l.id, "visibility", "none");
    });
    const firstLabel = undefined;   // add data layers on top of everything; place labels are moved back above below
    map.addSource("tracts", { type: "geojson", data: D.tracts, promoteId: "GEOID" });
    map.addSource("zones", { type: "geojson", data: D.zones });
    map.addSource("centers", { type: "geojson", data: D.centers });
    map.addSource("buffers", { type: "geojson", data: buffers });
    map.addSource("prop", { type: "geojson", data: D.prop });
    map.addLayer({ id: "tract-fill", type: "fill", source: "tracts", paint: { "fill-color": "#ddd", "fill-opacity": 0.85 } }, firstLabel);
    map.addLayer({ id: "tract-line", type: "line", source: "tracts", paint: { "line-color": "#ffffff", "line-width": 0.4, "line-opacity": 0.7 } }, firstLabel);
    // neon glow: a wide blurred line underneath, a thin bright core on top
    map.addLayer({ id: "zones-glow", type: "line", source: "zones", layout: { visibility: "none" },
      paint: { "line-color": "#b026ff", "line-width": 5, "line-blur": 4, "line-opacity": 0.3 } });
    map.addLayer({ id: "zones-line", type: "line", source: "zones", layout: { visibility: "none" },
      paint: { "line-color": "#b026ff", "line-width": 1.1 } });
    map.addLayer({ id: "tract-hv-glow", type: "line", source: "tracts", filter: [">=", ["get", "fvi"], 4], layout: { visibility: "none" },
      paint: { "line-color": "#00e5ff", "line-width": 5, "line-blur": 4, "line-opacity": 0.35 } });
    map.addLayer({ id: "tract-hv", type: "line", source: "tracts", filter: [">=", ["get", "fvi"], 4], layout: { visibility: "none" },
      paint: { "line-color": "#00d4f0", "line-width": 1.1 } });
    map.addLayer({ id: "tract-hover", type: "line", source: "tracts",
      paint: { "line-color": "#8e9299", "line-width": ["case", ["boolean", ["feature-state", "hover"], false], 2, 0] } });
    map.addLayer({ id: "buffers", type: "fill", source: "buffers", layout: { visibility: "none" }, paint: { "fill-color": "#4a4f57", "fill-opacity": 0.14 } });
    map.addLayer({ id: "centers", type: "circle", source: "centers",
      paint: { "circle-radius": ["interpolate", ["linear"], ["zoom"], 9, 3.5, 13, 7], "circle-color": "#ffffff", "circle-stroke-color": "#a3a7ad", "circle-stroke-width": 1.5 } });
    map.addLayer({ id: "prop", type: "circle", source: "prop", layout: { visibility: "none" },
      paint: { "circle-radius": 10, "circle-color": GOLD, "circle-stroke-color": "#a3a7ad", "circle-stroke-width": 1 } });
    map.addLayer({ id: "prop-label", type: "symbol", source: "prop", layout: { visibility: "none", "text-field": ["to-string", ["get", "rank"]], "text-size": 11,
      "text-font": ["Open Sans Bold"], "text-allow-overlap": true }, paint: { "text-color": INK } });
    map.getStyle().layers.filter(l => l.type === "symbol" && KEEP_LABELS.test(l.id)).forEach(l => map.moveLayer(l.id));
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
  tgZones.onchange = e => vis(["zones-glow", "zones-line"], e.target.checked);
  tgHV.onchange = e => vis(["tract-hv-glow", "tract-hv"], e.target.checked);
  tgProp.onchange = e => vis(["prop", "prop-label"], e.target.checked);
}
function readout(p) {
  const fviText = p.fvi === 0 ? "no exposure" : `class ${p.fvi}${p.fvi >= 4 ? " (high)" : ""}`;
  // tract label from GEOID: last 6 digits, e.g. 059000 -> 590, 031401 -> 314.01
  const code = p.GEOID.slice(-6), tractNo = String(+code.slice(0, 4)) + (code.slice(4) === "00" ? "" : "." + code.slice(4));
  document.getElementById("readout").innerHTML = `<div class="t">${p.ntaname} (tract ${tractNo})</div>
  <div class="muted">${p.boroname}</div>
  <div class="muted">${p.evac_zone ? "Evacuation zone " + p.evac_zone : "Outside evacuation zones"}</div>
  <dl><dt>Residents</dt><dd>${fmtInt(p.pop)}</dd>
  <dt>Flood vulnerability (2050s)</dt><dd>${fviText}</dd>
  <dt>Median income</dt><dd>${fmtUsd(p.med_hh_income)}</dd><dt>${S.rent_short}</dt><dd>${fmtPct(p.rent_val)}</dd>
  <dt>Miles to nearest center</dt><dd>${(+p.mi_to_center).toFixed(1)}</dd>
  <dt>Need − coverage gap</dt><dd style="color:${p.gap > 0.15 ? RED : "inherit"}">${(+p.gap).toFixed(2)}</dd></dl>`;
}
function flyToNTA(nta) {
  if (document.fullscreenElement) document.exitFullscreen();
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
    width: W("chartBoro"), height: 270, marginLeft: 100, marginBottom: 46, marginRight: 110, style: { fontSize: "12px" },
    x: { label: "High-FVI residents", labelAnchor: "center", labelOffset: 38, tickFormat: "s", grid: true, labelArrow: "none" }, y: { label: null, domain: order },
    color: { legend: true, domain: ["Within 1 mi", "Farther than 1 mi"], range: [BLUE, "#ffc2e2"] },
    marks: [Plot.barX(data, { y: "boro", x: "n", fill: "part", order: ["Within 1 mi", "Farther than 1 mi"] }),
      Plot.text(S.hv_by_boro, { y: "boroname", x: "pop", text: d => p1(d.pct_within_1mi) + " covered", dx: 6, textAnchor: "start", fontFamily: "IBM Plex Sans, system-ui, sans-serif" }),
      Plot.ruleX([0])],
  }));
}
function chartCoverage() {
  const order = ["No flood", "Highest-income", "All NYC", "Lowest-income", "Most r", "Least r", "In evacuation", "Any flood", "High FVI + above", "High FVI + below", "High FVI (classes"];
  const data = order.map(grp).filter(Boolean);
  const color = d => d.group.startsWith("High FVI") ? FVI : d.group.startsWith("No flood") ? BASE : d.group.startsWith("All") ? MIDGREY : GREY;
  document.getElementById("chartCoverage").append(Plot.plot({
    width: W("chartCoverage"), height: 380, marginLeft: 230, marginBottom: 46, style: { fontSize: "12px" },
    x: { domain: [0, 100], label: "% of residents within 1 mile", labelAnchor: "center", labelOffset: 40, grid: true, labelArrow: "none" }, y: { label: null, domain: data.map(d => d.group) },
    marks: [Plot.barX(data, { y: "group", x: "pct_pop_within_1mi", fill: color }),
      Plot.text(data, { y: "group", x: "pct_pop_within_1mi", text: d => p1(d.pct_pop_within_1mi), dx: 4, textAnchor: "start", fontFamily: "IBM Plex Sans, system-ui, sans-serif" }),
      Plot.ruleX([0])],
  }));
}
function chartBox() {
  // Week 4-style boxplot: distance to nearest center for each flood-exposure group
  const order = ["No exposure (0)", "Moderate (FVI 1–3)", "High (FVI 4–5)"];
  const data = tracts.features.map(f => f.properties);
  document.getElementById("chartBox").append(Plot.plot({
    width: W("chartBox"), height: 230, marginLeft: 150, marginBottom: 46, style: { fontSize: "12px" },
    x: { label: "Miles to nearest evacuation center", labelAnchor: "center", labelOffset: 38, grid: true, labelArrow: "none", domain: [0, 8.5] },
    y: { label: null, domain: order },
    color: { domain: order, range: [BASE, FVI_LIGHT, FVI] },
    marks: [Plot.boxX(data, { y: "fvi_group", x: "mi_to_center", fill: "fvi_group", stroke: "#4a4f57", r: 1.6, fillOpacity: 0.85 }),
      Plot.ruleX([1], { stroke: RED, strokeDasharray: "4,3" }),
      Plot.text([{ x: 1, t: "1 mile" }], { x: "x", text: "t", frameAnchor: "top", dy: -8, fill: RED, fontWeight: 500 })],
  }));
}
function chartScatter() {
  const data = tracts.features.map(f => f.properties).filter(p => p.fvi >= 1 && p.med_hh_income);
  document.getElementById("chartScatter").append(Plot.plot({
    width: W("chartScatter"), height: 360, marginLeft: 50, marginBottom: 46, inset: 8, style: { fontSize: "11px" }, grid: true,
    x: { label: "Median household income", labelAnchor: "center", labelOffset: 38, tickFormat: d => "$" + d3.format("~s")(d), labelArrow: "none" }, y: { label: "Miles to nearest center", labelArrow: "none", domain: [0, 8.5] },
    color: { legend: true, domain: ["Moderate (FVI 1–3)", "High (FVI 4–5)"], range: [FVI_LIGHT, FVI] },
    marks: [Plot.ruleY([1], { stroke: INK, strokeDasharray: "4,3" }),
      
      Plot.dot(data, { x: "med_hh_income", y: "mi_to_center", fill: "fvi_group", r: 2.4, fillOpacity: 0.7, clip: true,
        title: d => `${d.ntaname}\n${fmtUsd(d.med_hh_income)} · ${d.mi_to_center.toFixed(1)} mi · FVI ${d.fvi}` }),
      Plot.text([{ y: 1, t: "1 mile" }], { y: "y", text: "t", frameAnchor: "left", textAnchor: "start", dx: 4, dy: -7, fill: INK,
        stroke: "white", strokeWidth: 3, paintOrder: "stroke", fontWeight: 500 }),
      ],
  }));
}
function buildTable() {
  const cols = [["group", "Group"], ["tracts", "Tracts"], ["pop", "Residents"], ["pct_pop_within_1mi", "% ≤ 1 mi"], ["median_mi_to_center", "Median mi"],
    ["pct_tracts_over_2mi", "% tracts > 2 mi"], ["median_income", "Median income"], ["pct_rent", "% " + S.rent_short.toLowerCase()]];
  const f = (k, v) => k === "group" ? v : k === "pop" || k === "tracts" ? fmtInt(v) : k === "median_income" ? fmtUsd(v)
                   : k === "median_mi_to_center" ? (+v).toFixed(2) : (+v).toFixed(1);
  document.getElementById("cmpTable").innerHTML = `<thead><tr>${cols.map(c => `<th>${c[1]}</th>`).join("")}</tr></thead><tbody>${
    S.comparison.map(r => `<tr>${cols.map(([k]) => `<td>${f(k, r[k])}</td>`).join("")}</tr>`).join("")}</tbody>`;
}
function buildCases() {
  // short context per case study (update if the top cases change after a rerun)
  const blurb = {
    "Brighton Beach": "A zone-1 neighborhood on the Coney Island shore with the highest FVI class. Many residents are older adults, and most households have no car. The nearest center is nearly 3 miles inland.",
    "Rockaway Beach-Arverne-Edgemere": "A zone-1 peninsula that was devastated by Sandy, with some of the highest FVI scores in the city. The nearest center is across Jamaica Bay, more than 7 miles away.",
    "Throgs Neck-Schuylerville": "A waterfront neighborhood on the Bronx shore. Incomes are higher and most households own cars, so its gap comes mainly from distance and rent burden rather than poverty.",
    "Spring Creek-Starrett City": "Starrett City is one of the largest subsidized housing complexes in the US. It sits on Jamaica Bay in zone 2, and its residents are mostly low-income.",
    "East Harlem (South)": "Waterfront public housing in zone 1, with very high poverty rates.",
  };
  document.getElementById("caseCards").innerHTML = S.cases.map(c => `<div class="pcard">
    <h3>${c.ntaname}</h3>
    <p class="meta">${c.boroname}, evacuation zone ${c.zone ?? "–"}</p>
    <p>${blurb[c.ntaname] || ""}</p>
    <dl><dt>Residents</dt><dd>${fmtInt(c.pop)}</dd><dt>Mean FVI (2050s)</dt><dd>${c.fvi.toFixed(1)}</dd>
    <dt>Median income</dt><dd>${fmtUsd(c.inc)}</dd><dt>${S.rent_short}</dt><dd>${fmtPct(c.rent)}</dd>
    <dt>Median miles to a center</dt><dd>${c.mi.toFixed(1)}</dd><dt>Gap score</dt><dd>${c.gap.toFixed(2)}</dd></dl>
    <a class="maplink" data-nta="${c.ntaname}">Show on map</a></div>`).join("");
  document.querySelectorAll("#caseCards .maplink").forEach(el => (el.onclick = e => { e.preventDefault(); flyToNTA(el.dataset.nta); }));
}
// named neighborhoods in the slide text jump to the map
document.querySelectorAll(".maplink").forEach(el => (el.onclick = e => { e.preventDefault(); flyToNTA(el.dataset.nta); }));
function buildGapExamples() {
  // worked example of the gap score: the highest- and lowest-gap tracts in the city
  const [hi, lo] = S.gap_examples, f = v => (+v).toFixed(2), sg = v => (v > 0 ? "+" : "") + f(v);
  const rows = [["Flood vulnerability ranking", "r_fvi"], ["Low-income ranking", "r_lowinc"], [`${S.rent_short} ranking`, "r_rent"]];
  document.getElementById("gapExamples").innerHTML = `<thead><tr><th></th>
      <th>${hi.nta} (tract ${hi.tract})<br><span class="muted">highest gap in the city</span></th>
      <th>${lo.nta} (tract ${lo.tract})<br><span class="muted">lowest gap in the city</span></th></tr></thead><tbody>
    ${rows.map(([l, k]) => `<tr><td>${l}</td><td>${f(hi[k])}</td><td>${f(lo[k])}</td></tr>`).join("")}
    <tr><td>Need (average of the three)</td><td>${f(hi.need)}</td><td>${f(lo.need)}</td></tr>
    <tr><td>Coverage (nearest center)</td><td>${f(hi.coverage)} <span class="muted">(${hi.mi.toFixed(1)} mi)</span></td><td>${f(lo.coverage)} <span class="muted">(${lo.mi.toFixed(1)} mi)</span></td></tr>
    <tr><td>Gap = need − coverage</td><td class="c-gap">${sg(hi.gap)}</td><td class="c-cov">${sg(lo.gap)}</td></tr></tbody>`;
}
function buildProposals() {
  document.getElementById("propList").innerHTML = S.proposals.map(p => `<li>
    <a class="maplink" data-rank="${p.rank}">near ${p.nta}</a>, ${p.boro}
    <span class="detail">reaches ${p.tracts_covered} high-FVI tracts, ${fmtInt(p.new_pop_covered)} residents newly covered</span></li>`).join("");
  // clicking a site shows it on the map, with the high-FVI outline on
  document.querySelectorAll("#propList .maplink").forEach(el => (el.onclick = e => {
    e.preventDefault();
    if (document.fullscreenElement) document.exitFullscreen();
    tgProp.checked = true; ["prop", "prop-label"].forEach(id => map.setLayoutProperty(id, "visibility", "visible"));
    tgHV.checked = true; ["tract-hv-glow", "tract-hv"].forEach(id => map.setLayoutProperty(id, "visibility", "visible"));
    document.getElementById("map").scrollIntoView({ behavior: "smooth" });
    setTimeout(() => {
      const feat = window._prop.features.find(x => x.properties.rank === +el.dataset.rank);
      if (feat) map.flyTo({ center: feat.geometry.coordinates, zoom: 12.5 });
    }, 450);
  }));
}


// ---------- slide decks (overview + analysis) ----------
// Arrow keys, Page Up/Down (presentation clickers) and the buttons move between slides.
// Keys go to the deck in full screen, or else whichever deck is most visible. F toggles full screen.
const decks = [...document.querySelectorAll(".deck")].map((el, di) => {
  const track = el.querySelector(".deck-track"), slides = [...track.children];
  const name = di === 0 ? "Overview" : "Analysis";
  el.tabIndex = 0;
  const view = document.createElement("div");
  view.className = "deck-view";
  el.insertBefore(view, track);
  view.appendChild(track);
  el.insertAdjacentHTML("beforeend", `<div class="deck-ui"><span class="label">${name}</span>
    <div class="deck-dots">${slides.map(() => "<i></i>").join("")}</div>
    <button class="prev" aria-label="Previous slide">‹</button><span class="count"></span>
    <button class="next" aria-label="Next slide">›</button>
    <button class="fs" aria-label="Full screen" title="Full screen (F)">⤢</button></div>`);
  const ui = el.querySelector(".deck-ui"), dots = [...ui.querySelectorAll(".deck-dots i")];
  const d = { el, i: 0, n: slides.length,
    go(k) {
      d.i = Math.max(0, Math.min(d.n - 1, k));
      track.style.transform = `translateX(${-100 * d.i}%)`;
      ui.querySelector(".count").textContent = `${d.i + 1} / ${d.n}`;
      ui.querySelector(".prev").disabled = d.i === 0;
      ui.querySelector(".next").disabled = d.i === d.n - 1;
      dots.forEach((x, j) => x.classList.toggle("on", j === d.i));
    } };
  ui.querySelector(".prev").onclick = () => d.go(d.i - 1);
  ui.querySelector(".next").onclick = () => d.go(d.i + 1);
  ui.querySelector(".fs").onclick = () => document.fullscreenElement ? document.exitFullscreen() : el.requestFullscreen();
  dots.forEach((x, j) => (x.onclick = () => d.go(j)));
  d.go(0);
  return d;
});
const visible = new Map();
const io = new IntersectionObserver(es => es.forEach(e => visible.set(e.target, e.intersectionRatio)), { threshold: [0, .25, .5, .75, 1] });
decks.forEach(d => io.observe(d.el));
document.addEventListener("keydown", e => {
  if (/input|textarea|select/i.test(e.target.tagName)) return;
  const fs = decks.find(x => x.el === document.fullscreenElement);
  const d = fs || decks.slice().sort((a, b) => (visible.get(b.el) || 0) - (visible.get(a.el) || 0))[0];
  if (!d || (!fs && (visible.get(d.el) || 0) < 0.5)) return;      // only when a deck is mostly on screen
  const fwd = ["ArrowRight", "PageDown", " "].includes(e.key), back = ["ArrowLeft", "PageUp"].includes(e.key);
  if (fwd && d.i < d.n - 1) { d.go(d.i + 1); e.preventDefault(); }
  else if (back && d.i > 0) { d.go(d.i - 1); e.preventDefault(); }
  else if (e.key.toLowerCase() === "f" && !e.metaKey && !e.ctrlKey) { fs ? document.exitFullscreen() : d.el.requestFullscreen(); }
});
