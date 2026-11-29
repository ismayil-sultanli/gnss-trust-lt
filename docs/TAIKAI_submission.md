# TAIKAI submission text — GNSS Trust LT (draft, copy into the TAIKAI template)

> Refresh every number from `pitch/numbers.md` on Sunday morning before pasting.

**Project name:** GNSS Trust LT
**Challenge:** #1 Cybersecurity for space-based strategic enablers
**Location:** Kaunas, Lithuania
**Live demo:** https://ismayil-sultanli.github.io/gnss-trust-lt/web/
**Code:** https://github.com/ismayil-sultanli/gnss-trust-lt
**Video:** <unlisted link — add>
**Pitch deck:** `pitch/GNSS_Trust_LT_Pitch.pdf` · **Paper:** `pitch/GNSS_Trust_LT_Paper.pdf` · **Report:** `pitch/GNSS_Trust_LT_Project_Report.pdf`

## One-liner
A live, public decision layer that shows where and when satellite positioning can't be trusted around Lithuania, in the air and on the ground, who is affected, and which signal still works.

## Problem
GNSS interference in the region is now routine. Pilots filed 302 interference reports over Lithuania between January and early March 2026 (RRT / Oro navigacija via LRT). The same signals steer tractors, drones, port cranes and survey equipment. Popular public maps are built from aircraft data only (mostly daily aggregates) and give ground users no answer to the practical question: *can I rely on GNSS here and now, and on which signal?*

## Solution
GNSS Trust LT fuses three open, real data streams into one verdict per place and hour:
1. **Air:** live ADS-B position-quality reports (NACp/NIC) from aircraft over the Baltic region, aggregated into hexagons about 40 km across every hour. It also includes a kinematic spoofing check (impossible position jumps).
2. **Ground:** RINEX observations from EUREF reference stations around Lithuania. For each **Galileo (E1, E5a, E5b, E6)** and GPS (L1, L2, L5) band, we measure the drop in signal strength against the station's own sidereal-day baseline and derive per-signal verdicts such as "GPS L1 unreliable; GPS L5 usable; Galileo E5a degraded but tracked". The dashboard also translates them per receiver type (single-frequency phone/drone, dual-frequency, RTK, aviation).
3. **Impact:** **Copernicus** land cover (ESA WorldCover, Sentinel-1/2) and GHSL population show how many people and how much cropland lie under an affected area.

4. **Live layer:** map cells show the last 60 minutes of aircraft reports, updated about every 30 s. Every received aircraft is drawn about 45 s behind real time, coloured by the GNSS accuracy it broadcasts.
5. **EGNOS for aviation:** at airports, a card shows EGNOS L1 signal status, the EGNOS satellites' elevation from the site (about 25–27°) and an L1-interference risk verdict for EGNOS-based approaches.
6. **What-if planner (clearly labelled simulation):** a hypothetical jammer is evaluated with free-space path loss and **Copernicus DEM** terrain line of sight. The planner reports which signals fail, where, the real Copernicus exposure, and which stations would see it.

Users can search a place (e.g. "Klaipėda") and get a verdict card. They can replay 14 days (ground hourly, air as GPSJam daily maps; our hourly air layer since 28 Nov), and they can download an offline pack for field work. The dashboard keeps working without a network (service worker cache) and states loudly how fresh each layer is.

## Use of EU space assets
- **Galileo:** multi-frequency signal comparison (E1/E5a/E5b/E6 vs GPS) per reference station shows which signal survives interference. Galileo OSNMA authentication is the next step for spoofing confirmation.
- **Copernicus:** Sentinel-1/2-based ESA WorldCover land cover and the JRC/Copernicus EMS GHSL population grid quantify the exposure under every affected cell. The **Copernicus DEM GLO-90** drives the terrain line-of-sight model in the What-if planner.
- **EGNOS:** L1 signal monitored at 2 stations, plus an airport risk card (EGNOS shares the L1 band and is seen low on the horizon from Lithuania).
- **EUREF** reference network data (European GNSS infrastructure) provides independent ground truth.

## Evidence from real data (this weekend)
- Redzikowo (Baltic coast), 23 Nov 2026, 11:20–11:26 UTC: GPS L1 −9.6 dB-Hz and Galileo E1 −11.3 dB-Hz, while Galileo E5a dropped only about −3 dB-Hz and stayed tracked.
- 260 of 1,399 aircraft (19 %) seen over the Baltic reported degraded GNSS at least once (live collection since 28 Nov 09:28 UTC, with gaps when the collector was offline). 19 air events had a clean ground reference station within 150 km (4 more had no station nearby, 4 had ground data not yet published).
- Independent check vs GPSJam on 28 Nov (first full overlap day): Cohen's κ = 0.45 (moderate agreement), 242 cells.
- A recurring "parked aircraft" pattern over the southern Baltic / northern Poland: an airliner at FL270 reported at a fixed point at 8 kt, jumping 106–262 km within a minute, five times in 20 minutes. This is consistent with spoofing (a kinematic signature, not proof).
- Stations in and next to Lithuania showed no ground event ≥ 6 dB in 14 days. No incident has yet been observed by air and ground at the same time: no red air cell-hour coincided with a ground L1/E1 dip ≥ 3 dB within 150 km. Air-only maps therefore overstate ground impact, which is why we fuse both. We say this openly.

## RRT design rules
Positioning can lie (spoofing check) · Network can be down (offline cache + offline pack) · More than one EU signal (Galileo vs GPS per band) · Fail loudly (freshness, "no data" states, validation before publishing) · Lithuanian conditions (Lithuanian airspace, stations, places).

## Innovation vs. market
Air-only maps exist (gpsjam, Flightradar24, Spire), research maps from reference stations exist, and authorities monitor internally. We know of no public, Lithuania-focused service that **fuses air and ground**, gives a **per-signal verdict**, and quantifies **impact with Copernicus**, all without new hardware.

## Business model
- **B2G:** resilience dashboards and alerts for regulators and civil protection (e.g. RRT), with national data partnerships (LitPOS).
- **B2B:** API and alerts for airports, the Klaipėda port, ag-machinery and drone operators, and insurers.
- **Free public tier:** place check for citizens and small operators.
- **Data licences:** commercial tiers will use licensed ADS-B feeds; adsb.fi (non-commercial) and GPSJam are used for this prototype only.

## Roadmap
Galileo OSNMA authentication · Android phones as crowd sensors (raw GNSS measurements) · LitPOS/RRT data partnership · Baltic rollout · integration with maritime trust tools (e.g. TRUST-TRACK).

## Team
Ismayil Sultanli (data pipeline, product) · David (Vizert7) · Rovshan — fill in roles.
