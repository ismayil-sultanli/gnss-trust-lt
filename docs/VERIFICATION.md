# GNSS Trust LT — how we verify accuracy

Every number on the dashboard comes from real open data. Each processing step was checked
**independently**: by separate code, an external reference, or an official schema. Re-run the checks with:

```bash
python3 scripts/validate_data.py        # data contracts, ranges, times (runs before every publish)
python3 scripts/verify_map_accuracy.py  # independent recount of the map layers
python3 air/gpsjam.py                   # external comparison with GPSJam (data/validation.json)
```

Status: Saturday 28 Nov 2026, ~13:30 UTC — after an independent 4-agent audit (QA, jury, UX, statistics); its findings were fixed as listed in §5.

## 1. Air layer (ADS-B → hexagons)

| Check | Method | Result |
|---|---|---|
| % degraded aircraft per cell-hour (GPSJam formula 100·(bad−1)/n) | Independent recount from the raw live log: separate code, point-in-polygon on the exact hexagons drawn on the map | **981 / 982 identical** (the 1 difference is in the hour still being collected) |
| Interference altitude floor + healthy aircraft below it | Same independent recount | identical for all completed hours |
| Aircraft positions outside any drawn hexagon | Same | 31 of 21,465 fixes (0.14 %), only at the outer edge of the region |
| Red cells are real aircraft, not artefacts | Manual inspection of the aircraft behind the red cells at 10:00 UTC | 15 different airliners (several European and international carriers) with NACp 0–7 over the Baltic Sea, Gdańsk Bay, Gotland and the Gulf of Riga |
| False positives found and removed | Manual inspection | (a) light aircraft without a certified GNSS source (constant NACp 0); (b) constant low NIC with NACp 10 (installation setting). Rule changed to NACp < 8, and GA aircraft that never report good accuracy are excluded |
| Speeds used by the spoofing check | Distribution of implied speeds from consecutive fixes | Maximum 928 km/h, which matches the aircraft's own reported ground speed (495 kt ≈ 917 km/h) |
| Spoofing flags | Manual inspection of every flagged jump | Shown only when one end is impossible (parked at FL270–FL370 at 8–68 kt, or > 700 kt) **and** the gap is ≤ 5 min. Normal-looking jumps (decoding glitches), long-gap jumps (out of coverage) and unknown true positions are counted, not shown. Example (raw log, 28 Nov 12:29–12:49 UTC): one airliner at FL270 jumped 106–262 km within 58–62 s to a fixed point reported at 8 kt, five times |
| Spoofing flags, 12:00–13:00 UTC re-check | Every flagged jump inspected (9) | All show aircraft "parked" at FL270–FL370 at 8 kt or 64–68 kt on **two recurring fixed false positions**, then jumping back to their real route. One aircraft repeated this 5 times in 20 min. This is the known fixed-point spoofing pattern. Flags are placed on the real route |
| External comparison | GPSJam daily maps (same H3 grid, independent receiver network) vs our live layer, same UTC day, same formula | Runs automatically once GPSJam publishes 28 Nov (after 00:00 UTC) → `data/validation.json` |

## 2. Ground layer (EUREF RINEX → C/N0 per band)

