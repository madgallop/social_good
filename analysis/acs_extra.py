"""
Pull extra ACS 2020-24 tract variables the outline asks for: rent burden, car-free households, disability.
Run on your laptop (needs internet):
    export CENSUS_API_KEY=your_key      # never commit the key
    python analysis/acs_extra.py
Then re-run analysis/build_dashboard_data.py. It picks up data/raw/acs2024_extra.csv automatically if present.
"""
import os
from pathlib import Path
import pandas as pd, requests

KEY = os.environ["CENSUS_API_KEY"]
OUT = Path(__file__).resolve().parents[1] / "data/raw/acs2024_extra.csv"
VARS = {
    "B25070_001E": "rent_hh", "B25070_007E": "rb_30_35", "B25070_008E": "rb_35_40",
    "B25070_009E": "rb_40_50", "B25070_010E": "rb_50plus",            # gross rent as % of income
    "B25044_001E": "hh_veh", "B25044_003E": "own_noveh", "B25044_010E": "rent_noveh",  # vehicles available
}
SUBJ = {"S1810_C03_001E": "pct_disability"}                            # subject table, already a %
frames = []
for county in ["005", "047", "061", "081", "085"]:                      # Bronx, Kings, NY, Queens, Richmond
    for ds, v in [("acs/acs5", VARS), ("acs/acs5/subject", SUBJ)]:
        r = requests.get(f"https://api.census.gov/data/2024/{ds}",
                         params={"get": ",".join(v), "for": "tract:*", "in": f"state:36 county:{county}", "key": KEY}, timeout=120)
        r.raise_for_status()
        d = pd.DataFrame(r.json()[1:], columns=r.json()[0]).rename(columns=v)
        d["GEOID"] = d.state + d.county + d.tract
        frames.append(d.drop(columns=["state", "county", "tract"]).set_index("GEOID"))
df = pd.concat([pd.concat(frames[i::2]) for i in (0, 1)], axis=1).apply(pd.to_numeric, errors="coerce")
df = df.where(df >= 0)
df["pct_rent_burdened"] = df[["rb_30_35", "rb_35_40", "rb_40_50", "rb_50plus"]].sum(axis=1) / df.rent_hh
df["pct_no_vehicle"] = (df.own_noveh + df.rent_noveh) / df.hh_veh
df["pct_disability"] = df.pct_disability / 100
df[["pct_rent_burdened", "pct_no_vehicle", "pct_disability"]].reset_index().to_csv(OUT, index=False)
print("wrote", OUT, len(df))
