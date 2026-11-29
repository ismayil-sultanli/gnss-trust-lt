# GNSS Trust LT: A Public Decision Layer for Satellite-Positioning Trust Fusing Aircraft Reports, Multi-Frequency Reference Stations and Copernicus Data

**Ismayil Sultanli, David, Rovshan**

Team GNSS Trust LT, 12th CASSINI Hackathon "EU Space for Peace & Resilience", Kaunas, Lithuania

---

## Abstract

Radio-frequency interference regularly degrades Global Navigation Satellite System (GNSS) positioning around the
Baltic Sea, yet users cannot tell where and when positioning is unreliable, who is affected, or which signal still
works. This paper describes GNSS Trust LT, an open prototype that answers these three questions for Lithuania in near
real time. It fuses two independent observation channels:

- position-quality reports (NACp) broadcast by aircraft over ADS-B, aggregated on an H3 hexagonal grid with a
  single-aircraft-robust formula; and
- carrier-to-noise density (C/N0) of each GPS, Galileo and EGNOS signal at 13 EUREF Permanent Network stations,
  compared with a sidereal-day baseline.

Copernicus land-cover, population and elevation data quantify exposure, and a terrain-aware what-if model estimates
the reach of a hypothetical jammer. Over 13–29 November 2026 we observed:

- 1,399 aircraft with their own GNSS position source, of which 19 % reported degraded GNSS at least once;
- a recurring fixed-point position-jump pattern consistent with spoofing;
- one ground event with a clear frequency dependence: GPS L1 −9.6 dB and Galileo E1 −11.3 dB, while Galileo E5a
  (−3.3 dB) and GPS L5 (−2.9 dB) remained usable or only degraded.

