"""
NYCEM-only coverage + equity analysis for the NYC flood-response dashboard.

Research question:
  Do NYCEM hurricane evacuation centers align spatially with census tracts that have
  high Flood Vulnerability Index (FVI) scores and high rates of low-income, rent-burdened households?

  Population:  residents of tracts with high FVI (2050s storm surge / tidal, classes 4-5)
  Exposure:    proximity to NYCEM evacuation centers (1-mile straight-line coverage)
  Comparison:  tracts with no FVI flood exposure, and higher-income / less rent-burdened tracts
  Outcome:     gap in evacuation-center coverage

Core data: NYCEM centers + zones, NYC FVI, Census ACS.
311 / DEP data appear ONLY in the "suggested future work" block at the end (section 8).

Run from the social_good folder:   python analysis/build_dashboard_data.py
Optional first:                     python analysis/acs_extra.py   (adds rent burden; needs CENSUS_API_KEY)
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
MILE_FT = 5280            # EPSG:2263 units are feet
N_NEW_SITES = 5

# ---------------------------------------------------------------- 1. load
t = gpd.read_file(CLEAN / "tracts_flood_equity.gpkg")                 # built by flood_equity.ipynb, EPSG:2263
t = t[t["pop"] >= 100].copy()
centers = gpd.read_file(RAW / "hurricane_evacuation_centers.geojson").to_crs(t.crs)
zones = gpd.read_file(RAW / "hurricane_evacuation_zones.geojson").to_crs(t.crs)

extra = RAW / "acs2024_extra.csv"                                     # rent burden etc. (optional)
if extra.exists():
    t = t.merge(pd.read_csv(extra, dtype={"GEOID": str}), on="GEOID", how="left")
RENT = "pct_rent_burdened" if "pct_rent_burdened" in t else "pct_renter"
RENT_LABEL = "rent-burdened households (≥30% of income on rent)" if RENT == "pct_rent_burdened" else "renter households (rent-burden pull pending)"
RENT_SHORT = "Rent-burdened" if RENT == "pct_rent_burdened" else "Renters"
print("rent variable:", RENT)

pts = t[["GEOID", "geometry"]].copy(); pts["geometry"] = t.representative_point()

# ---------------------------------------------------------------- 2. flood vulnerability (FVI only)
# FVI 2050s = max(storm surge, tidal) score. 0 = no residential flood exposure; 1-5 = FVI class among exposed tracts
# (the FVI already combines exposure with FSHRI social susceptibility).
t["fvi"] = t[["ss_50s", "tid_50s"]].max(axis=1).fillna(0).astype(int)
t["fvi_80s"] = t[["ss_80s", "tid_80s"]].max(axis=1).fillna(0).astype(int)   # sensitivity check
t["fvi_group"] = np.select([t.fvi >= 4, t.fvi >= 1], ["High (FVI 4–5)", "Moderate (FVI 1–3)"], "No exposure (0)")

def quartile(col):
    return pd.qcut(t[col].rank(method="first"), 4, labels=["Q1", "Q2", "Q3", "Q4"]).astype(str).where(t[col].notna())
t["inc_q"] = quartile("med_hh_income")
t["rent_q"] = quartile(RENT)

zj = gpd.sjoin(pts, zones[["hurricane_", "geometry"]], predicate="within")
zj["z"] = pd.to_numeric(zj["hurricane_"], errors="coerce")
t = t.merge(zj.groupby("GEOID").z.min().rename("evac_zone"), on="GEOID", how="left")

# ---------------------------------------------------------------- 3. coverage
P = np.c_[pts.geometry.x, pts.geometry.y]
C = np.c_[centers.geometry.x, centers.geometry.y]
D = np.sqrt(((P[:, None, :] - C[None, :, :]) ** 2).sum(-1)) / MILE_FT     # tract x center distance, miles
t["mi_to_center"] = D.min(1)
t["covered_1mi"] = t.mi_to_center <= 1
t["centers_within_2mi"] = (D <= 2).sum(1)

# ---------------------------------------------------------------- 4. need vs. coverage gap
rk = lambda s: s.rank(pct=True)
t["fvi_score"] = t.fvi + t.fshri.fillna(3) / 10                         # FVI class, FSHRI breaks ties
t["need"] = pd.concat([rk(t.fvi_score), 1 - rk(t.med_hh_income), rk(t[RENT])], axis=1).mean(axis=1)
t["coverage"] = 1 - rk(t.mi_to_center)
t["gap"] = t.need - t.coverage                                          # > 0 = farther from centers than need suggests

# ---------------------------------------------------------------- 5. group comparison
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
# within flood-exposed tracts: is distance worse for poorer / more rent-burdened ones?
ex = t[t.fvi >= 1]
spearman_exposed = {"income": round(stats.spearmanr(ex.mi_to_center, ex.med_hh_income, nan_policy="omit")[0], 3),
                    "rent": round(stats.spearmanr(ex.mi_to_center, ex[RENT], nan_policy="omit")[0], 3)}
sens = {"fvi80_high_pct_within_1mi": round(100 * t.loc[(t.fvi_80s >= 4) & t.covered_1mi, "pop"].sum() / t.loc[t.fvi_80s >= 4, "pop"].sum(), 1)}
print(tests, spearman, spearman_exposed, sens)

# ---------------------------------------------------------------- 6. where should new centers go? (greedy max-coverage)
# NYCEM sites centers OUTSIDE evacuation zones so they stay dry, so candidates = tracts outside zones 1-6.
# Each step picks the candidate whose 1-mile radius reaches the most still-uncovered High-FVI residents.
hv = t[(t.fvi >= 4)].reset_index(drop=True)
hvP = np.c_[hv.representative_point().x, hv.representative_point().y]
cand = t[t.evac_zone.isna()].reset_index(drop=True)
cP = np.c_[cand.representative_point().x, cand.representative_point().y]
reach = np.sqrt(((cP[:, None, :] - hvP[None, :, :]) ** 2).sum(-1)) <= MILE_FT     # candidate x hv tract
uncov = ~hv.covered_1mi.values.copy()
proposals = []
for i in range(N_NEW_SITES):
    gain = (reach & uncov) @ hv["pop"].values
    j = int(gain.argmax())
    if gain[j] == 0: break
    hit = reach[j] & uncov
    proposals.append({"rank": i + 1, "GEOID": cand.GEOID[j], "nta": cand.ntaname[j], "boro": cand.boroname[j],
                      "new_pop_covered": int(gain[j]), "tracts_covered": int(hit.sum()),
                      "geometry": cand.representative_point().iloc[j]})
    uncov &= ~hit
prop = gpd.GeoDataFrame(proposals, geometry="geometry", crs=t.crs).to_crs(4326)
by_boro = (hv.assign(cp=hv["pop"] * hv.covered_1mi).groupby("boroname")
             .agg(pop=("pop", "sum"), cp=("cp", "sum"), mi=("mi_to_center", "median")).reset_index())
by_boro["pct_within_1mi"] = (100 * by_boro.cp / by_boro["pop"]).round(1)
siting = {"hv_pop": int(hv["pop"].sum()), "hv_pop_covered_now": int(hv.loc[hv.covered_1mi, "pop"].sum()),
          "hv_pop_covered_after": int(hv["pop"].sum() - hv.loc[uncov, "pop"].sum()),
          # ceiling: High-FVI residents within 1 mi of ANY tract outside the evacuation zones (unlimited new sites)
          "hv_pop_max_coverable": int(hv.loc[reach.any(0) | hv.covered_1mi.values, "pop"].sum())}
print(siting); print(prop.drop(columns="geometry"))

# ---------------------------------------------------------------- 7. case studies: biggest gaps among flood-exposed neighborhoods
nta = (t[t.fvi >= 1].assign(gw=lambda d: d.gap * d["pop"]).groupby(["boroname", "ntaname"])
         .agg(pop=("pop", "sum"), gw=("gw", "sum"), tracts=("GEOID", "size"), mi=("mi_to_center", "median"),
              inc=("med_hh_income", "median"), rent=(RENT, "mean"), fvi=("fvi", "mean"), zone=("evac_zone", "min"))
         .reset_index())
nta["gap"] = nta.gw / nta["pop"]
nta = nta[(nta["pop"] >= 5000) & (nta.tracts >= 3)].sort_values("gap", ascending=False)
cases = nta.groupby("boroname").head(1).head(3)
print(cases)

# ---------------------------------------------------------------- 8. SUGGESTED FUTURE WORK: 311 / DEP (not part of the core question)
# Evacuation centers answer coastal surge. Cloudburst flooding (sewer backups, street flooding) is DEP's domain.
c311 = pd.concat([pd.read_csv(f, usecols=["created_date", "descriptor"]) for f in sorted(RAW.glob("311_flooding_*.csv"))])
c311["created_date"] = pd.to_datetime(c311.created_date, errors="coerce")
c311["kind"] = c311.descriptor.str.extract(r"^([A-Za-z /]+?)(?: \(|$)")[0].str.strip()
monthly = c311.set_index("created_date").groupby("kind").resample("MS", include_groups=False).size().unstack(0).fillna(0).astype(int)
daily = c311.set_index("created_date").resample("D").size()
future = {
    "n_311": int(len(c311)),
    "pct_311_no_fvi": round(100 * t.loc[t.fvi == 0, "n_311_flood"].sum() / t.n_311_flood.sum(), 1),
    "pct_311_outside_zones": round(100 * t.loc[t.evac_zone.isna(), "n_311_flood"].sum() / t.n_311_flood.sum(), 1),
    "pct_sewer_no_fvi": round(100 * t.loc[t.fvi == 0, "n_sewer"].sum() / t.n_sewer.sum(), 1),
    "storm_days": [{"date": d.strftime("%Y-%m-%d"), "n": int(n)} for d, n in daily.nlargest(4).items()],
    "monthly": {"months": [d.strftime("%Y-%m") for d in monthly.index], **{k: monthly[k].tolist() for k in monthly.columns}},
}
print("future:", {k: v for k, v in future.items() if k not in ("monthly",)})

# ---------------------------------------------------------------- 9. export
keep = ["GEOID", "boroname", "ntaname", "pop", "med_hh_income", "pct_poverty", "pct_renter", "pct_65plus",
        "fshri", "fvi", "fvi_80s", "fvi_group", "inc_q", "rent_q", "evac_zone", "in_sandy_zone",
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
    "siting": siting, "hv_by_boro": by_boro.drop(columns="cp").round(2).to_dict("records"), "proposals": prop.drop(columns="geometry").to_dict("records"),
    "cases": cases.drop(columns="gw").round(3).to_dict("records"), "future": future,
}
files = {"tracts.geojson": web.to_json(drop_id=True), "centers.geojson": cw.to_json(drop_id=True),
         "proposed_centers.geojson": prop.to_json(drop_id=True), "zones.geojson": zw.to_json(drop_id=True), "summary.json": json.dumps(summary, indent=1, default=str)}
for name, txt in files.items():
    (OUT / name).write_text(txt)
# bundle.js lets index.html work when double-clicked (file://), where fetch() is blocked
bundle = {"tracts": json.loads(files["tracts.geojson"]), "centers": json.loads(files["centers.geojson"]),
          "prop": json.loads(files["proposed_centers.geojson"]), "zones": json.loads(files["zones.geojson"]), "summary": json.loads(files["summary.json"])}
(OUT / "bundle.js").write_text("window.DATA = " + json.dumps(bundle, separators=(",", ":"), default=str) + ";")
t.drop(columns="geometry").to_csv(CLEAN / "tracts_coverage_analysis.csv", index=False)
print("wrote docs/data/")
