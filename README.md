# Flight route observations

[Daily job](https://github.com/cargomapper/flight-route-observations/actions/workflows/observe.yml) · [Results](https://github.com/cargomapper/flight-route-observations/releases/tag/rolling)

Historical research only. Aircraft type does not establish cargo configuration, operator, payload, flight permissions or future route suitability. Never use these tracks for navigation or dispatch.

## Planning a shipment?

[CargoMapper’s airport and route guides](https://cargo-mapper.com/freight-tools?utm_source=github&utm_medium=referral&utm_campaign=route_guides) cover cargo handover and questions to ask an operator. You can also [compare freighter weights](https://cargo-mapper.com/compare-freighters?utm_source=github&utm_medium=referral&utm_campaign=freighters) and [calculate chargeable weight](https://cargo-mapper.com/air-freight-chargeable-weight-calculator?utm_source=github&utm_medium=referral&utm_campaign=weight). These free tools run separately from the historical data here. This repository does not change commercial quotes.

[Public website checks](https://github.com/cargomapper/flight-route-observations/actions/workflows/site-health.yml) run independently of flight data collection.

## Data

Derived from [adsb.lol daily archives](https://www.adsb.lol/docs/open-data/historical) under [Open Database License 1.0](https://opendatacommons.org/licenses/odbl/1-0/). The derived databases are available under the same license. Airport coordinates come from [OurAirports](https://ourairports.com/data/) public domain data.

The workflow runs at 06:17 UTC. It collects the last two completed UTC days if missing and checks up to seven days of observations. Dated releases hold daily records. The rolling release includes status.json and routes.json.gz. Check the newest day before using results. A failed job may leave an older report online.

Each key combines the departure IATA code, arrival IATA code and ICAO aircraft type in that order. Distances are nautical miles. Time is measured between observed ground positions bracketing the airborne segment and includes uncertainty at both ends. It does not measure gate-to-gate time. The example is a simplified sequence of observed latitude and longitude pairs from a single flight. Its distance can differ from the group median.

## Selection

The processor looks for ground detections near both airports and rejects interruptions, implausible speeds, excessive detours and gaps over five minutes. New daily files also check the previous UTC archive for departures still airborne at midnight. A join requires matching aircraft identifiers and type, a continuous timeline and the usual full-track checks. Overnight observations count on the arrival day. Older daily files are unchanged. Sparse surface coverage or long tracking gaps can still prevent detection.

The job summary prioritizes international routes using OurAirports country codes and reports observed distances and durations separately by direction and aircraft type. The large-aircraft watchlist also shows up to 12 unqualified pairs per type for monitoring only. No watchlist track is promoted to the rolling route file. It requires three or more observations on at least two days within 7% of median distance and 20% of median time. Similar distances can still follow different paths. Review the geometry before reuse.

## Testing

Run `python3 -m unittest -v` offline. Running `python3 observe.py` downloads several GB per missing day and writes the local reports. No customer data or credentials are required.

## Atlantic evidence

[Daily run](https://github.com/cargomapper/flight-route-observations/actions/workflows/atlantic.yml) • [Download review layers](https://github.com/cargomapper/flight-route-observations/releases/tag/atlantic)

The independent job checks long international sectors in both directions between the Americas and Europe, Africa or western Asia. It uses OurAirports continent codes, endpoint longitude limits and a minimum direct distance of 1,800 NM. These are geographic filters. The tracks do not prove a specific oceanic clearance, operator, cargo configuration, route approval or nonstop operation.

The initial pass checks two UTC arrival days and reads one extra day for overnight flights. Subsequent runs retain up to 30 days. Incomplete reception may hide intermediate landings. Airport proximity can be inferred from low-altitude positions and is labelled separately. The detector splits stale positions or reporting gaps over five minutes, rejects long gaps outside cruise or over six hours and avoids joining across explicit leg changes.

- atlantic-days.json.gz contains daily samples grouped by ordered airport pair and ICAO type. Coordinates are latitude then longitude.
- atlantic.json.gz is a review list. Only repeated ground-to-ground observations with no flagged gaps contribute to medians. Three consistent tracks on two days are required. Minutes are elapsed observations, not gate times. Segment lengths exclude gaps.
- atlantic.geojson contains a single example per combination as separate LineStrings within each MultiLineString, longitude first. Do not connect separate segments or infer distances across them. A qualified example is still historical research only.

Data from adsb.lol under ODbL 1.0 and public-domain OurAirports. No writes to fares, flight plans or commercial airport availability.

### Airport confidence and timing

Only observations with ground positions at both airports can enter the Atlantic map or summary. Low-level inferred endpoints are quarantined in the raw daily file for investigation. The separate elapsed_minutes field is the median interval between ground detections for at least three examples on two days within 10% of the group median. This may include a hidden stop. It does not show flown distance, airborne time or block time. Never use it to automatically calculate payload, fuel or fares.

## East Asia departures and estimated connections

[East Asia data](https://github.com/cargomapper/flight-route-observations/releases/tag/asia) • [Atlantic data](https://github.com/cargomapper/flight-route-observations/releases/tag/atlantic)

The East Asia job runs at 08:17 UTC. It collects outbound legs from HKG, PVG, TSN and SZX to airports coded EU by continent or US by country in OurAirports. Anchorage counts as a US arrival. A detected landing ends the leg. There is no assumption of onward service. Empty results mean no qualifying observations, not that no service exists. The first run uses two UTC arrival days and a lead-in day. Up to 30 days are retained.

In asia.geojson and atlantic-estimates.geojson, filter on kind. Each ordered airport pair and aircraft type has one observed example and, where needed, a separate estimated great circle feature connecting successive observed segments. Points are longitude first. The Pacific date line is split for display. Show observed lines in teal and estimated lines dashed in amber. Both features share metadata. Count once per key and do not add their totals together. observed_nm is measured from the recorded portions, estimated_gap_nm is the sum of shortest arcs across gaps and example_total_nm combines those two components. These estimates can miss detours and stops. They never qualify a sample as complete, feed measured medians or change prices. The original Atlantic file still omits gaps.

Daily files contain observations only. Coordinates there are latitude first. Source and licence match the Atlantic evidence. Ground matches are required. No links are inferred before the first or after the last recorded position. A missing aircraft signal cannot establish actual routing, aircraft configuration or availability.
