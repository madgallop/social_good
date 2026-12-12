# Can New Yorkers in flood zones reach an evacuation center?
**Mengjing · Yifan · Madeleine · Urban Data For Social Good, Fall 2026**

**Research question:** Do NYC Emergency Management (NYCEM) hurricane evacuation centers align spatially with census tracts
that have high Flood Vulnerability Index (FVI) scores and high rates of low-income, rent-burdened households?

## Pipeline
| Step | File | What it does |
|---|---|---|
| 1 | `flood_equity.ipynb` | Downloads and cleans the data, and joins it into one row per 2020 census tract → `data/clean/tracts_nycem_fvi_acs.gpkg` |
| 2 | `analysis/build_dashboard_data.py` | The analysis: FVI groups, 1-mile coverage, income and rent-burden comparisons, correlations, siting model, case studies → `docs/data/` |
| 3 | `docs/` | The website (`index.html`, `style.css`, `app.js`), which reads `docs/data/` |

Run from this folder: open the notebook and run all cells, then `python analysis/build_dashboard_data.py`.
Needs `pip install geopandas matplotlib requests`.

## Data sources
| File (`data/raw/`) | Source | Publisher | Used for |
|---|---|---|---|
| `hurricane_evacuation_centers.geojson` | NYC Open Data [p5md-weyf](https://data.cityofnewyork.us/d/p5md-weyf) | NYCEM | The 60 evacuation centers: the resource we measure access to |
| `hurricane_evacuation_zones.geojson` | NYC Open Data [epne-qv9x](https://data.cityofnewyork.us/d/epne-qv9x) | NYCEM | Zones 1–6: which tracts may be ordered to evacuate. New centers in the siting model must sit outside them |
| `flood_vulnerability_index.geojson` | NYC Open Data [mrjc-v9pm](https://data.cityofnewyork.us/d/mrjc-v9pm) | Mayor's Office of Climate & Environmental Justice | Tract FVI: storm-surge and tidal exposure plus social susceptibility, for today, the 2050s and the 2080s |
| `census_tracts_2020.geojson` | NYC Open Data [63ge-mke6](https://data.cityofnewyork.us/d/63ge-mke6) | NYC Dept. of City Planning | Tract boundaries and neighborhood (NTA) names, the join key |
| `acs2024_5yr_tracts.csv` | Census API, ACS 2020–24 5-year | US Census Bureau | Population, median income (B19013), poverty (B17001), renters (B25003), age 65+ (B01001) |
| `acs2024_housing_tracts.csv` / `acs2024_extra.csv` | Census API, ACS 2020–24 5-year | US Census Bureau | Rent burden ≥30% (B25070), no-vehicle households (B25044), disability (S1810) |

The ACS 2020–24 five-year estimates (released Jan 2026) are the newest Census data published for individual tracts.
The notebook has a full variable-by-variable table.
To re-pull the Census data, run `export CENSUS_API_KEY=...` in your terminal. **Never commit the key.**

## View the website
- Double-click `docs/index.html`. It works offline except for the basemap and fonts.
- Or in VS Code, right-click `docs/index.html` → *Open with Live Server*.
- Published: GitHub repo Settings → Pages → `main` / `/docs`.

## Key definitions
- **High FVI:** 2050s FVI (higher of storm-surge and tidal) in classes 4–5. **No exposure:** FVI 0.
- **Covered:** the tract's interior point is ≤ 1 mile (straight line) from an evacuation center.
- **Gap:** need percentile (FVI + low income + rent burden) minus coverage percentile.

## Limitations
Proximity isn't the same as use, and we don't know center capacity. Distances are straight-line, not walking or transit.
1 mile is our benchmark, not an NYCEM standard. The FVI covers coastal flooding only, not inland cloudburst flooding.
MAUP: results depend on using census tracts, and tract averages hide block- and building-level differences such as basement apartments.
