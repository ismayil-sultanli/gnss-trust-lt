# GNSS Trust LT: project report

**A live decision layer for satellite-positioning trust in Lithuania**

12th CASSINI Hackathon "EU Space for Peace & Resilience", Kaunas, 27–29 Nov 2026 · Challenge #1: Cybersecurity for space-based strategic enablers

Live demo: https://ismayil-sultanli.github.io/gnss-trust-lt/web/ · Code: https://github.com/ismayil-sultanli/gnss-trust-lt (MIT)

Team: Ismayil Sultanli · David (Vizert7) · Rovshan

---

## 1. Summary
Satellite positioning (GNSS) underpins aviation, shipping, farming, logistics, timing and emergency services. Around
the Baltic it is regularly degraded by radio-frequency interference. In early 2026 pilots filed 302 reports in
Lithuania within about two months. Today a pilot, port operator, farmer or drone operator cannot easily answer three
questions:

1. **Where and when can I not trust GNSS right now?**
2. **Who and what is affected?**
3. **Which signal still works?**

**GNSS Trust LT** answers these questions on one public map. It fuses two independent views and adds exposure data:

- **Air view:** live ADS-B position-quality reports from aircraft.
- **Ground view:** EUREF reference stations that measure each GPS and Galileo signal separately.
- **Exposure:** Copernicus land-cover and population data quantify who and what is affected.

For each place and each type of user the product gives a plain verdict, for example *"GPS L1 unreliable, Galileo E5a
usable: switch to a dual-frequency receiver"*. Everything shown is real, open data. The one exception is a clearly
labelled what-if simulation tab.

## 2. The problem

- **Interference is frequent and local.** It moves, it is intermittent, and different frequency bands react differently.
- **Existing tools cover one dimension each.**
    - Air-only maps (gpsjam.org, Flightradar24, commercial providers) show where aircraft lose accuracy. They say nothing about the ground or which signal survives.
    - Reference-station networks and regulators (RRT in Lithuania) monitor internally. Their results are not public or actionable for end users.
- **Users need decisions, not raw data.** "Should I rely on my phone-grade receiver near Kaunas now?" "Is an EGNOS-based approach at risk?"

## 3. Our solution at a glance
| Layer | What it shows | Data |
|---|---|---|
| **Air (live)** | share of aircraft reporting degraded GNSS per ~40 km hexagon, last 60 min, updated about every 30 s | ADS-B (adsb.lol, adsb.fi) |
| **Aircraft** | every received aircraft, coloured by the GNSS accuracy it broadcasts, icon by aircraft kind | same, about 45 s behind |
| **Spoofing** | aircraft whose reported position jumps impossibly (> 1,200 km/h) | same |
| **Ground** | signal strength of GPS L1/L2/L5, Galileo E1/E5a/E5b/E6 and EGNOS L1 at 13 EUREF stations, against each station's normal | EUREF EPN RINEX (hourly) |
| **History** | daily interference map for the past two weeks | GPSJam daily H3 files |
| **Impact** | people, cropland and built-up area under interference | Copernicus: ESA WorldCover 2021, GHSL population 2025 |
| **Decision** | per place and user type (farmer RTK, drone, port, airline), plus an EGNOS card for airports | fusion of all of the above |
| **What-if** | which signals a hypothetical jammer would knock out, where, and what it would expose | physics model plus real exposure (labelled SIMULATION) |
| **Integration** | CAP 1.2 alerts, RSS feed, JSON place API, offline pack | generated from the above |

![Live view](report_img/1_live.jpg)
*Figure 1. Live view: map cells show the last 60 minutes of aircraft reports, aircraft are coloured by their GNSS
state, and the status strip summarises Lithuania.*

## 4. How it works

### 4.1 Air layer (ADS-B)

- **What aircraft report.** Aircraft broadcast their GNSS position with an accuracy category, *NACp*. NACp < 8 means the position is worse than about 93 m (95 %), i.e. the aircraft's GNSS is degraded.
- **Collection.** We poll two open ADS-B networks every 30 s, alternating hosts to respect their rate limits. Four 250-NM circles cover the Baltic region.
- **Filters**, so that we only count aircraft whose GNSS quality is meaningful:
    - ADS-B version ≥ 1, airborne, position less than 30 s old;
    - excluded: MLAT and TIS-B positions, and aircraft that never report good accuracy (no GNSS fitted).
