# Flood Vulnerability and Evacuation Access in NYC
Madeleine Gallop, Mengjing Xu, Yingfeng Wan. PLAN6921 Urban Analytics for Social Good, Fall 2026

Do NYCEM's 60 hurricane evacuation centers line up with the census tracts that have high flood vulnerability (FVI) and high rates of low-income, rent-burdened households?

Website: https://madgallop.github.io/social_good/

The report has our methods, findings and limitations. This repo has the code and data.

## Files
- `flood_equity.ipynb` downloads and cleans the data and joins it into one table by census tract (`data/clean/tracts_nycem_fvi_acs.gpkg`)
- `analysis/build_dashboard_data.py` runs the analysis (coverage, group comparisons, gap score, siting model, case studies) and saves the website data to `docs/data/`
- `analysis/acs_extra.py` pulls rent burden and car ownership on their own (optional)
- `docs/` is the website

## How to run
```
pip install geopandas matplotlib requests
```
1. Open `flood_equity.ipynb` from this folder and run all cells
2. `python analysis/build_dashboard_data.py`
3. Open `docs/index.html`

The raw data is already in `data/raw/`, so you only need a Census API key if you want to pull the Census data again. Set it in your terminal with `export CENSUS_API_KEY=...` and don't commit it.

## Data
- [Hurricane Evacuation Centers](https://data.cityofnewyork.us/d/p5md-weyf) and [Hurricane Evacuation Zones](https://data.cityofnewyork.us/d/epne-qv9x), NYCEM
- [Flood Vulnerability Index](https://data.cityofnewyork.us/d/mrjc-v9pm), Mayor's Office of Climate and Environmental Justice
- [2020 Census Tracts](https://data.cityofnewyork.us/d/63ge-mke6), NYC Department of City Planning
- American Community Survey 2020-24 5-year estimates (tables B01001, B19013, B17001, B25003, B25070, B25044), US Census Bureau