| Check | Method | Result |
|---|---|---|
| Detector catches real drops | Synthetic −10 dB drop and loss of lock injected **in memory only** into real VAIN data | Both detected with the correct verdict |
| Noise floor (false-alarm margin) | Robust SD of C/N0 minus baseline, 14 days | GPS ≈ 0.15 dB, Galileo ≈ 0.7 dB, EGNOS ≈ 0.3 dB. The event threshold is 6 dB |
| The one event (Redzikowo, 23 Nov 11:20–11:26 UTC, times converted from GPS time to UTC) | Re-read at native 30-s resolution, and re-derived by an independent parser in the audit | Median drops: GPS L1 −9.6, L2 −13.5, Galileo E1 −11.3 dB-Hz vs GPS L5 −2.9, Galileo E5a −3.3, E5b −3.2. The audit's parser gave the same within 0.1 dB |
| Same-day air context | GPSJam 23 Nov, cells within 150 km of Redzikowo | 14 red cells. Other days have 6–16, so the area has recurring interference: **context, not proof** |
| Station positions | Map marker vs RINEX header position | 3–5 m |
| Stations with too little data | Guard | Not published with < 7 days (weak baseline → false events) |
| **GPS-only vs Galileo-only positions** (ground spoofing/integrity check) | Our iono-free single-point positions, 13 station-days, every 5 min. Frame-independent scatter around the mean, plus GPS–Galileo disagreement | 95 % scatter: GPS 2.0–2.9 m, **Galileo 0.8–1.4 m (tighter at 13/13)**. Disagreement ≤ 3.1 m (95 %). Mean offset from the station marker ≈ 1 m in the same direction for both systems: an ETRS89 vs ITRF frame difference, not an error. GPS uses C1C (no P1–C1 bias correction), so GPS is slightly disadvantaged |
| Position during the Redzikowo event | 30-s positions 10:51–11:57 UTC on 23 Nov | Usable satellites GPS 11→8, Galileo 7→6. Error stayed ≤ 2.4 m and GPS and Galileo agreed, so there was **no spoofing sign on the ground**, only lost signal |
| EGNOS channel | Only operational EGNOS PRN 123/136. C/N0 range and noise | 38–42 dB-Hz, SD 0.3 dB, no drop > 1.7 dB in 14 days (Virolahti, Visby) |

## 3. Verdicts, impact, places

| Check | Method | Result |
|---|---|---|
| Device-class verdicts | Unit tests (9 cases incl. the real Redzikowo event) | 9 / 9 pass |
| Place API vs dashboard card | 10 places compared value by value (browser vs Python) | 10 / 10 identical |
| CAP alerts | Validated against the official OASIS `CAP-v1.2.xsd` | 23 / 23 valid |
| Footprint area | Spherical polygon area vs sum of H3 cell areas | max difference 0.01 % |
| Airports (OSM) | vs published aerodrome reference points | 0.10–0.14 km |
| Population (GHSL) | Cell containing central Vilnius | 580,000 (Vilnius city ≈ 590,000) |
| Lithuanian UI | Key parity test (47 keys in EN and LT, placeholders identical, every key used in HTML/JS defined) | pass. **Translations were written by the AI assistant: ask a native speaker to proofread before the pitch** |
| Land cover resolution | WorldCover overview level vs built-up share | 1:32 under-counted built-up area by 22 %, so 1:8 (~80 m) is used |

## 4. Publishing safety

- `scripts/validate_data.py` runs before every publish. If any check fails, nothing is published and the last good data is restored.
- Watchdog restarts the ADS-B collector if it stops. Every step logs what worked and what failed.
- Example of the safety net working: a code change crashed the ground processing for a short time. The loop published nothing, so the live site kept the last good data.

## 4b. Why these thresholds? (`scripts/threshold_sweep.py` → `data/sweep.json`)

Ground, 194 station-days (UTC days with ≥ 12 h of data), any band, detections:

| min. duration | 3 dB | 4 dB | 5 dB | 6 dB | 8 dB |
|---|---|---|---|---|---|
| 1 min | 74 | 21 | 17 | 12 | 3 |
| **3 min** | 6 | **1** | **1** | **1** | **1** |
| 5 min | 5 | 1 | 1 | 1 | 1 |

- With the 3-minute rule, every threshold from 4 to 8 dB finds the same single event (Redzikowo), so the result does not hinge on the exact threshold. With only one detection this is weak evidence of a plateau, not proof.
- The 12 one-minute detections at 6 dB were not inspected one by one: they may be noise or real short bursts, and the 3-minute rule would miss short bursts.
- No other 3-minute detection in 194 station-days. If Redzikowo is a true event and station-days are independent, the 95 % upper bound on the false-alarm rate (rule of three) is 3/194 ≈ 0.015 per station-day.
- Redzikowo in noise units (robust σ of each band): GPS L1 −47σ, L2 −91σ, Galileo E1 −18σ, GPS L5 −18σ, Galileo E5a −4.6σ, E5b −4.5σ.

Air (grid cells only): red cell-hours if "degraded" meant NACp < 7: 25; **NACp < 8: 39**; NACp < 9: 145. NACp 8 is common on normal aircraft, so < 9 would flag ordinary traffic.

## 5. Audit fixes (28 Nov afternoon)

