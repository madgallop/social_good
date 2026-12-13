"""
Our analysis: do NYCEM evacuation centers line up with the tracts that need them most?

Research question
    Do NYCEM hurricane evacuation centers align spatially with census tracts that have
    high Flood Vulnerability Index (FVI) scores and high rates of low-income, rent-burdened households?

    Population:  people in tracts with high FVI scores (2050s, classes 4-5)
    Intervention: how close they are to an NYCEM evacuation center (within 1 mile, straight line)
    Comparison:  tracts with no flood exposure, and higher-income / less rent-burdened tracts
    Outcome:     the gap in evacuation-center coverage

Data
    NYCEM evacuation centers and evacuation zones, the NYC Flood Vulnerability Index,
    Census ACS 2020-24 five-year estimates, 2020 census tracts.

To run it (from the social_good folder)
    1. run flood_equity.ipynb first. it downloads and cleans the data and saves
       data/clean/tracts_nycem_fvi_acs.gpkg
    2. python analysis/build_dashboard_data.py
       this runs the analysis and saves everything the website needs to docs/data/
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
# our map projection (EPSG:2263, NY State Plane) measures in feet, so a mile is 5,280
MILE_FT = 5280
# how many new centers we test in section 6
N_NEW_SITES = 5


# =============================================================================================
# 1. LOAD
# The tract table comes from flood_equity.ipynb: 2020 census tracts joined to Census data and
# the FVI, with near-empty tracts (parks, airports) already dropped. We also load the 60
# evacuation centers and the evacuation zones, all in the same projection so distances are in feet.
# Then we give every tract one point inside it. We use that point for every distance and zone
# check below.
# =============================================================================================
t = gpd.read_file(CLEAN / "tracts_nycem_fvi_acs.gpkg")
centers = gpd.read_file(RAW / "hurricane_evacuation_centers.geojson").to_crs(t.crs)
zones = gpd.read_file(RAW / "hurricane_evacuation_zones.geojson").to_crs(t.crs)

# we use rent burden if the notebook found it. if not, renter share stands in for it
# and the website labels it that way
RENT = "pct_rent_burdened" if "pct_rent_burdened" in t else "pct_renter"
RENT_LABEL = ("rent-burdened households (≥30% of income on rent)" if RENT == "pct_rent_burdened"
              else "renter households (rent-burden pull pending)")
RENT_SHORT = "Rent-burdened" if RENT == "pct_rent_burdened" else "Renters"
print("rent variable:", RENT)

# one point per tract. representative_point() is always inside the tract, even for odd shapes
pts = t[["GEOID", "geometry"]].copy()
pts["geometry"] = t.representative_point()


# =============================================================================================
# 2. FLOOD VULNERABILITY AND GROUPS
# Each tract gets one FVI score for the 2050s: whichever is higher, its storm surge score or its
# tidal flooding score. 0 means no homes are exposed to flooding. 1-5 is the FVI class, which
# already mixes flood exposure with social vulnerability. "High FVI" means classes 4-5.
# We also split tracts into quarters by income and by rent burden, and tag each tract with the
# evacuation zone its point falls in.
# =============================================================================================
t["fvi"] = t[["ss_50s", "tid_50s"]].max(axis=1).fillna(0).astype(int)
# the 2080s version, which we use as a check in section 5
t["fvi_80s"] = t[["ss_80s", "tid_80s"]].max(axis=1).fillna(0).astype(int)
t["fvi_group"] = np.select([t.fvi >= 4, t.fvi >= 1], ["High (FVI 4–5)", "Moderate (FVI 1–3)"], "No exposure (0)")

# split a column into quarters (Q1 = lowest 25%, Q4 = highest 25%)
def quartile(col):
    return pd.qcut(t[col].rank(method="first"), 4, labels=["Q1", "Q2", "Q3", "Q4"]).astype(str).where(t[col].notna())
t["inc_q"] = quartile("med_hh_income")
t["rent_q"] = quartile(RENT)

# spatial join: which evacuation zone each tract point is in. no zone = outside the zones
zj = gpd.sjoin(pts, zones[["hurricane_", "geometry"]], predicate="within")
zj["z"] = pd.to_numeric(zj["hurricane_"], errors="coerce")
t = t.merge(zj.groupby("GEOID").z.min().rename("evac_zone"), on="GEOID", how="left")


# =============================================================================================
# 3. COVERAGE
# How far is each tract from the nearest evacuation center? We measure straight-line distance
# from the tract's point to every center and keep the shortest. A tract counts as covered if
# that's 1 mile or less. We also count how many centers are within 2 miles.
# =============================================================================================
# distance from each tract point to its nearest center, in miles
t["mi_to_center"] = pts.geometry.apply(lambda p: centers.distance(p).min()).values / MILE_FT
t["covered_1mi"] = t.mi_to_center <= 1
t["centers_within_2mi"] = pts.geometry.apply(lambda p: (centers.distance(p) <= 2 * MILE_FT).sum()).values


# =============================================================================================
# 4. THE GAP SCORE
# One number per tract: is it close enough to an evacuation center, given how much it needs one?
# We rank every tract from 0 to 1 on each measure (0 = bottom, 1 = top), so things in
# different units can be compared. Need is the average of three rankings, counted equally:
# FVI, low income and rent burden. Coverage is the ranking on how close the nearest center is.
# Gap = need - coverage. Above 0 means a tract is farther from a center than its need calls for.
# The map's gap layer and our case studies both use this.
# =============================================================================================
# where each tract falls when you line them all up, from 0 to 1
rk = lambda s: s.rank(pct=True)
# FVI class, with the social score breaking ties between tracts in the same class
t["fvi_score"] = t.fvi + t.fshri.fillna(3) / 10
# low income: we flip the income ranking so the poorest tracts are near 1
t["need"] = pd.concat([rk(t.fvi_score), 1 - rk(t.med_hh_income), rk(t[RENT])], axis=1).mean(axis=1)
# closeness: we flip the distance ranking so the closest tracts are near 1
t["coverage"] = 1 - rk(t.mi_to_center)
t["gap"] = t.need - t.coverage

# the highest-gap and lowest-gap tracts in the city, for the example on the gap score slide
# tract number the way the Census writes it, e.g. 36047036002 -> 360.02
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


# =============================================================================================
# 5. COMPARING GROUPS
# This is the main answer to our question. For each group (high FVI vs. no flood exposure,
# lowest vs. highest income, most vs. least rent-burdened, and the overlaps) we work out the
# share of people within a mile of a center, the median distance, and the share of tracts
# more than 2 miles away. Then, like the Week 4 lab, we use .corr() to see whether distance
# goes up with FVI, income or rent burden. Last, we rerun coverage with today's FVI and the
# 2080s FVI to check the year we picked doesn't change the result.
# =============================================================================================
# the groups we compare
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
# the same numbers for every group. coverage and the percentages are weighted by population
rows = []
for name, d in groups.items():
    rows.append({
        "group": name, "tracts": len(d), "pop": int(d["pop"].sum()),
        "pct_pop_within_1mi": round(100 * d.loc[d.covered_1mi, "pop"].sum() / d["pop"].sum(), 1),
        "median_mi_to_center": round(d.mi_to_center.median(), 2),
        "pct_tracts_over_2mi": round(100 * (d.mi_to_center > 2).mean(), 1),
        "median_income": int(d.med_hh_income.median()),
        "pct_rent": round(100 * np.average(d[RENT].fillna(d[RENT].median()), weights=d["pop"]), 1),
        "pct_65plus": round(100 * np.average(d.pct_65plus, weights=d["pop"]), 1),
        "pct_no_vehicle": (round(100 * np.average(d.pct_no_vehicle.fillna(d.pct_no_vehicle.median()), weights=d["pop"]), 1)
                           if "pct_no_vehicle" in d else None),
    })
comparison = pd.DataFrame(rows)
print(comparison.to_string(index=False))

# Pearson correlation between distance and each measure, for all tracts and for
# flood-exposed tracts only
corr_cols = ["mi_to_center", "med_hh_income", RENT, "fvi_score"]
corr_all = t[corr_cols].corr()["mi_to_center"].round(3)
ex = t[t.fvi >= 1]
corr_ex = ex[corr_cols].corr()["mi_to_center"].round(3)
corr = {"income": corr_all["med_hh_income"], "rent": corr_all[RENT], "fvi": corr_all["fvi_score"]}
corr_exposed = {"income": corr_ex["med_hh_income"], "rent": corr_ex[RENT]}
# the check: share of high-FVI residents covered if we use today's FVI or the 2080s instead
t["fvi_cur"] = t[["ss_cur", "tid_20s"]].max(axis=1).fillna(0).astype(int)
def pct_hv_covered(col):
    hv_ = t[t[col] >= 4]
    return round(100 * hv_.loc[hv_.covered_1mi, "pop"].sum() / hv_["pop"].sum(), 1)
sens = {"fvi_cur_high_pct_within_1mi": pct_hv_covered("fvi_cur"),
        "fvi80_high_pct_within_1mi": pct_hv_covered("fvi_80s")}
print("correlation with distance (all tracts):", corr, "| flood-exposed tracts:", corr_exposed, sens)


# =============================================================================================
# 6. WHERE COULD NEW CENTERS GO?
# Could a few new centers close the gap? NYCEM only puts centers on dry land, so we do too:
# every tract outside evacuation zones 1-6 is a possible spot, and we use its center point.
# Each round we pick the spot that reaches the most high-FVI residents who aren't within a mile
# of a center yet, count those people as covered, and go again. Five rounds in total.
# We also work out the most we could ever cover (a center at every possible spot) and how
# coverage of high-FVI residents looks in each borough.
# =============================================================================================

# high-FVI tracts as center points, the same points we used for coverage in section 3
hv = t[t.fvi >= 4].copy()
hv_pts = gpd.GeoDataFrame(hv[["GEOID", "pop"]], geometry=hv.representative_point(), crs=t.crs)

# possible new sites: the center point of every tract outside the evacuation zones
cand = t[t.evac_zone.isna()].copy()
cand_pts = gpd.GeoDataFrame(cand[["GEOID", "ntaname", "boroname"]], geometry=cand.representative_point(), crs=t.crs)

# a 1-mile circle around each possible site, like the buffers in the Week 5 lab
# (resolution just makes the circle smoother so tracts right at the edge are counted right)
site_circles = cand_pts.copy()
site_circles["geometry"] = cand_pts.buffer(MILE_FT, resolution=64)

# spatial join: which high-FVI tract centers fall inside which circles
# one row per site + tract pair
reach = gpd.sjoin(site_circles, hv_pts, predicate="contains")
reach = reach.rename(columns={"GEOID_left": "site", "GEOID_right": "tract"})[["site", "tract", "pop"]]

# start with the tracts already within a mile of one of the 60 existing centers
covered = set(hv.loc[hv.covered_1mi, "GEOID"])

proposals = []
for i in range(N_NEW_SITES):
    # only count tracts nobody covers yet
    still_open = reach[~reach["tract"].isin(covered)]
    if still_open.empty:
        break

    # add up the people each site would reach, and take the biggest
    people_reached = still_open.groupby("site")["pop"].sum()
    best = people_reached.idxmax()
    best_tracts = still_open.loc[still_open["site"] == best, "tract"]

    site = cand_pts.set_index("GEOID").loc[best]
    proposals.append({"rank": i + 1, "GEOID": best, "nta": site["ntaname"], "boro": site["boroname"],
                      "new_pop_covered": int(people_reached[best]), "tracts_covered": len(best_tracts),
                      "geometry": site.geometry})

    # those tracts count as covered now, then we go again
    covered.update(best_tracts)

prop = gpd.GeoDataFrame(proposals, geometry="geometry", crs=t.crs).to_crs(4326)

# the ceiling: every tract any possible site could reach, plus the ones already covered
could_ever_cover = set(reach["tract"]) | set(hv.loc[hv.covered_1mi, "GEOID"])

siting = {"n_candidates": len(cand), "hv_pop": int(hv["pop"].sum()),
          "hv_pop_covered_now": int(hv.loc[hv.covered_1mi, "pop"].sum()),
          "hv_pop_covered_after": int(hv.loc[hv["GEOID"].isin(covered), "pop"].sum()),
          "hv_pop_max_coverable": int(hv.loc[hv["GEOID"].isin(could_ever_cover), "pop"].sum())}
by_boro = (hv.assign(cp=hv["pop"] * hv.covered_1mi).groupby("boroname")
             .agg(pop=("pop", "sum"), cp=("cp", "sum"), mi=("mi_to_center", "median")).reset_index())
by_boro["pct_within_1mi"] = (100 * by_boro.cp / by_boro["pop"]).round(1)
print(siting); print(prop.drop(columns="geometry"))


# =============================================================================================
# 7. CASE STUDIES
# We group flood-exposed tracts into neighborhoods and average their gap scores, weighted by
# population. We only keep neighborhoods with at least 5,000 people and 3 tracts, so one odd
# tract can't decide it. Then we take the neighborhood with the biggest gap in each of the top
# three boroughs.
# =============================================================================================
nta = (t[t.fvi >= 1].assign(gw=lambda d: d.gap * d["pop"]).groupby(["boroname", "ntaname"])
         .agg(pop=("pop", "sum"), gw=("gw", "sum"), tracts=("GEOID", "size"), mi=("mi_to_center", "median"),
              inc=("med_hh_income", "median"), rent=(RENT, "mean"), fvi=("fvi", "mean"), zone=("evac_zone", "min"))
         .reset_index())
nta["gap"] = nta.gw / nta["pop"]
nta = nta[(nta["pop"] >= 5000) & (nta.tracts >= 3)].sort_values("gap", ascending=False)
cases = nta.groupby("boroname").head(1).head(3)
print(cases)


# =============================================================================================
# 8. SAVE FOR THE WEBSITE
# Everything the website reads goes in docs/data/. tracts.geojson has simplified tract shapes
# with their numbers. The centers, proposed sites and zone 1-2 outline each get their own file.
# summary.json has every number quoted on the site. bundle.js puts it all in one file so
# index.html still works if you just double-click it. We also save a full tract-level CSV
# to data/clean/ so anyone can check our numbers.
# =============================================================================================
# the columns the map needs
keep = ["GEOID", "boroname", "ntaname", "pop", "med_hh_income", "pct_poverty", "pct_renter", "pct_65plus",
        "fshri", "fvi", "fvi_80s", "fvi_group", "inc_q", "rent_q", "evac_zone",
        "mi_to_center", "covered_1mi", "centers_within_2mi", "need", "coverage", "gap"]
keep += [c for c in ("pct_rent_burdened", "pct_no_vehicle", "pct_disability") if c in t]
web = t[keep + ["geometry"]].copy()
web["rent_val"] = t[RENT]
# simplify the shapes a little and round coordinates so the file loads faster
web["geometry"] = shapely.set_precision(web.geometry.simplify(40).to_crs(4326).values, 1e-5)
web = gpd.GeoDataFrame(web, geometry="geometry", crs=4326)
for c in web.select_dtypes("float").columns:
    web[c] = web[c].round(3)

zw = zones.assign(zone=pd.to_numeric(zones.hurricane_, errors="coerce")).dropna(subset=["zone"])
# the map only outlines zones 1 and 2, merged into one shape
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
# all of it in one file, so the page works without a server
bundle = {"tracts": json.loads(files["tracts.geojson"]), "centers": json.loads(files["centers.geojson"]),
          "prop": json.loads(files["proposed_centers.geojson"]), "zones": json.loads(files["zones.geojson"]),
          "summary": json.loads(files["summary.json"])}
(OUT / "bundle.js").write_text("window.DATA = " + json.dumps(bundle, separators=(",", ":"), default=str) + ";")
t.drop(columns="geometry").to_csv(CLEAN / "tracts_coverage_analysis.csv", index=False)
print("wrote docs/data/")
