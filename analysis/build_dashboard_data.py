"""
runs our analysis and writes everything the website needs to docs/data/.

run flood_equity.ipynb first (it makes data/clean/tracts_nycem_fvi_acs.gpkg), then from the
social_good folder:
    python analysis/build_dashboard_data.py

see the report for the full methods.
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd
import geopandas as gpd
import shapely

ROOT = Path(__file__).resolve().parents[1]
RAW, CLEAN, OUT = ROOT / "data/raw", ROOT / "data/clean", ROOT / "docs/data"
OUT.mkdir(parents=True, exist_ok=True)
# EPSG:2263 is in feet
MILE_FT = 5280
# new centers to add in section 6
N_NEW_SITES = 5


# ---- 1. load ----
# tract table from the notebook, plus the 60 centers and the evacuation zones.
# everything is in EPSG:2263 so distances are in feet
t = gpd.read_file(CLEAN / "tracts_nycem_fvi_acs.gpkg")
centers = gpd.read_file(RAW / "hurricane_evacuation_centers.geojson").to_crs(t.crs)
zones = gpd.read_file(RAW / "hurricane_evacuation_zones.geojson").to_crs(t.crs)

# use rent burden if it's there, otherwise renter share
RENT = "pct_rent_burdened" if "pct_rent_burdened" in t else "pct_renter"
RENT_LABEL = ("rent-burdened households (≥30% of income on rent)" if RENT == "pct_rent_burdened"
              else "renter households (rent-burden pull pending)")
RENT_SHORT = "Rent-burdened" if RENT == "pct_rent_burdened" else "Renters"
print("rent variable:", RENT)

# one point per tract. representative_point() is always inside the tract (centroids can fall outside)
pts = t[["GEOID", "geometry"]].copy()
pts["geometry"] = t.representative_point()


# ---- 2. fvi groups ----
# 2050s fvi = the higher of the storm surge and tidal scores. 0 = no exposure, high = classes 4-5.
# also income and rent burden quartiles, and which evacuation zone each tract is in
t["fvi"] = t[["ss_50s", "tid_50s"]].max(axis=1).fillna(0).astype(int)
# 2080s version for the check in section 5
t["fvi_80s"] = t[["ss_80s", "tid_80s"]].max(axis=1).fillna(0).astype(int)
t["fvi_group"] = np.select([t.fvi >= 4, t.fvi >= 1], ["High (FVI 4–5)", "Moderate (FVI 1–3)"], "No exposure (0)")

# quartiles, Q1 = lowest 25%
def quartile(col):
    return pd.qcut(t[col].rank(method="first"), 4, labels=["Q1", "Q2", "Q3", "Q4"]).astype(str).where(t[col].notna())
t["inc_q"] = quartile("med_hh_income")
t["rent_q"] = quartile(RENT)

# which zone each tract point falls in (NaN = outside the zones)
zj = gpd.sjoin(pts, zones[["hurricane_", "geometry"]], predicate="within")
zj["z"] = pd.to_numeric(zj["hurricane_"], errors="coerce")
t = t.merge(zj.groupby("GEOID").z.min().rename("evac_zone"), on="GEOID", how="left")


# ---- 3. coverage ----
# straight-line distance from each tract point to the nearest center. covered = 1 mile or less
# distance from each tract point to its nearest center, in miles
t["mi_to_center"] = pts.geometry.apply(lambda p: centers.distance(p).min()).values / MILE_FT
t["covered_1mi"] = t.mi_to_center <= 1
t["centers_within_2mi"] = pts.geometry.apply(lambda p: (centers.distance(p) <= 2 * MILE_FT).sum()).values


# ---- 4. gap score ----
# percentile ranks from 0 to 1. need = average of fvi, low income and rent burden.
# coverage = how close the nearest center is. gap = need - coverage (above 0 = underserved)
# percentile rank
rk = lambda s: s.rank(pct=True)
# fvi class with the social score (fshri) as a tiebreaker
t["fvi_score"] = t.fvi + t.fshri.fillna(3) / 10
# flip income so lower income = higher need
t["need"] = pd.concat([rk(t.fvi_score), 1 - rk(t.med_hh_income), rk(t[RENT])], axis=1).mean(axis=1)
# flip distance so closer = higher coverage
t["coverage"] = 1 - rk(t.mi_to_center)
t["gap"] = t.need - t.coverage

# highest and lowest gap tracts, for the example on the gap score slide
# census tract number, e.g. 36047036002 -> 360.02
def tract_no(geoid):
    code = geoid[-6:]
    return str(int(code[:4])) + ("" if code[4:] == "00" else "." + code[4:])
gap_examples = []
for idx in (t.gap.idxmax(), t.gap.idxmin()):
    r = t.loc[idx]
    gap_examples.append({"nta": r.ntaname, "boro": r.boroname, "tract": tract_no(r.GEOID),
                         "r_fvi": round(rk(t.fvi_score)[idx], 2), "r_lowinc": round(1 - rk(t.med_hh_income)[idx], 2),
                         "r_rent": round(rk(t[RENT])[idx], 2), "need": round(r.need, 2),
                         "mi": round(r.mi_to_center, 2), "coverage": round(r.coverage, 2), "gap": round(r.gap, 2)})


# ---- 5. group comparisons ----
# coverage, median distance and share of tracts over 2 miles for each group,
# then correlations with distance (.corr() like week 4) and a check with today's and 2080s fvi
# groups to compare
below_med_inc = t.med_hh_income < t.med_hh_income.median()
above_med_rent = t[RENT] > t[RENT].median()
groups = {
    "All NYC tracts": t,
    "High FVI (classes 4–5)": t[t.fvi >= 4],
    "Any flood exposure (FVI 1–5)": t[t.fvi >= 1],
    "No flood exposure (FVI 0)": t[t.fvi == 0],
    "Lowest-income 25%": t[t.inc_q == "Q1"],
    "Highest-income 25%": t[t.inc_q == "Q4"],
    f"Most {RENT_SHORT.lower()} 25%": t[t.rent_q == "Q4"],
    f"Least {RENT_SHORT.lower()} 25%": t[t.rent_q == "Q1"],
    "High FVI + below-median income": t[(t.fvi >= 4) & below_med_inc],
    f"High FVI + above-median {RENT_SHORT.lower()}": t[(t.fvi >= 4) & above_med_rent],
    "In evacuation zones 1–6": t[t.evac_zone.notna()],
}
# coverage and percentages are population-weighted
rows = []
for name, d in groups.items():
    rows.append({
        "group": name, "tracts": len(d), "pop": int(d["pop"].sum()),
        "pct_pop_within_1mi": round(100 * d.loc[d.covered_1mi, "pop"].sum() / d["pop"].sum(), 1),
        "median_mi_to_center": round(d.mi_to_center.median(), 2),
        "pct_tracts_over_2mi": round(100 * (d.mi_to_center > 2).mean(), 1),
        "median_income": int(d.med_hh_income.median()),
        "pct_rent": round(100 * np.average(d[RENT].fillna(d[RENT].median()), weights=d["pop"]), 1),
        "pct_no_vehicle": (round(100 * np.average(d.pct_no_vehicle.fillna(d.pct_no_vehicle.median()), weights=d["pop"]), 1)
                           if "pct_no_vehicle" in d else None),
    })
comparison = pd.DataFrame(rows)
print(comparison.to_string(index=False))

# correlations with distance, all tracts and flood-exposed tracts only
corr_cols = ["mi_to_center", "med_hh_income", RENT, "fvi_score"]
corr_all = t[corr_cols].corr()["mi_to_center"].round(3)
ex = t[t.fvi >= 1]
corr_ex = ex[corr_cols].corr()["mi_to_center"].round(3)
corr = {"income": corr_all["med_hh_income"], "rent": corr_all[RENT], "fvi": corr_all["fvi_score"]}
corr_exposed = {"income": corr_ex["med_hh_income"], "rent": corr_ex[RENT]}
# high-fvi coverage using today's and 2080s fvi instead
t["fvi_cur"] = t[["ss_cur", "tid_20s"]].max(axis=1).fillna(0).astype(int)
def pct_hv_covered(col):
    hv_ = t[t[col] >= 4]
    return round(100 * hv_.loc[hv_.covered_1mi, "pop"].sum() / hv_["pop"].sum(), 1)
sens = {"fvi_cur_high_pct_within_1mi": pct_hv_covered("fvi_cur"),
        "fvi80_high_pct_within_1mi": pct_hv_covered("fvi_80s")}
print("correlation with distance (all tracts):", corr, "| flood-exposed tracts:", corr_exposed, sens)


# ---- 6. siting new centers ----
# candidate sites = tract points outside evacuation zones 1-6.
# greedy: each round pick the site that covers the most uncovered high-fvi residents, 5 rounds

# high-fvi tract points (same points as section 3)
hv = t[t.fvi >= 4].copy()
hv_pts = gpd.GeoDataFrame(hv[["GEOID", "pop"]], geometry=hv.representative_point(), crs=t.crs)

# candidate sites: tract points outside the zones
cand = t[t.evac_zone.isna()].copy()
cand_pts = gpd.GeoDataFrame(cand[["GEOID", "ntaname", "boroname"]], geometry=cand.representative_point(), crs=t.crs)

# 1-mile buffer around each candidate (week 5). resolution=64 makes the circle smoother
site_circles = cand_pts.copy()
site_circles["geometry"] = cand_pts.buffer(MILE_FT, resolution=64)

# which high-fvi tracts each candidate would cover (one row per site + tract)
reach = gpd.sjoin(site_circles, hv_pts, predicate="contains")
reach = reach.rename(columns={"GEOID_left": "site", "GEOID_right": "tract"})[["site", "tract", "pop"]]

# start with tracts already covered by the 60 existing centers
covered = set(hv.loc[hv.covered_1mi, "GEOID"])

proposals = []
for i in range(N_NEW_SITES):
    # only count tracts that aren't covered yet
    still_open = reach[~reach["tract"].isin(covered)]
    if still_open.empty:
        break

    # pick the site that reaches the most people
    people_reached = still_open.groupby("site")["pop"].sum()
    best = people_reached.idxmax()
    best_tracts = still_open.loc[still_open["site"] == best, "tract"]

    site = cand_pts.set_index("GEOID").loc[best]
    proposals.append({"rank": i + 1, "GEOID": best, "nta": site["ntaname"], "boro": site["boroname"],
                      "new_pop_covered": int(people_reached[best]), "tracts_covered": len(best_tracts),
                      "geometry": site.geometry})

    # mark them covered and go again
    covered.update(best_tracts)

prop = gpd.GeoDataFrame(proposals, geometry="geometry", crs=t.crs).to_crs(4326)

# max possible coverage: a center at every candidate site
could_ever_cover = set(reach["tract"]) | set(hv.loc[hv.covered_1mi, "GEOID"])

siting = {"n_candidates": len(cand), "hv_pop": int(hv["pop"].sum()),
          "hv_pop_covered_now": int(hv.loc[hv.covered_1mi, "pop"].sum()),
          "hv_pop_covered_after": int(hv.loc[hv["GEOID"].isin(covered), "pop"].sum()),
          "hv_pop_max_coverable": int(hv.loc[hv["GEOID"].isin(could_ever_cover), "pop"].sum())}
by_boro = (hv.assign(cp=hv["pop"] * hv.covered_1mi).groupby("boroname")
             .agg(pop=("pop", "sum"), cp=("cp", "sum"), mi=("mi_to_center", "median")).reset_index())
by_boro["pct_within_1mi"] = (100 * by_boro.cp / by_boro["pop"]).round(1)
print(siting); print(prop.drop(columns="geometry"))


# ---- 7. case studies ----
# population-weighted gap by neighborhood (min 5,000 people and 3 tracts),
# then the top neighborhood in each of the top three boroughs
nta = (t[t.fvi >= 1].assign(gw=lambda d: d.gap * d["pop"]).groupby(["boroname", "ntaname"])
         .agg(pop=("pop", "sum"), gw=("gw", "sum"), tracts=("GEOID", "size"), mi=("mi_to_center", "median"),
              inc=("med_hh_income", "median"), rent=(RENT, "mean"), fvi=("fvi", "mean"), zone=("evac_zone", "min"))
         .reset_index())
nta["gap"] = nta.gw / nta["pop"]
nta = nta[(nta["pop"] >= 5000) & (nta.tracts >= 3)].sort_values("gap", ascending=False)
cases = nta.groupby("boroname").head(1).head(3)
print(cases)


# ---- 8. save ----
# website files go to docs/data/. bundle.js has everything in one file so index.html
# works without a server. full tract table goes to data/clean/
# columns the map uses
keep = ["GEOID", "boroname", "ntaname", "pop", "med_hh_income", "pct_poverty", "pct_renter",
        "fshri", "fvi", "fvi_80s", "fvi_group", "inc_q", "rent_q", "evac_zone",
        "mi_to_center", "covered_1mi", "centers_within_2mi", "need", "coverage", "gap"]
keep += [c for c in ("pct_rent_burdened", "pct_no_vehicle") if c in t]
web = t[keep + ["geometry"]].copy()
web["rent_val"] = t[RENT]
# simplify shapes so the file loads faster
web["geometry"] = shapely.set_precision(web.geometry.simplify(40).to_crs(4326).values, 1e-5)
web = gpd.GeoDataFrame(web, geometry="geometry", crs=4326)
for c in web.select_dtypes("float").columns:
    web[c] = web[c].round(3)

zw = zones.assign(zone=pd.to_numeric(zones.hurricane_, errors="coerce")).dropna(subset=["zone"])
# map only shows zones 1-2, merged into one shape
zw = gpd.GeoDataFrame({"zone": ["1–2"]}, geometry=[zw[zw.zone <= 2].union_all()], crs=zones.crs)
zw["geometry"] = shapely.set_precision(zw.geometry.simplify(80).to_crs(4326).values, 1e-5)
zw = gpd.GeoDataFrame(zw, geometry="geometry", crs=4326)
cw = centers.to_crs(4326)[["bldg_name", "bldg_add", "city", "accessible", "geometry"]]

summary = {
    "n_tracts": len(t), "n_centers": len(centers), "pop": int(t["pop"].sum()),
    "rent_var": RENT, "rent_label": RENT_LABEL, "rent_short": RENT_SHORT,
    "comparison": comparison.to_dict("records"), "corr": corr, "corr_exposed": corr_exposed, "sensitivity": sens, "gap_examples": gap_examples,
    "siting": siting, "hv_by_boro": by_boro.drop(columns="cp").round(2).to_dict("records"),
    "proposals": prop.drop(columns="geometry").to_dict("records"),
    "cases": cases.drop(columns="gw").round(3).to_dict("records"),
}
files = {"tracts.geojson": web.to_json(drop_id=True), "centers.geojson": cw.to_json(drop_id=True),
         "proposed_centers.geojson": prop.to_json(drop_id=True), "zones.geojson": zw.to_json(drop_id=True),
         "summary.json": json.dumps(summary, indent=1, default=str)}
for name, txt in files.items():
    (OUT / name).write_text(txt)
# everything in one file so the page works without a server
bundle = {"tracts": json.loads(files["tracts.geojson"]), "centers": json.loads(files["centers.geojson"]),
          "prop": json.loads(files["proposed_centers.geojson"]), "zones": json.loads(files["zones.geojson"]),
          "summary": json.loads(files["summary.json"])}
(OUT / "bundle.js").write_text("window.DATA = " + json.dumps(bundle, separators=(",", ":"), default=str) + ";")
t.drop(columns="geometry").to_csv(CLEAN / "tracts_coverage_analysis.csv", index=False)
print("wrote docs/data/")