| Finding | Fix |
|---|---|
| 71 of 100 red cell-hours came from one degraded aircraft | Live layer uses the GPSJam formula 100·(bad−1)/n → 31 red cell-hours, each with ≥ 2 degraded aircraft |
| adsb.lol rate-limited 4 requests/min (HTTP 429) | 2 requests/min, exponential back-off, adsb.fi open-data fallback |
| "Ground clean" used hourly means (a 6-min burst disappears) | Clean only with no 1-min event, no 5-min slot > 3 dB down, ≥ 80 % coverage |
| Place card ignored GPSJam history; over-confident green | GPSJam fallback; "probably OK — thin evidence" state |
| Offline pack counted a daily GPSJam value as 24 hours | Live hours only |
| Position error included a ~1 m frame offset | Frame-independent scatter and GPS–Galileo disagreement |
| Ground times were GPS time labelled UTC (18 s) | Converted to UTC |
| Spoof "speed" across a 14-min gap | Speed rule only across ≤ 5 min |
| GPSJam 23 Nov presented as corroboration | Presented as context with the 15-day range |

## 6. Audit round 2 (28 Nov evening): three independent agents (QA, claims red team, live UX)

| Finding | Fix |
|---|---|
| Fusion recomputed degraded aircraft as bad−1 → false "single aircraft" labels on 8 of 14 air events | uses the real `bad` count; 0 false labels |
| Jammed aircraft flagged as spoofing from cross-network timestamp jitter (16.6 km in 49 s at 493 kt) | jump must exceed the aircraft's own reported speed by > 5 km; each response's arrival time is used |
| adsb.lol kept receiving requests while rate-limited | 10-minute circuit breaker per host after HTTP 429 |
| Day counts inflated by the GPS→UTC shift (208 → 194 station-days) | only UTC days with ≥ 12 h of data count |
| Sweep air counts included cells outside the grid | grid cells only (NACp < 9: 228 → 145) |
| Claims ahead of the data (spoofing "over Lithuania", "Galileo better", "no spoofing on the ground", "ground users less exposed") | reworded to what the data shows: band effect not constellation, one day per station, mixed altitude evidence |
| CAP times "+00:00" | "-00:00" as CAP 1.2 requires; 28/28 valid against the XSD |
| Tour captions contradicted panels; KPIs and status strip used different scopes; half-English LT mode | captions corrected, "Baltic" vs "Lithuania" labelled, 87 EN/LT keys (parity tested) |
| `.git` pointer on the iCloud Desktop evicted while the Mac slept | excluded from iCloud sync |

Re-checks after the fixes: independent air recount 1070/1071 identical (1 diff in the hour still being collected), altitude floor 1071/1071, CAP 28/28 valid, device tests 9/9, data validation 0 errors.

## Known limits (stated on the dashboard)

Live air data starts on 28 Nov 09:28 UTC (history comes from GPSJam daily maps). Only one station is inside Lithuania, and it tracks GPS only. Reference-station antennas are better than consumer receivers. The spoofing flag is a kinematic signature, not cryptographic proof.

## 7. Independent check vs GPSJam — 28 Nov 2026 (first full overlap day)
Same UTC day, same H3 res-4 cells (≥ 3 aircraft in both datasets), GPSJam formula, classes green/yellow/red.
242 cells compared · class agreement 58.7 % · red/not-red: TP 27, FP 23, FN 19, TN 173 ·
precision 54.0 %, recall 58.7 %, F1 0.56 · **Cohen's κ = 0.45 (moderate agreement)**.
Caveats: our collection covers only part of the day (Mac slept ~14–19 UTC) from 2 of 4 poll circles per poll and a
different receiver network (adsb.lol vs ADS-B Exchange/airplanes.live). We report this as is; it is not a perfect match.
Sensitivity (28 Nov): requiring more aircraft per cell in both datasets does not raise agreement —
min 3: κ 0.45 (242 cells) · min 5: 0.47 (216) · min 10: 0.40 (146) · min 20: 0.30 (60) · min 30: 0.46 (18).
So the disagreement is not small-sample noise; it comes from different receiver networks and our partial-day coverage.
We did not tune our thresholds to GPSJam (that would make the check meaningless). A second overlap day (29 Nov, full
collection at 30 s) becomes available after 00:00 UTC on 30 Nov.
