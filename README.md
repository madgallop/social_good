# NYC Flood Response Equity (Mengjing, Yifan, Madeleine)

Open `flood_equity.ipynb` from this folder and run the cells top to bottom. The raw data is already in `data/raw/`, so the download cells skip files that already exist. To re-download, set `FORCE = True` or delete the file.

## Data (`data/raw/`)
| File | Source | Notes |
|---|---|---|
| `311_flooding_YYYY.csv` | 311 (erm2-nwe9), DEP "Sewer" complaints | Covers 2020–Jul 2026. Descriptors: Sewer Backup (SA), Manhole Overflow (SA1), Catch Basin Clogged/Flooding (SC), Street Flooding (SJ), Highway Flooding (SH). About 148k rows. |
| `sewer_backups_view.csv` | t4c7-6i2w | The curated view named in the proposal. It only has about 1.4k rows, so the analysis uses the full 311 pull. |
| `flood_vulnerability_index.geojson` | mrjc-v9pm | `fshri` = socioeconomic susceptibility/recovery score (1–5). `ss_*`/`tid_*` = full FVI scores (exposure + FSHRI) for storm surge and tidal flooding. Coastal only, no stormwater. |
| `hurricane_evacuation_centers.geojson` | p5md-weyf | NYCEM, 60 centers |
| `hurricane_evacuation_zones.geojson` | epne-qv9x | NYCEM zones 1–6 |
| `sandy_inundation_zone.geojson` | 5xsi-dfpx | |
| `dep_green_infrastructure.geojson` | df32-vzax | DEP rain gardens, bioswales, etc. |
| `floodnet_sensors.csv`, `floodnet_flood_events.csv` | kb2e-tjy3, aq7i-eu5q | |
| `census_tracts_2020.geojson` | 63ge-mke6 | |
| `acs2024_5yr_tracts.csv` | ACS 2020–24 5-yr | Income, poverty, tenure, race, 65+. This copy came from Census Reporter. Delete it and run the ACS cell with your Census key to pull it fresh. |

## Outputs
- `data/clean/tracts_flood_equity.gpkg` / `.csv`: one row per tract, with vulnerability, impacts, resources and demographics
- `figures/`: maps, timeline, income-quintile boxplots, need-vs-resources gap

## Caveats
- 311 complaints show reporting behavior as well as flooding. Lower-income areas may under-report. Compare against FloodNet events and the FVI exposure scores.
- "Response time" means time to close the 311 ticket. It doesn't measure how fast anyone actually responded on the ground.
- Evacuation centers are a hurricane resource. Most sewer backups and street flooding come from cloudbursts, which have no matching NYCEM site layer.

## Coverage analysis + website (added Dec 11)
**Scope:** the core analysis uses only NYCEM (evacuation centers + zones), the Flood Vulnerability Index and Census ACS.
311 / DEP / FloodNet data appear only in the website's *Suggested future work* section.

```
analysis/build_dashboard_data.py   # NYCEM-only research-question analysis -> docs/data/*  (run after the notebook)
analysis/acs_extra.py              # rent burden (needed for the 'rent-burdened' part of the question), no-car, disability from Census API (needs CENSUS_API_KEY env var)
docs/                              # the website (index.html, style.css, app.js, data/)
```
**Run:** `pip install geopandas scipy` then `python analysis/build_dashboard_data.py` from this folder.

**View locally:** double-click `docs/index.html` (works offline except basemap/fonts), or in VS Code right-click `docs/index.html` → *Open with Live Server*, or `cd docs && python -m http.server` → http://localhost:8000.

**Publish (GitHub Desktop):** File → Add Local Repository → this folder → *create a repository* → Publish (uncheck "Keep this code private" if you want Pages on a free account). On github.com: Settings → Pages → Source *Deploy from a branch* → `main` / `/docs` → Save. Site appears at `https://<user>.github.io/<repo>/` in ~1 min.

Never commit the Census key: use `export CENSUS_API_KEY=...` in your terminal (`.env` is gitignored).
