"""
Coverage + equity analysis for the NYC flood-response dashboard.

Builds on flood_equity.ipynb (which writes data/clean/tracts_flood_equity.gpkg).
Answers the research question:
  Do NYCEM evacuation centers align spatially with census tracts that have high
  flood vulnerability and high socioeconomic need?

Run from the social_good folder:
    python analysis/build_dashboard_data.py
Writes web-ready files to docs/data/ (the dashboard reads these).
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd
import geopandas as gpd
import shapely
from scipy import stats

ROOT = Path(__file__).resolve().parents[1]
RAW, CLEAN, OUT = ROOT / "data/raw", ROOT / "data/clean", ROOT / "docs/data"
OUT.mkdir(parents=True, exist_ok=True)

MILE_FT = 5280          # EPSG:2263 is in feet
MIN_POP = 100           # drop parks/airports/cemeteries (unstable per-capita rates)
N_NEW_SITES = 5         # how many candidate centers the siting model proposes

# ---------------------------------------------------------------- 1. load
t = gpd.read_file(CLEAN / "tracts_flood_equity.gpkg")                       # EPSG:2263
t = t[t["pop"] >= MIN_POP].copy()
centers = gpd.read_file(RAW / "hurricane_evacuation_centers.geojson").to_crs(t.crs)
zones = gpd.read_file(RAW / "hurricane_evacuation_zones.geojson").to_crs(t.crs)
extra = RAW / "acs2024_extra.csv"          # optional: from analysis/acs_extra.py (rent burden, no car, disability)
if extra.exists():
    t = t.merge(pd.read_csv(extra, dtype={"GEOID": str}), on="GEOID", how="left")
    print("merged", extra.name)
RENT = "pct_rent_burdened" if "pct_rent_burdened" in t else "pct_renter"   # fall back to renter share
pts = t.copy(); pts["geometry"] = t.representative_point()                  # one point per tract

# ---------------------------------------------------------------- 2. vulnerability
# Coastal FVI (2050s, storm surge or tidal; exposure + social). 0 = no residential exposure.
t["fvi_coastal"] = t[["ss_50s", "tid_50s"]].max(axis=1).fillna(0)
# Composite flood vulnerability = mean percentile of
#   (a) coastal FVI 2050s   (b) 311 flood complaints / 1k / yr (stormwater impacts)   (c) FSHRI social susceptibility
# Averaging ranks lets coastal AND inland (cloudburst / sewer-backup) tracts score high.
rk = lambda s: s.rank(pct=True)
t["flood_vuln"] = pd.concat([rk(t.fvi_coastal), rk(t.flood311_per_1k_yr), rk(t.fshri)], axis=1).mean(axis=1)

def quartile(col, labels=("Q1", "Q2", "Q3", "Q4")):
    return pd.qcut(t[col].rank(method="first"), 4, labels=labels).astype(str).where(t[col].notna())

t["fv_q"] = quartile("flood_vuln")
t["inc_q"] = quartile("med_hh_income")
t["rent_q"] = quartile(RENT)
t["old_q"] = quartile("pct_65plus")

# Evacuation zone (1 = evacuate first ... 6). 'X' = outside zones.
zj = gpd.sjoin(pts[["GEOID", "geometry"]], zones[["hurricane_", "geometry"]], predicate="within")
zj["z"] = pd.to_numeric(zj["hurricane_"], errors="coerce")
t = t.merge(zj.groupby("GEOID").z.min().rename("evac_zone"), on="GEOID", how="left")

# ---------------------------------------------------------------- 3. coverage
pts = pts.set_index("GEOID").loc[t.GEOID]
dist_ft = pts.geometry.apply(lambda p: centers.distance(p).min())
t["mi_to_center"] = dist_ft.values / MILE_FT
t["covered_1mi"] = t.mi_to_center <= 1
buf = centers.buffer(MILE_FT)
t["centers_within_1mi"] = [int(buf.contains(p).sum()) for p in pts.geometry]

# ---------------------------------------------------------------- 4. need vs. resources gap
t["need"] = pd.concat([rk(t.flood_vuln), rk(t.pct_poverty), rk(t[RENT])], axis=1).mean(axis=1)
t["resources"] = pd.concat([1 - rk(t.mi_to_center), rk(t.gi_per_1k), rk(t.n_floodnet)], axis=1).mean(axis=1)
t["gap"] = t.need - t.resources            # > 0 = less served than need suggests

# ---------------------------------------------------------------- 5. group comparison
def wavg(d, c): return float(np.average(d[c].dropna(), weights=d.loc[d[c].notna(), "pop"]))
groups = {
    "All NYC tracts":               t,
    "High flood vulnerability (top 25%)": t[t.fv_q == "Q4"],
    "Low flood vulnerability (bottom 25%)": t[t.fv_q == "Q1"],
    "Lowest-income 25%":            t[t.inc_q == "Q1"],
    "Highest-income 25%":           t[t.inc_q == "Q4"],
    ("Most rent-burdened (top 25%)" if RENT != "pct_renter" else "Most renters (top 25%)"):       t[t.rent_q == "Q4"],
    "Most older adults (top 25% 65+)": t[t.old_q == "Q4"],
    "High vulnerability AND low income": t[(t.fv_q == "Q4") & (t.inc_q == "Q1")],
    "In evacuation zones 1-6":      t[t.evac_zone.notna()],
}
rows = []
for name, d in groups.items():
    rows.append({
        "group": name, "tracts": len(d), "pop": int(d["pop"].sum()),
        "pct_pop_within_1mi": round(100 * d.loc[d.covered_1mi, "pop"].sum() / d["pop"].sum(), 1),
        "median_mi_to_center": round(d.mi_to_center.median(), 2),
        "flood311_per_1k_yr": round(wavg(d, "flood311_per_1k_yr"), 2),
        "median_close_hrs": round(d.median_response_hrs.median(), 1),
        "gi_per_1k": round(wavg(d, "gi_per_1k"), 2),
        "sensors_per_100k": round(1e5 * d.n_floodnet.sum() / d["pop"].sum(), 2),
        "median_income": int(d.med_hh_income.median()),
    })
comparison = pd.DataFrame(rows)
print(comparison.to_string(index=False))

def mw(a, b, col):
    a, b = a[col].dropna(), b[col].dropna()
    u, p = stats.mannwhitneyu(a, b)
    return {"metric": col, "median_a": round(a.median(), 2), "median_b": round(b.median(), 2), "p": float(p)}
tests = {
    "high_vs_low_vulnerability": [mw(groups[k1], groups[k2], c) for c in ["mi_to_center", "flood311_per_1k_yr", "median_response_hrs", "gi_per_1k"]
                                  for k1, k2 in [("High flood vulnerability (top 25%)", "Low flood vulnerability (bottom 25%)")]],
    "low_vs_high_income":        [mw(groups[k1], groups[k2], c) for c in ["mi_to_center", "flood311_per_1k_yr", "median_response_hrs", "gi_per_1k"]
                                  for k1, k2 in [("Lowest-income 25%", "Highest-income 25%")]],
}
spearman = {c: round(stats.spearmanr(t[c], t.med_hh_income, nan_policy="omit")[0], 3)
            for c in ["mi_to_center", "flood311_per_1k_yr", "median_response_hrs", "gi_per_1k", "flood_vuln"]}
print(json.dumps(tests, indent=1)); print("Spearman vs income:", spearman)

# ---------------------------------------------------------------- 6. where should new centers go? (greedy max-coverage)
# Candidates = representative points of high-vulnerability tracts > 1 mi from any center.
# Each step picks the candidate whose 1-mile buffer covers the most still-uncovered high-vulnerability population.
hv = t[t.fv_q == "Q4"].copy(); hv["pt"] = pts.loc[hv.GEOID].geometry.values
uncovered = hv[~hv.covered_1mi].copy()
proposals = []
for i in range(N_NEW_SITES):
    if uncovered.empty: break
    best, best_pop, best_ids = None, 0, None
    for _, c in uncovered.iterrows():
        within = uncovered[uncovered.pt.distance(c.pt) <= MILE_FT]
        if within["pop"].sum() > best_pop:
            best, best_pop, best_ids = c, within["pop"].sum(), within.GEOID
    proposals.append({"rank": i + 1, "GEOID": best.GEOID, "nta": best.ntaname, "boro": best.boroname,
                      "new_pop_covered": int(best_pop), "tracts_covered": len(best_ids), "pt": best.pt})
    uncovered = uncovered[~uncovered.GEOID.isin(best_ids)]
prop = gpd.GeoDataFrame(proposals, geometry="pt", crs=t.crs).to_crs(4326)
hv_pop = hv["pop"].sum()
siting = {
    "hv_pop": int(hv_pop),
    "hv_pop_covered_now": int(hv.loc[hv.covered_1mi, "pop"].sum()),
    "hv_pop_covered_after": int(hv.loc[hv.covered_1mi, "pop"].sum() + prop.new_pop_covered.sum()),
}
print("Siting:", siting); print(prop.drop(columns="pt"))

# ---------------------------------------------------------------- 7. case studies: highest-gap neighborhoods (one per borough)
nta = (t.assign(gw=t.gap * t["pop"]).groupby(["boroname", "ntaname"])
         .agg(pop=("pop", "sum"), gw=("gw", "sum"), tracts=("GEOID", "size"),
              mi=("mi_to_center", "median"), c311=("flood311_per_1k_yr", "median"),
              inc=("med_hh_income", "median"), fv=("flood_vuln", "mean"), pov=("pct_poverty", "mean"),
              coastal=("fvi_coastal", "mean"))
         .reset_index())
nta["gap"] = nta.gw / nta["pop"]
nta = nta[(nta["pop"] >= 5000) & (nta.tracts >= 3)].sort_values("gap", ascending=False)
# two coastal (surge) cases from different boroughs + the top inland (stormwater / sewer-backup) case
coastal = nta[nta.coastal >= 1].groupby("boroname").head(1).head(2).assign(type="Coastal surge")
inland = nta[nta.coastal == 0].head(1).assign(type="Inland stormwater")
cases = pd.concat([coastal, inland])
print(cases)

# ---------------------------------------------------------------- 8. 311 timeline (monthly) + biggest storm days
c311 = pd.concat([pd.read_csv(f, usecols=["created_date", "descriptor"]) for f in sorted(RAW.glob("311_flooding_*.csv"))])
c311["created_date"] = pd.to_datetime(c311.created_date, errors="coerce")
c311["kind"] = c311.descriptor.str.extract(r"^([A-Za-z /]+?)(?: \(|$)")[0].str.strip()
monthly = (c311.set_index("created_date").groupby("kind").resample("MS").size()
             .unstack(0).fillna(0).astype(int))
daily = c311.set_index("created_date").resample("D").size()
storm_days = [{"date": d.strftime("%Y-%m-%d"), "n": int(n)} for d, n in daily.nlargest(6).items()]

# ---------------------------------------------------------------- 9. export
keep = ["GEOID", "boroname", "ntaname", "pop", "med_hh_income", "pct_poverty", "pct_renter", "pct_poc", "pct_65plus",
        "fshri", "fvi_coastal", "flood_vuln", "fv_q", "inc_q", "evac_zone", "flood311_per_1k_yr", "n_sewer", "n_street",
        "median_response_hrs", "gi_per_1k", "n_floodnet", "in_sandy_zone", "mi_to_center", "covered_1mi",
        "centers_within_1mi", "need",
        *[c for c in ("pct_rent_burdened", "pct_no_vehicle", "pct_disability") if c in t], "resources", "gap"]
web = t[keep + ["geometry"]].copy()
web["geometry"] = shapely.set_precision(web.geometry.simplify(40).to_crs(4326).values, 1e-5)
web = gpd.GeoDataFrame(web, geometry="geometry", crs=4326)
for c in web.select_dtypes("float").columns:
    web[c] = web[c].round(3)
(OUT / "tracts.geojson").write_text(web.to_json(drop_id=True))

cw = centers.to_crs(4326)[["bldg_name", "bldg_add", "city", "accessible", "geometry"]]
(OUT / "centers.geojson").write_text(cw.to_json(drop_id=True))
(OUT / "proposed_centers.geojson").write_text(prop.rename_geometry("geometry").to_json(drop_id=True))

summary = {
    "n_tracts": len(t), "n_centers": len(centers), "pop": int(t["pop"].sum()),
    "n_311": int(len(c311)), "years": "2020–Jul 2026",
    "comparison": comparison.to_dict("records"), "tests": tests, "spearman_vs_income": spearman,
    "siting": siting, "proposals": prop.drop(columns="pt").to_dict("records"),
    "cases": cases.drop(columns="gw").round(3).to_dict("records"),
    "monthly": {"months": [d.strftime("%Y-%m") for d in monthly.index],
                **{k: monthly[k].tolist() for k in monthly.columns}},
    "storm_days": storm_days,
}
(OUT / "summary.json").write_text(json.dumps(summary, indent=1, default=str))
# bundle.js lets index.html work when double-clicked (file://), where fetch() is blocked
bundle = {n: json.loads((OUT / f).read_text()) for n, f in
          [("tracts", "tracts.geojson"), ("centers", "centers.geojson"), ("prop", "proposed_centers.geojson"), ("summary", "summary.json")]}
(OUT / "bundle.js").write_text("window.DATA = " + json.dumps(bundle, separators=(",", ":")) + ";")
t.drop(columns="geometry").to_csv(CLEAN / "tracts_coverage_analysis.csv", index=False)
print("wrote", *sorted(p.name for p in OUT.iterdir()))
