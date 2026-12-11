# Madeleine: Analysis + Website (~6.5 min)
Numbers come from docs/data/summary.json. Rerun the script if the data changes.

**0:00 How we framed it (45s)**
- Unit: 2,228 census tracts. Joined FVI, 311 flood complaints (2020–26), NYCEM centers/zones, DEP green infra, FloodNet sensors, ACS.
- FVI only covers *coastal* flooding, but Ida-style cloudbursts cause most sewer backups. So "flood vulnerability" here is a composite: coastal FVI 2050s + 311 complaints per capita + FSHRI social score. Top quartile = high vulnerability.
- Coverage = within 1 mile (straight line) of an evacuation center.

**0:45 Map demo (1.5 min)**: on the site
- Flood vulnerability layer: southern Brooklyn, the Rockaways, SE Queens, Staten Island east shore, plus inland Queens.
- Turn on centers + 1-mile walk-shed. Centers cluster in the dense inland core.
- Gap layer: red = need outruns resources.

**2:15 Finding 1: vulnerability vs. coverage (1 min)**
- 30.7% of high-vulnerability residents are within 1 mi of a center, compared with 75.3% of low-vulnerability residents. Median distance 1.40 mi vs 0.65 mi (Mann-Whitney p < 0.001).
- Only 35.8% of evacuation-zone residents are within a mile.
- Caveat for planners: centers are *meant* to be outside zones. The equity issue is getting there without a car or with limited mobility.

**3:15 Finding 2: income (1 min)**, the surprise
- Lowest-income tracts are *closer* (64.9% vs 52.9% for highest-income) and their 311 tickets close faster (3.0 vs 4.1 hrs).
- But where high vulnerability and low income overlap (101 tracts, ~394k people), only 38.5% are covered.
- High-income tracts file about 2× the flood complaints per capita. That's likely reporting bias (homeowners, basements), so 311 undercounts need in poorer areas.

**4:15 Case studies (1 min)**: click the cards
- Brighton Beach: coastal, low income, ~2.7 mi to a center. Largest gap.
- Far Rockaway–Bayswater: median 7.5 mi. Peninsula, one bridge.
- Melrose (Bronx): inland. Close to a center but almost no green infrastructure or sensors, so the gap is in stormwater resources.

**5:15 Where to add centers (45s)**
- Greedy max-coverage model: 5 new sites (Sheepshead Bay/Manhattan Beach, Gravesend S, Flatlands, Far Rockaway, Howard Beach) raise high-vulnerability coverage from 31% to 51% (+369k people).
- These are search areas. Each needs a real public building outside the surge zone.

**6:00 Limits → hand off (30s)**
- Proximity isn't use or capacity. Distances are straight-line, not transit. 311 reporting bias. NYC has no cloudburst-shelter layer to compare against. Rent burden is pending the ACS pull.
