"""
NYCEM evacuation-center equity analysis -> data for the dashboard website (docs/).

Research question
    Do NYCEM hurricane evacuation centers align spatially with census tracts that have
    high Flood Vulnerability Index (FVI) scores and high rates of low-income, rent-burdened households?

    Population:  residents of tracts with high FVI (2050s storm surge / tidal, classes 4-5)
    Exposure:    proximity to NYCEM evacuation centers (1-mile straight-line coverage)
    Comparison:  tracts with no FVI flood exposure; higher-income / less rent-burdened tracts
    Outcome:     gap in evacuation-center coverage

Data used (and only these)
    NYCEM Hurricane Evacuation Centers + Hurricane Evacuation Zones, NYC Flood Vulnerability Index,
    US Census ACS 2020-24 5-year estimates, 2020 census tracts.

How to run (from the social_good folder)
    python analysis/acs_extra.py              # optional, adds rent burden (needs CENSUS_API_KEY)
    python analysis/build_dashboard_data.py   # writes docs/data/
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
MILE_FT = 5280            # EPSG:2263 (NY State Plane) is measured in feet
N_NEW_SITES = 5


# =============================================================================================
# 1. LOAD
# Reads the tract table built in flood_equity.ipynb (census tracts already joined to ACS income,
# poverty, renter share, age, and the FVI scores) and drops near-empty tracts (parks, airports).
# Then loads the 60 NYCEM evacuation centers and the evacuation zones, all in the same projection
# so distances come out in feet. If analysis/acs_extra.py has been run, rent burden is merged in;
# otherwise renter share stands in for it, and the website labels it that way. Last, each tract
# gets one interior point, used for every distance and zone lookup below.
# =============================================================================================
tract_cols = ["GEOID", "boroname", "ntaname", "pop", "med_hh_income", "pct_poverty", "pct_renter",
              "pct_65plus", "fshri", "ss_50s", "tid_50s", "ss_80s", "tid_80s", "geometry"]
t = gpd.read_file(CLEAN / "tracts_flood_equity.gpkg")[tract_cols]          # EPSG:2263
t = t[t["pop"] >= 100].copy()
centers = gpd.read_file(RAW / "hurricane_evacuation_centers.geojson").to_crs(t.crs)
zones = gpd.read_file(RAW / "hurricane_evacuation_zones.geojson").to_crs(t.crs)

extra = RAW / "acs2024_extra.csv"
if extra.exists():
    t = t.merge(pd.read_csv(extra, dtype={"GEOID": str}), on="GEOID", how="left")
RENT = "pct_rent_burdened" if "pct_rent_burdened" in t else "pct_renter"
RENT_LABEL = ("rent-burdened households (≥30% of income on rent)" if RENT == "pct_rent_burdened"
              else "renter households (rent-burden pull pending)")
RENT_SHORT = "Rent-burdened" if RENT == "pct_rent_burdened" else "Renters"
print("rent variable:", RENT)

pts = t[["GEOID", "geometry"]].copy()
pts["geometry"] = t.representative_point()


# =============================================================================================
# 2. FLOOD VULNERABILITY + SOCIOECONOMIC GROUPS
# Gives each tract one FVI score for the 2050s: the higher of its storm-surge and tidal scores.
# 0 means no residential flood exposure; 1-5 is the FVI class among exposed tracts (the FVI already
# blends exposure with social susceptibility). "High FVI" = classes 4-5. The 2080s score is kept
# as a sensitivity check. Tracts are also split into quartiles of median income and of rent burden
# (or renter share), and each tract is tagged with the evacuation zone (1-6) its point falls in.
# =============================================================================================
t["fvi"] = t[["ss_50s", "tid_50s"]].max(axis=1).fillna(0).astype(int)
t["fvi_80s"] = t[["ss_80s", "tid_80s"]].max(axis=1).fillna(0).astype(int)
t["fvi_group"] = np.select([t.fvi >= 4, t.fvi >= 1], ["High (FVI 4–5)", "Moderate (FVI 1–3)"], "No exposure (0)")

def quartile(col):
    return pd.qcut(t[col].rank(method="first"), 4, labels=["Q1", "Q2", "Q3", "Q4"]).astype(str).where(t[col].notna())
t["inc_q"] = quartile("med_hh_income")
t["rent_q"] = quartile(RENT)

zj = gpd.sjoin(pts, zones[["hurricane_", "geometry"]], predicate="within")
zj["z"] = pd.to_numeric(zj["hurricane_"], errors="coerce")
t = t.merge(zj.groupby("GEOID").z.min().rename("evac_zone"), on="GEOID", how="left")


# =============================================================================================
# 3. COVERAGE
# Builds a matrix of straight-line distances from every tract point to every evacuation center.
# From it, each tract gets its distance to the nearest center, whether it is "covered" (within
# 1 mile), and how many centers are within 2 miles.
# =============================================================================================
P = np.c_[pts.geometry.x, pts.geometry.y]
C = np.c_[centers.geometry.x, centers.geometry.y]
D = np.sqrt(((P[:, None, :] - C[None, :, :]) ** 2).sum(-1)) / MILE_FT     # tracts x centers, miles
t["mi_to_center"] = D.min(1)
t["covered_1mi"] = t.mi_to_center <= 1
t["centers_within_2mi"] = (D <= 2).sum(1)


# =============================================================================================
# 4. NEED VS. COVERAGE GAP
# Puts need and coverage on the same 0-1 percentile scale so they can be compared. Need is the
# average percentile of FVI (with the social score breaking ties), low income, and rent burden.
# Coverage is the percentile of closeness to a center. Gap = need - coverage: a positive gap
# means a tract is farther from help than its need would justify. This drives the map's gap
# layer and the case studies.
# =============================================================================================
rk = lambda s: s.rank(pct=True)
t["fvi_score"] = t.fvi + t.fshri.fillna(3) / 10
t["need"] = pd.concat([rk(t.fvi_score), 1 - rk(t.med_hh_income), rk(t[RENT])], axis=1).mean(axis=1)
t["coverage"] = 1 - rk(t.mi_to_center)
t["gap"] = t.need - t.coverage


# =============================================================================================
# 5. GROUP COMPARISON + STATISTICAL TESTS
# Answers the research question directly. For each group (high FVI vs. no exposure, lowest vs.
# highest income, most vs. least rent-burdened, and the overlap groups), it reports the share of
# residents within 1 mile of a center, the median distance, the share of tracts more than
# 2 miles away, and (if available) the share of households without a car. Mann-Whitney U tests check whether the distance differences between groups are
# statistically significant. Spearman correlations check whether distance tracks income or rent,
# both citywide and within flood-exposed tracts only. The 2080s FVI is a sensitivity check.
# =============================================================================================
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

def mw(a, b, label):
    a, b = groups[a].mi_to_center, groups[b].mi_to_center
    return {"test": label, "median_a": round(a.median(), 2), "median_b": round(b.median(), 2),
            "p": float(stats.mannwhitneyu(a, b).pvalue)}
tests = [mw("High FVI (classes 4–5)", "No flood exposure (FVI 0)", "High FVI vs. no exposure"),
         mw("Lowest-income 25%", "Highest-income 25%", "Lowest vs. highest income"),
         mw(f"Most {RENT_SHORT.lower()} 25%", f"Least {RENT_SHORT.lower()} 25%", f"Most vs. least {RENT_SHORT.lower()}")]
spearman = {"income": round(stats.spearmanr(t.mi_to_center, t.med_hh_income, nan_policy="omit")[0], 3),
            "rent": round(stats.spearmanr(t.mi_to_center, t[RENT], nan_policy="omit")[0], 3),
            "fvi": round(stats.spearmanr(t.mi_to_center, t.fvi_score)[0], 3)}
ex = t[t.fvi >= 1]
spearman_exposed = {"income": round(stats.spearmanr(ex.mi_to_center, ex.med_hh_income, nan_policy="omit")[0], 3),
                    "rent": round(stats.spearmanr(ex.mi_to_center, ex[RENT], nan_policy="omit")[0], 3)}
sens = {"fvi80_high_pct_within_1mi": round(100 * t.loc[(t.fvi_80s >= 4) & t.covered_1mi, "pop"].sum()
                                           / t.loc[t.fvi_80s >= 4, "pop"].sum(), 1)}
print(tests, spearman, spearman_exposed, sens)


# =============================================================================================
# 6. WHERE COULD NEW CENTERS GO? (greedy maximal-coverage model)
# Tests whether adding centers could close the gap. Following NYCEM's rule that centers sit
# outside evacuation zones, candidate sites are only tracts outside zones 1-6. Each round picks
# the candidate whose 1-mile radius reaches the most still-uncovered High-FVI residents, then
# marks them covered, five rounds in all. It also computes a ceiling: how many High-FVI residents
# could be reached if every dry candidate got a center. Finally it breaks High-FVI coverage
# down by borough.
# =============================================================================================
hv = t[t.fvi >= 4].reset_index(drop=True)
hvP = np.c_[hv.representative_point().x, hv.representative_point().y]
cand = t[t.evac_zone.isna()].reset_index(drop=True)
cP = np.c_[cand.representative_point().x, cand.representative_point().y]
reach = np.sqrt(((cP[:, None, :] - hvP[None, :, :]) ** 2).sum(-1)) <= MILE_FT    # candidates x hv tracts
uncov = ~hv.covered_1mi.values.copy()
proposals = []
for i in range(N_NEW_SITES):
    gain = (reach & uncov) @ hv["pop"].values
    j = int(gain.argmax())
    if gain[j] == 0:
        break
    hit = reach[j] & uncov
    proposals.append({"rank": i + 1, "GEOID": cand.GEOID[j], "nta": cand.ntaname[j], "boro": cand.boroname[j],
                      "new_pop_covered": int(gain[j]), "tracts_covered": int(hit.sum()),
                      "geometry": cand.representative_point().iloc[j]})
    uncov &= ~hit
prop = gpd.GeoDataFrame(proposals, geometry="geometry", crs=t.crs).to_crs(4326)
siting = {"hv_pop": int(hv["pop"].sum()), "hv_pop_covered_now": int(hv.loc[hv.covered_1mi, "pop"].sum()),
          "hv_pop_covered_after": int(hv["pop"].sum() - hv.loc[uncov, "pop"].sum()),
          "hv_pop_max_coverable": int(hv.loc[reach.any(0) | hv.covered_1mi.values, "pop"].sum())}
by_boro = (hv.assign(cp=hv["pop"] * hv.covered_1mi).groupby("boroname")
             .agg(pop=("pop", "sum"), cp=("cp", "sum"), mi=("mi_to_center", "median")).reset_index())
by_boro["pct_within_1mi"] = (100 * by_boro.cp / by_boro["pop"]).round(1)
print(siting); print(prop.drop(columns="geometry"))


# =============================================================================================
# 7. CASE STUDIES
# Rolls flood-exposed tracts up to neighborhoods (NTAs) and takes a population-weighted average
# gap. It keeps neighborhoods with at least 5,000 residents and 3 tracts so one odd tract can't
# drive the result, then picks the top-gap neighborhood in each of the three highest-ranked
# boroughs.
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
# 8. EXPORT FOR THE WEBSITE
# Writes everything the dashboard reads into docs/data/. tracts.geojson holds simplified tract
# shapes with their attributes; centers, proposed sites and simplified zones are separate files;
# summary.json holds every number quoted on the site. bundle.js packs all of it into one file so
# index.html also works when opened by double-click. A full tract-level CSV goes to data/clean/
# for anyone who wants to check the numbers.
# =============================================================================================
keep = ["GEOID", "boroname", "ntaname", "pop", "med_hh_income", "pct_poverty", "pct_renter", "pct_65plus",
        "fshri", "fvi", "fvi_80s", "fvi_group", "inc_q", "rent_q", "evac_zone",
        "mi_to_center", "covered_1mi", "centers_within_2mi", "need", "coverage", "gap"]
keep += [c for c in ("pct_rent_burdened", "pct_no_vehicle", "pct_disability") if c in t]
web = t[keep + ["geometry"]].copy()
web["rent_val"] = t[RENT]
web["geometry"] = shapely.set_precision(web.geometry.simplify(40).to_crs(4326).values, 1e-5)
web = gpd.GeoDataFrame(web, geometry="geometry", crs=4326)
for c in web.select_dtypes("float").columns:
    web[c] = web[c].round(3)

zw = zones.assign(zone=pd.to_numeric(zones.hurricane_, errors="coerce")).dropna(subset=["zone"])
zw = zw[zw.zone <= 6].dissolve("zone").reset_index()[["zone", "geometry"]]
zw["geometry"] = shapely.set_precision(zw.geometry.simplify(80).to_crs(4326).values, 1e-5)
zw = gpd.GeoDataFrame(zw, geometry="geometry", crs=4326)
cw = centers.to_crs(4326)[["bldg_name", "bldg_add", "city", "accessible", "geometry"]]

summary = {
    "n_tracts": len(t), "n_centers": len(centers), "pop": int(t["pop"].sum()),
    "rent_var": RENT, "rent_label": RENT_LABEL, "rent_short": RENT_SHORT,
    "comparison": comparison.to_dict("records"), "tests": tests, "spearman": spearman,
    "spearman_exposed": spearman_exposed, "sensitivity": sens,
    "siting": siting, "hv_by_boro": by_boro.drop(columns="cp").round(2).to_dict("records"),
    "proposals": prop.drop(columns="geometry").to_dict("records"),
    "cases": cases.drop(columns="gw").round(3).to_dict("records"),
}
files = {"tracts.geojson": web.to_json(drop_id=True), "centers.geojson": cw.to_json(drop_id=True),
         "proposed_centers.geojson": prop.to_json(drop_id=True), "zones.geojson": zw.to_json(drop_id=True),
         "summary.json": json.dumps(summary, indent=1, default=str)}
for name, txt in files.items():
    (OUT / name).write_text(txt)
bundle = {"tracts": json.loads(files["tracts.geojson"]), "centers": json.loads(files["centers.geojson"]),
          "prop": json.loads(files["proposed_centers.geojson"]), "zones": json.loads(files["zones.geojson"]),
          "summary": json.loads(files["summary.json"])}
(OUT / "bundle.js").write_text("window.DATA = " + json.dumps(bundle, separators=(",", ":"), default=str) + ";")
t.drop(columns="geometry").to_csv(CLEAN / "tracts_coverage_analysis.csv", index=False)
print("wrote docs/data/")
