# GNSS Trust LT — how we verify accuracy

Every number on the dashboard comes from real open data. Each processing step was checked
**independently**: by separate code, an external reference, or an official schema. Re-run the checks with:

```bash
python3 scripts/validate_data.py        # data contracts, ranges, times (runs before every publish)
python3 scripts/verify_map_accuracy.py  # independent recount of the map layers
python3 air/gpsjam.py                   # external comparison with GPSJam (data/validation.json)
```

Status: Saturday 28 Nov 2026, ~13:00 UTC.

## 1. Air layer (ADS-B → hexagons)

| Check | Method | Result |
|---|---|---|
| % degraded aircraft per cell-hour | Independent recount from the raw live log: separate code, point-in-polygon on the exact hexagons drawn on the map | **833 / 833 cell-hours identical** |
| Interference altitude floor + healthy aircraft below it | Same independent recount | **833 / 833 identical** |
| Aircraft positions outside any drawn hexagon | Same | 31 of 21,465 fixes (0.14 %), only at the outer edge of the region |
| Red cells are real aircraft, not artefacts | Manual inspection of the aircraft behind the red cells at 10:00 UTC | 15 different airliners (several European and international carriers) with NACp 0–7 over the Baltic Sea, Gdańsk Bay, Gotland and the Gulf of Riga |
| False positives found and removed | Manual inspection | (a) light aircraft without a certified GNSS source (constant NACp 0); (b) constant low NIC with NACp 10 (installation setting). Rule changed to NACp < 8, and GA aircraft that never report good accuracy are excluded |
| Speeds used by the spoofing check | Distribution of implied speeds from consecutive fixes | Maximum 928 km/h, which matches the aircraft's own reported ground speed (495 kt ≈ 917 km/h) |
| Spoofing flags | Manual inspection of every flagged jump (11) | 10 show an impossible state (stationary at FL340–370, or > 1,000 kt) and are kept. 1 has a normal state on both sides (likely a decoding glitch) and is **not shown**. 3 are not placed on the map because the aircraft's true position is unknown |
| Spoofing flags, 12:00–13:00 UTC re-check | Every flagged jump inspected (9) | All show aircraft "parked" at FL270–FL370 at 8 kt or 64–68 kt on **two recurring fixed false positions**, then jumping back to their real route. One aircraft repeated this 5 times in 20 min. This is the known fixed-point spoofing pattern. Flags are placed on the real route |
| External comparison | GPSJam daily maps (same H3 grid, independent receiver network) vs our live layer, same UTC day, same formula | Runs automatically once GPSJam publishes 28 Nov (after 00:00 UTC) → `data/validation.json` |

## 2. Ground layer (EUREF RINEX → C/N0 per band)

| Check | Method | Result |
|---|---|---|
| Detector catches real drops | Synthetic −10 dB drop and loss of lock injected **in memory only** into real VAIN data | Both detected with the correct verdict |
| Noise floor (false-alarm margin) | Robust SD of C/N0 minus baseline, 14 days | GPS ≈ 0.15 dB, Galileo ≈ 0.7 dB, EGNOS ≈ 0.3 dB. The event threshold is 6 dB |
| The one event (Redzikowo, 23 Nov 11:21–11:27 UTC) | Re-read at native 30-s resolution | GPS L1 47→37, L2 42→28, Galileo E1 47→37 dB-Hz; L5/E5a/E5b −3 dB. Confirmed |
| Same-day air context | GPSJam 23 Nov, cells within 150 km of Redzikowo | 14 of 30 cells red. Air and ground affected on the same day |
| Station positions | Map marker vs RINEX header position | 3–5 m |
| Stations with too little data | Guard | Not published with < 7 days (weak baseline → false events) |
| **GPS-only vs Galileo-only positions** (ground spoofing/integrity check) | Our iono-free single-point positions vs each station's known coordinate, 27 Nov, 13 stations, every 5 min | GPS horizontal 95 %: 2.4–3.1 m. **Galileo 95 %: 1.4–2.0 m, better than GPS at all 12 Galileo stations.** Target was < 10 m |
| Position during the Redzikowo event | 30-s positions 10:51–11:57 UTC on 23 Nov | Usable satellites GPS 11→8, Galileo 7→6. Error stayed < 2.2 m and GPS and Galileo agreed, so there was **no spoofing sign on the ground**, only lost signal |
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

## Known limits (stated on the dashboard)

Live air data starts on 28 Nov 09:28 UTC (history comes from GPSJam daily maps). Only one station is inside Lithuania, and it tracks GPS only. Reference-station antennas are better than consumer receivers. The spoofing flag is a kinematic signature, not cryptographic proof.