In no case did aircraft interference coincide hourly with a ground dip larger than 3 dB within 150 km, which shows
that air-only maps cannot stand in for ground conditions. An independent comparison with the GPSJam daily map gave
moderate agreement (Cohen's κ = 0.45). We report this as is, without tuning thresholds to match. All data are open,
all checks are scripted, and the code is MIT-licensed.

**Index Terms** — GNSS interference, jamming, spoofing, ADS-B, NACp, C/N0, Galileo, EGNOS, Copernicus, resilience,
critical infrastructure.

---

## I. Introduction

GNSS supports aviation, maritime navigation, precision agriculture, logistics, timing and emergency services. Around
the Baltic Sea, GNSS interference has become frequent. Lithuanian authorities have reported hundreds of pilot reports
in early 2026 and identified more than ten source locations in the region [1].

Interference is local, intermittent and frequency-dependent. Its practical consequences differ by receiver: a
single-frequency phone, a dual-frequency survey receiver and certified avionics using EGNOS react differently.

Existing public tools cover only part of the problem:

- **Air-only maps** (e.g. GPSJam [2]) show daily aggregates of aircraft reporting low accuracy.
- **Reference-station networks** and **regulators** monitor signals internally.

None tells an end user, for a given place and moment, *which signal to trust*. This work makes three contributions:

1. A fusion of aircraft position-quality reports with per-signal ground measurements into public verdicts per place
   and per receiver class, published as a live web map, CAP 1.2 alerts and a JSON API.
2. A per-frequency analysis showing that L1-band signals (GPS L1, Galileo E1, EGNOS) can be lost while E5a/L5 survive,
   which turns monitoring into an actionable recommendation.
3. A reproducible validation, including an independent recount, a threshold sweep and an external comparison against
   GPSJam, with the limitations stated explicitly.

## II. Data Sources

**ADS-B.** Aircraft broadcast their position with an accuracy category, NACp, defined in DO-260B. NACp < 8 means a
95 % horizontal accuracy worse than 92.6 m. Data come from the open adsb.lol (ODbL) and adsb.fi APIs:

- four 250-NM circles cover the Baltic region (16.5–28.5° E, 51.5–59.5° N);
- the APIs are polled every 30 s, alternating hosts to respect rate limits.

**Reference stations.** RINEX 3 daily (30 s) and hourly near-real-time files from 13 EUREF Permanent Network
stations [3] in Lithuania, Latvia, Estonia, Poland, Finland and Sweden. Twelve stations track Galileo; nine track E6;
two track the operational EGNOS signals (PRN 123/136).

**Copernicus.** Three products are used:

- ESA WorldCover 2021 at 10 m [4], read at about 80 m;
- GHSL population for the 2025 epoch [5];
- Copernicus DEM GLO-90 [6], averaged to 0.01°.

**History.** GPSJam daily H3 files [2] provide the two weeks before our collection started and serve as an
independent reference.

## III. Methods

### A. Air layer

Records are kept only if all of the following hold:

- they are ADS-B (not MLAT or TIS-B), version ≥ 1, airborne, with a position at most 30 s old;
- the aircraft is not a light aircraft that never reports NACp ≥ 8, which indicates no certified GNSS source.

Positions are binned into H3 resolution-4 cells (about 1,500 km² at this latitude) and into UTC hours. In the live
view the bin is a rolling 60-minute window. With *n* aircraft in a cell and *b* of them degraded at least once, the
interference share is

p = max(0, 100 (b − 1) / n), with n ≥ 3, (1)

following GPSJam [2]. Subtracting one aircraft suppresses single faulty transponders. Classes are green (< 2 %),
yellow (2–10 %) and red (≥ 10 %).

### B. Spoofing indicator

For each aircraft, consecutive fixes are tested for one of two conditions:

- an implied speed above 1,200 km/h over more than 5 km within 300 s; or
- a jump of more than 20 km in under 60 s.

The jump must also exceed the distance explained by the aircraft's own reported ground speed by more than 5 km. At
least one end must be implausible: a ground speed above 700 kt, less than 150 kt above FL150, or NACp < 8. The flag is
placed at the plausible end. Jumps between two plausible states are counted as decoding glitches and not shown.

### C. Ground layer

For each band (GPS L1/L2/L5, Galileo E1/E5a/E5b/E6, EGNOS L1) the C/N0 of the six strongest satellites is averaged
per epoch. The result is compared with the median of the same sidereal time on the other days, which requires at
least seven days of data at 12 h or more each.

Events are detected on 1-min data as a drop of 6 dB-Hz or more lasting at least 3 min (2-min merge gap), or as loss of
lock. A band is *usable* below 3 dB of drop, *degraded* at 3–6 dB and *unreliable* above 6 dB.

As a spoofing cross-check, daily ionosphere-free single-point positions are computed separately from GPS (L1/L2) and
Galileo (E1/E5b I/NAV).

### D. Fusion and verdicts

Air events are connected sets of red cell-hours. Each is matched with stations within 150 km over the same time:

- *clean*: no 1-min event, no 5-min slot more than 3 dB down, and coverage of at least 80 %;
- otherwise *partial* or *affected*.

Place verdicts combine air interference within 40 km with the nearest station able to judge the user's receiver
class (single-frequency L1/E1, multi-band RTK, or aviation GPS L1 + EGNOS). For airports, the elevation of the EGNOS
geostationary satellites is computed from the site (about 25–27° from Lithuania). Low-elevation signals arrive
closest to the horizon, where a ground-based L1 jammer is.

### E. Exposure and terrain-aware what-if model

WorldCover and GHSL are summed per H3 cell, giving people, cropland and built-up area. The what-if model places a
hypothetical jammer of given band set, EIRP and height. It uses:

- free-space path loss, J/S = EIRP − FSPL − S_min, where S_min is the minimum received signal (−128.5 dBm for L1 C/A
  and −127.9 dBm for L5);
- degradation at J/S ≥ 25 dB and loss of lock at J/S ≥ 35 dB, typical for C/A-code receivers [7].

Ground receivers are affected only where the jammer has line of sight over the Copernicus DEM plus a 4/3-Earth
curvature bulge (d₁d₂/2kR). Aircraft use the radio horizon 4.12(√h₁ + √h₂) km.

The model is always labelled as a simulation and never mixed with observed layers.

### F. Live publication

The collector writes each poll to disk. A pusher publishes the newest positions and the rolling per-cell counts to a
single-commit branch, one file per 30-s slot. The browser fetches the newest slot (about 45 s behind) and moves each
aircraft along its own reported track. Hourly layers, fusion, alerts and validation are rebuilt every 10 min, and a
validation gate blocks publishing on any schema error.

## IV. Validation

All checks are scripted and repeatable.

1. **Independent recount.** The air layer was recomputed by separate code using point-in-polygon tests on the drawn
   hexagons: 1,700 of 1,701 cell-hours were identical. The hourly track files matched the air layer in 99.8 % of
   cell-hours, and the live feed matched the raw records for 100 % of aircraft.
2. **Threshold sweep.** Across 194 station-days, every threshold from 4 to 8 dB combined with the 3-min rule finds
   exactly one event. With no other detection, the 95 % upper bound on the false-alarm rate is 3/194 ≈ 0.015 per
   station-day. For the air layer, NACp cuts of < 7, < 8 and < 9 yield 25, 39 and 145 red cell-hours.
3. **External reference.** On the first full overlap day (28 Nov) our layer and GPSJam agreed on 58.7 % of 242 cells;
   for the red class κ = 0.45 [8]. Requiring more aircraft per cell did not raise agreement (κ 0.30–0.47 for minima of
   3–30 aircraft). The difference therefore comes from different receiver networks and our partial coverage that day,
   not from small samples.
4. **Geometry and schema.** Station markers lie 3–5 m from the RINEX header positions and airports 0.10–0.14 km from
   published reference points. All CAP alerts validate against OASIS CAP 1.2 [9].

## V. Results

**Air.** Of 1,399 aircraft with their own GNSS source, 260 (19 %) reported NACp < 8 at least once. The H3 cell
containing Kaunas was red on 13 of 15 days in the GPSJam history. A recurring pattern was observed in which airliners
at FL270–FL370 jumped 100–260 km to fixed points, reported 8 kt there, and returned, up to five times in 20 min. This
is consistent with spoofing; no source is attributed.

**Ground.** One event was detected, at Redzikowo on 23 Nov 2026, 11:20–11:26 UTC (Table I and Fig. 1). The L1-band
signals dropped by 9.6–11.3 dB, z = −47σ (L1) to −91σ (L2) relative to the station’s own noise. GPS L5 and Galileo E5a/E5b dropped by only
2.9–3.3 dB. Station positions showed no sign of spoofing during the event.

![Fig. 1](figs/fig1_redzikowo.jpg)

*Fig. 1. Redzikowo C/N0 change versus the station's normal, 23 Nov 2026: L1/E1 collapse while E5a and L5 stay within 3.3 dB (dashboard view).*

**Table I. Median C/N0 drop, Redzikowo, 23 Nov 11:20–11:26 UTC**

| Signal | Drop (dB-Hz) | Verdict |
|---|---|---|
| GPS L1 | −9.6 | unreliable |
| GPS L2 | −13.5 | unreliable |
| Galileo E1 | −11.3 | unreliable |
| Galileo E5a | −3.3 | degraded |
| Galileo E5b | −3.2 | degraded |
| GPS L5 | −2.9 | usable |

**Air versus ground.** Of the air events with a station within 150 km, 19 had a clean ground reference. No red
air cell-hour coincided with a ground L1/E1 dip of 3 dB or more within 150 km. On the day of the Redzikowo event the
nearest GPSJam cell was red (10.4 %), but similar values occurred on days without a ground event.

**What-if example.** A 10 W L1-only jammer on a 30 m mast near Kaunas has a 72 km free-space loss radius for ground
receivers. Over the Copernicus DEM only 6 % of that disc is in line of sight. The model's advice is to switch to
Galileo E5a or GPS L5.

![Fig. 2](figs/fig2_whatif_dem.jpg)

*Fig. 2. What-if (simulation): red dots mark ground points within the free-space L1 loss radius that the jammer can see over the Copernicus DEM; hexagons show the effect on aircraft at FL350.*

## VI. Discussion

The per-frequency ground result is the most actionable finding: an L1-only interferer leaves dual-frequency receivers
working, and the platform can say so explicitly for each place and receiver class.

The lack of hourly air–ground coincidence is itself informative. Interference that degrades aircraft at altitude
often does not reach ground antennas 150 km away, so air-only maps overstate ground impact, while ground-level jammers
of low power may be visible to neither network. This motivates three further sensors: crowd-sourced phone
measurements, denser national networks (LitPOS) and signal authentication.

## VII. Limitations

- Air coverage has gaps when the collector was offline.
- Free APIs limit polling to about 30 s.
- Stations around Lithuania are sparse, and the Vilnius receiver tracks GPS only.
- EGNOS is measured at only two distant stations.
- The external validation covers one overlap day.
- The what-if model ignores buildings, vegetation and antenna patterns.
- The system detects where GNSS is degraded; it does not locate transmitters.

## VIII. Conclusion and Future Work

GNSS Trust LT shows that open aircraft reports, reference-station signals and Copernicus data can be fused into a
public, near-real-time answer to the question "can I trust GNSS here, and which signal should I use?". Future work
includes:

- Galileo OSNMA navigation-message authentication [10], which requires navigation-bit data not present in public
  RINEX;
- Android raw-measurement crowd sensors;
- a LitPOS partnership;
- MLAT-only airliners as an additional interference indicator;
- extension to maritime AIS.

## References


[1] Euronews, "RRT statement on the rise in GNSS interference incidents in Lithuania," 22 Jul. 2025.

[2] J. Wiseman, "GPSJAM: daily maps of GPS interference," gpsjam.org, accessed Nov. 2026.

[3] C. Bruyninx, J. Legrand, A. Fabian, E. Pottiaux, "GNSS metadata and data validation in the EUREF Permanent Network," *GPS Solutions*, vol. 23, no. 106, 2019.

[4] D. Zanaga *et al.*, "ESA WorldCover 10 m 2021 v200," Zenodo, 2022.

[5] European Commission, Joint Research Centre, "GHS-POP R2023A — GHS population grid multitemporal (1975–2030)," 2023.

[6] European Space Agency, "Copernicus Global Digital Elevation Model (GLO-90)," distributed by OpenTopography / AWS Open Data, 2021.

[7] E. D. Kaplan and C. J. Hegarty, Eds., *Understanding GPS/GNSS: Principles and Applications*, 3rd ed. Norwood, MA: Artech House, 2017.

[8] J. Cohen, "A coefficient of agreement for nominal scales," *Educational and Psychological Measurement*, vol. 20, no. 1, pp. 37–46, 1960.

[9] OASIS, "Common Alerting Protocol Version 1.2," OASIS Standard, 2010.

[10] I. Fernández-Hernández *et al.*, "A navigation message authentication proposal for the Galileo Open Service," *NAVIGATION*, vol. 63, no. 1, pp. 85–102, 2016.