- **Per-cell metric** (H3 resolution 4, about 40 km): GPSJam's formula `100 × (bad − 1) / n`, with n ≥ 3. The "−1" stops a single faulty aircraft from colouring a cell.
    - Green < 2 %, yellow 2–10 %, red ≥ 10 %.
- **Two time views.**
    - LIVE: a rolling 60-minute window, updated with every poll.
    - History: hourly values for every past hour.
- **Altitude floor.** For red cells we report the lowest altitude at which aircraft were degraded, and the lowest at which they were still fine.

### 4.2 Spoofing check

- **Rule.** A spoofing candidate is an aircraft whose consecutive positions imply more than 1,200 km/h over more than 5 km within 5 min, or a jump of more than 20 km in under 60 s.
- **Guards against false alarms:**
    - the jump must exceed what the aircraft's own reported speed explains by more than 5 km;
    - one end of the jump must be implausible (absurd speed for the altitude, or no integrity).
- **Placement.** The flag is placed at the aircraft's real (plausible) position.
- **What we found.** A recurring "parked aircraft" pattern: an airliner at cruise level suddenly reports a fixed point at 8 kt, jumps back, and repeats. This is consistent with spoofing. We never attribute a source.

![Spoofing](report_img/2_spoofing.jpg)
*Figure 2. A possible-spoofing event. Recorded tracks show the impossible jumps as dashed purple segments.*

### 4.3 Ground layer (EUREF reference stations)

