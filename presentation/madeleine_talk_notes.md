# Madeleine: Analysis + Website (~6.5 min)
Scope: NYCEM evacuation centers + zones, NYC Flood Vulnerability Index, Census ACS. 311/DEP = future work.
Numbers are from docs/data/summary.json. If you run acs_extra.py (rent burden), rerun the build and recheck the income/rent numbers.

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
- Median distance 2.26 mi vs 0.78 mi (Mann-Whitney p < 0.001). 57% of High-FVI tracts are more than 2 mi away.
- Brooklyn has the most High-FVI residents (~382k), and only 1.9% of them are within a mile.
- Planner caveat: NYCEM puts centers outside the zones on purpose. The issue is getting there.

**3:15 Finding 2: income + rent (1 min)**: the surprise
- Proximity does not disadvantage low-income tracts. Lowest-income tracts are within a mile 64.9% of the time, compared with 52.9% for the highest-income ones, because centers are schools in dense neighborhoods.
- Among flood-exposed tracts, distance doesn't track income (ρ ≈ 0).
- It compounds at the overlap: High FVI + below-median income (~553k people) → only 20.7% covered, and these are the households least likely to have a car.

**4:15 Case studies (45s)**: click the cards
- Spring Creek–Starrett City (Brooklyn, zone 2): median income ~$38k, 88% renters, 2.5 mi away.
- Rockaway Beach–Arverne–Edgemere (zone 1): median 7.7 mi.
- East Harlem South (zone 1): 93% renters, ~$39k income. The highest need in Manhattan.

**5:00 Siting (1 min)**
- Greedy max-coverage, using only dry sites outside the zones (NYCEM's own rule): 5 new centers → coverage goes from 16% to 32%.
- Ceiling: even unlimited dry sites reach only ~44%. Most High-FVI residents live too deep in the zones.
- So the real equity lever is **transportation**: evacuation buses, paratransit, and pre-registration for people who need help.

**6:00 Future work + limits (30s) → hand off**
- 71% of 311 flood complaints come from tracts with no FVI exposure. Cloudburst flooding (Ida) is a different, DEP-led problem with no shelter layer. That's the next phase.
- Limits: proximity ≠ use or capacity; straight-line distance; 1 mile is our benchmark, not NYCEM's.
