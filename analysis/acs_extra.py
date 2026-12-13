"""
Pulls rent burden and car ownership for every NYC census tract from the Census
(ACS 2020-24 five-year estimates) and saves them to data/raw/acs2024_extra.csv.

flood_equity.ipynb can pull these itself, so you only need this if you want the two
measures on their own. You need a Census API key. Set it in your terminal first and
never paste it into a file:
    export CENSUS_API_KEY=your_key
    python analysis/acs_extra.py
"""
import os
from pathlib import Path
import pandas as pd
import requests

KEY = os.environ["CENSUS_API_KEY"]
OUT = Path(__file__).resolve().parents[1] / "data/raw/acs2024_extra.csv"

# the Census table columns we need
VARS = {
    # gross rent as a share of income: all renters, then the 30-35%, 35-40%, 40-50% and 50%+ groups
    "B25070_001E": "rent_hh", "B25070_007E": "rb_30_35", "B25070_008E": "rb_35_40",
    "B25070_009E": "rb_40_50", "B25070_010E": "rb_50plus",
    # vehicles available: all households, then owners and renters with no car
    "B25044_001E": "hh_veh", "B25044_003E": "own_noveh", "B25044_010E": "rent_noveh",
}

# one request per borough (Bronx, Brooklyn, Manhattan, Queens, Staten Island)
frames = []
for county in ["005", "047", "061", "081", "085"]:
    r = requests.get("https://api.census.gov/data/2024/acs/acs5",
                     params={"get": ",".join(VARS), "for": "tract:*", "in": f"state:36 county:{county}", "key": KEY},
                     timeout=120)
    r.raise_for_status()
    rows = r.json()
    d = pd.DataFrame(rows[1:], columns=rows[0]).rename(columns=VARS)
    d["GEOID"] = d.state + d.county + d.tract
    frames.append(d.drop(columns=["state", "county", "tract"]))

df = pd.concat(frames).set_index("GEOID").apply(pd.to_numeric, errors="coerce")
df = df.where(df >= 0)   # the Census uses big negative numbers for "no estimate"

# rent burden: renters paying 30% or more of their income on rent
df["pct_rent_burdened"] = df[["rb_30_35", "rb_35_40", "rb_40_50", "rb_50plus"]].sum(axis=1) / df.rent_hh
# households with no car, owners and renters together
df["pct_no_vehicle"] = (df.own_noveh + df.rent_noveh) / df.hh_veh

df[["pct_rent_burdened", "pct_no_vehicle"]].reset_index().to_csv(OUT, index=False)
print("saved", OUT, len(df), "tracts")