- **Stations.** 13 permanent stations around Lithuania (Vilnius, Latvia, Poland, Estonia, Finland, Sweden). We use their daily and hourly RINEX 3 files.
- **Measurement.** For every band we take the mean carrier-to-noise density (C/N0) of the six strongest satellites and compare it with the same sidereal time on other days (the station's own normal).
- **Event detection** on 1-min data: a drop of ≥ 6 dB-Hz for at least 3 min, or loss of lock.
- **Band verdict:** usable < 3 dB drop, degraded 3–6 dB, unreliable > 6 dB.
- **Why this matters.** Ground stations tell **which signal** still works, which aircraft data cannot. A per-band verdict lets a user switch, for example from L1 to E5a/L5.
- **Spoofing cross-check.** Each day we compute GPS-only and Galileo-only positions at every station.

![Ground event](report_img/3_ground.jpg)
*Figure 3. Redzikowo, 23 Nov 11:20–11:26 UTC.*

- **L1 band:** GPS L1 dropped 9.6 dB and Galileo E1 11.3 dB (unreliable).
- **Lower bands:** GPS L5 dropped only 2.9 dB (usable); Galileo E5a 3.3 dB and E5b 3.2 dB (degraded).

The L1 band was hit hardest. The advice for users is to use dual-frequency (E5a/L5) receivers.

### 4.4 Fusion and verdicts

- **Air events** are groups of red cell-hours that touch each other.
- **Matching.** Each air event is matched to ground stations within 150 km at the same time:
    - "both" when the station also shows an event;
    - "clean" when no 1-min event occurred, no 5-min slot was more than 3 dB down, and coverage was at least 80 %;
    - otherwise "partial" or "affected".
- **History context.** Each event also shows how often the area was red in the previous two weeks (GPSJam).
- **Place verdicts** combine nearby air interference (40 km), the nearest station that can judge the user's receiver type, and Copernicus exposure.

### 4.5 Copernicus impact

- **Sources.** ESA WorldCover 2021 (10 m land cover, from Sentinel-1/2) and GHSL GHS-POP 2025 population (JRC / Copernicus EMS).
- **Per-cell totals.** Both are summed per H3 cell: population, cropland, built-up area and forest.
- **Use.** The panel shows how many people and hectares of farmland lie under interference in the selected hour. The same numbers feed the what-if simulation.

### 4.6 EGNOS for aviation

- **Why EGNOS is exposed.** EGNOS, the EU's satellite-based augmentation system, transmits on L1 from geostationary satellites. From Lithuania they appear low in the sky: PRN 123 at about 27° elevation (south), PRN 136 at about 25° (south-west).
- **What we measure.** EGNOS L1 signal strength at the two stations that track it.
- **Airport card.** At every airport we show the measured EGNOS status, the satellites' elevation and azimuth from that airport, and a verdict. If L1 interference is seen nearby, EGNOS-based guidance is at risk and a conventional approach should be kept available.

![Place and EGNOS](report_img/4_place_egnos.jpg)
*Figure 4. Place check for Kaunas International Airport: place verdict, device verdicts, Copernicus exposure and the EGNOS aviation card.*

### 4.7 What-if jammer simulation (clearly labelled)

- **Use.** The user places a hypothetical jammer and chooses its type (L1-only or multi-band), power, height and the aircraft level.
- **Model:**
    - free-space path loss and a 4/3-Earth radio horizon;
    - minimum received signal powers from the GPS and Galileo interface specifications;
    - degraded at J/S ≥ 25 dB and loss of lock at J/S ≥ 35 dB (typical values);
    - aircraft antenna gain toward the ground −10 dB.
- **Output:**
    - loss and degradation radii per signal, for ground users and for aircraft;
    - affected map cells;
    - real Copernicus exposure inside the radius, key sites, and which of our stations would detect it.
- **Advice.**
    - An L1-only jammer: "switch to Galileo E5a / GPS L5".
    - A multi-band jammer: "no GNSS signal is safe; use non-GNSS backup".
- **Labelling.** A striped SIMULATION banner, a dashed map border and the tab name keep it separate from observed data.

![What-if](report_img/5_whatif.jpg)
*Figure 5. What-if: a 20 W multi-band jammer on a 30 m mast near Kaunas. Every band is lost within about 28 km; airliners at FL350 are degraded up to about 100 km.*

### 4.8 Time and history

- **Time slider.** It covers two weeks. Moving it to a past hour replays the aircraft recorded in that hour, with their GNSS colours.
- **Gaps.** For hours when our collector was offline, GPSJam's daily value is shown with a dashed outline.
- **"● Live"** returns to the present.

![History](report_img/6_history.jpg)
*Figure 6. 28 Nov 10:00 UTC: recorded aircraft replayed. Degraded (red) aircraft sit inside red cells; two jump-flagged aircraft are purple.*

### 4.9 Resilience by design (RRT's five rules)

1. **Assume positioning can lie.** Spoofing checks in the air; GPS vs Galileo position comparison on the ground.
2. **Assume the network is down.** Offline PWA and a downloadable offline pack.
3. **Use more than one EU space signal.** Galileo E1/E5a/E5b/E6, EGNOS and Copernicus.
4. **Fail safe, loudly.** Every missing or stale dataset is shown with a visible warning; gaps are greyed out.
5. **Prove it on Lithuanian conditions.** Lithuanian and Baltic stations, airspace, airports, Klaipėda port and farmland.

## 5. Verification (how we know it is right)
All checks are scripted and repeatable (`scripts/validate_data.py`, `scripts/verify_map_accuracy.py`,
`scripts/threshold_sweep.py`, `air/gpsjam.py`). Results are in `docs/VERIFICATION.md`.

| Check | Result |
|---|---|
| Data contracts (schemas, ranges, freshness) | 0 errors |
| Air layer recomputed independently (point-in-polygon on map geometry) | 1,700 of 1,701 cell-hours identical |
| Altitude floor recomputed | 1,701 of 1,701 identical |
| Hourly aircraft track files vs air layer | 99.8 % identical |
| Live feed vs raw recorded positions | 100 % identical |
| Station positions on the map vs reference | 3–5 m |
| Airport positions vs published reference points | 0.10–0.14 km |
| Ground detector false alarms (6 dB / 3 min, 194 station-days) | none observed besides Redzikowo; 95 % upper bound ≤ 0.015 per station-day |
| Redzikowo event significance | GPS L1 about −47σ of the station's noise |
| CAP alerts vs OASIS CAP 1.2 schema | all valid |
| **Independent check vs GPSJam (28 Nov, 242 cells)** | **Cohen's κ = 0.45 (moderate)**, 58.7 % class agreement |

- **Why the GPSJam agreement is only moderate.** GPSJam uses different receiver networks and a full day of data, while our collection was partial that day.
- **Sample size is not the cause.** Requiring more aircraft per cell does not raise agreement.
- **No tuning.** We do not tune our thresholds to match GPSJam, so the check stays independent.

## 6. Key results (real data, 13–29 Nov 2026)

- **Air.** 1,399 aircraft with own-GNSS ADS-B were observed; **260 (19 %)** reported degraded GNSS at least once.
- **Air vs ground.** **19** air interference events had a clean ground station within 150 km. Air and ground often disagree, which is why both views are needed.
- **Recurring hot spots.** The Kaunas area was red on **13 of 15 days** (GPSJam history). The Klaipėda cell was red on 5 of 13 days with data.
- **Ground.** One clear event: **Redzikowo, 23 Nov**, a band-dependent drop, with L1/E1 unreliable and L5/E5a/E5b still usable or only degraded. Lithuanian stations stayed clean in the period.
- **Spoofing.** A recurring parked-aircraft jump pattern over the southern Baltic and northern Poland.
- **Not seen yet.** No incident has been observed by aircraft and ground stations at the same time. We say so openly.

## 7. Innovation vs the market
| | gpsjam / Flightradar24 | Station research maps | Authorities (internal) | **GNSS Trust LT** |
|---|---|---|---|---|
| Air interference | ✓ (daily / live) | – | ✓ | ✓ live, 30 s |
| Ground, per signal | – | ✓ (research) | ✓ | ✓ public |
| "Which signal works" verdict | – | – | internal | ✓ |
| Impact (Copernicus) | – | – | – | ✓ |
| Per-user verdict (farmer, drone, port, airline) | – | – | – | ✓ |
| EGNOS aviation risk | – | – | – | ✓ |
| What-if jammer planning | – | – | – | ✓ |
| Alerts / API / offline | – | – | internal | ✓ |

## 8. Business model

- **B2G.** Resilience dashboards and alerts for the national regulator (RRT), civil protection and transport authorities, with national data partnerships (LitPOS reference network).
- **B2B API and alerts.** Airports and air navigation, Klaipėda port and shipping, agricultural machinery (RTK), drone operators, insurers and logistics.
- **Free public tier.** Place check for citizens and small operators.
- **Data.** Commercial tiers will use licensed ADS-B feeds. adsb.fi (non-commercial) and GPSJam are used for this prototype only.

## 9. Roadmap

1. **Galileo OSNMA** authentication checks (spoofing detection with signal authentication).
2. **Android phones as crowd sensors** (raw GNSS measurements) to cover local, low-power jammers that neither aircraft nor stations see.
3. **LitPOS / RRT data partnership** for dense Lithuanian ground coverage.
4. **Baltic rollout and maritime integration** (AIS, port operations).
5. **MLAT-only airliners as an extra interference indicator.**

## 10. Limitations (stated openly)

- **Collection gaps.** Air coverage has gaps when our collector was offline (shown in grey). The free ADS-B APIs limit polling to about 30 s.
- **Ground density and latency.** Ground stations are sparse around Lithuania. Vilnius tracks GPS only; EGNOS is measured at only two distant stations. EUREF hourly data arrive 1–2 h late.
- **Validation depth.** The GPSJam validation covers one overlap day so far (κ 0.45).
- **Simulation.** The what-if model ignores terrain and buildings. It is an order-of-magnitude planning view.
- **Detection, not location.** We detect where GNSS is degraded; we do not locate transmitters.

## 11. Data sources and licences

- **ADS-B:** adsb.lol (ODbL) and adsb.fi open data (non-commercial).
- **GPSJam daily maps:** gpsjam.org, John Wiseman.
- **EUREF Permanent Network:** RINEX data via BKG.
- **Land cover:** © ESA WorldCover project 2021 / Contains modified Copernicus Sentinel data (2021) processed by ESA WorldCover consortium (CC BY 4.0).
- **Population:** GHSL GHS-POP 2025 (JRC / Copernicus EMS).
- **Map data:** © OpenStreetMap contributors (ODbL).
- **Code:** MIT licence; written during the hackathon weekend.
