# Madeleine: Analysis + Website (~6.5 min)
Scope: NYCEM evacuation centers + zones, NYC Flood Vulnerability Index, Census ACS 2020–24 (incl. rent burden). No DEP data.
Numbers are from docs/data/summary.json.

**0:00 Question + approach (45s)**
- Do NYCEM's 60 hurricane evacuation centers line up with tracts that have high FVI and lots of low-income, rent-burdened households?
- Unit: 2,228 census tracts. "High FVI" = 2050s storm-surge/tidal FVI classes 4–5 (219 tracts, ~898k people). Comparison = tracts with no flood exposure, and income/rent quartiles.
- Coverage = within 1 mile (straight line) of a center.

**0:45 Map demo (1.5 min)**
- FVI layer: southern Brooklyn, the Rockaways and Jamaica Bay, East Harlem/LES, the Bronx shore, Staten Island's east shore.
- Turn on evacuation zones + centers + 1-mile radius: centers sit just outside the zones, mostly in the inland core.
- Switch to the gap layer: red = farther from a center than need suggests.

**2:15 Finding 1: vulnerability (1 min)**
- 16.3% of High-FVI residents are within 1 mile of a center, compared with 68.0% of residents with no flood exposure.
- Median distance 2.26 mi vs 0.78 mi; point to the boxplot, where the middle half of High-FVI tracts sits entirely past the 1-mile line. 57% of High-FVI tracts are more than 2 mi away.
- Brooklyn has the most High-FVI residents (~382k), and only 1.9% of them are within a mile.
- Planner caveat: NYCEM puts centers outside the zones on purpose. The issue is getting there.

**3:15 Finding 2: income + rent (1 min)**: the surprise
- Proximity does not disadvantage low-income tracts. Lowest-income tracts are within a mile 64.9% of the time, compared with 52.9% for the highest-income ones, because centers are schools in dense neighborhoods.
- Correlation (pandas .corr(), like Week 4): distance vs. FVI r = 0.50; vs. income r = 0.03; vs. rent burden r = 0.01. Distance follows flood exposure, not income.
- Rent burden: no citywide difference (median 0.94 vs 0.96 mi for most vs least rent-burdened).
- It compounds at the overlap: High FVI + below-median income (~553k people) → only 20.7% covered, and 58% of those households have no car (53% citywide).
- High FVI + above-median rent burden → only 15.8% covered (median 2.34 mi).

**4:15 Case studies (45s)**: click the cards
- Brighton Beach (Brooklyn, zone 1, FVI 5): many older adults, ~63% car-free, ~2.7 mi to a center. Biggest gap.
- Rockaway Beach–Arverne–Edgemere (Queens, zone 1): median 7.7 mi, across Jamaica Bay.
- Throgs Neck–Schuylerville (Bronx): higher income and mostly car-owning. Its gap is distance + rent burden, a reminder that the gap score isn't just poverty.

**5:00 Siting (1 min)**
- We tested where 5 new centers would help most: one at a time, only on dry land outside the zones (NYCEM's own rule), each where it reaches the most uncovered High-FVI residents. 5 new centers → coverage goes from 16.3% to 32.5%.
- Ceiling: even unlimited dry sites reach only ~44%. Most High-FVI residents live too deep in the zones.
- So the real equity lever is **transportation**: evacuation buses, paratransit, and pre-registration for people who need help.

**6:00 Future work + limits (30s) → hand off**
- Next phase: inland cloudburst flooding (like Ida), which the FVI doesn't score.
- Limits: proximity ≠ use or capacity; straight-line distance; 1 mile is our benchmark, not NYCEM's; MAUP: results depend on using census tracts (Week 5).
