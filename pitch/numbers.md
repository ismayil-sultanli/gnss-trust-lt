# GNSS Trust LT — pitch numbers (generated 2026-11-28 11:40 UTC)

All numbers come from the files in `data/` (and the raw live ADS-B log). Re-run `python3 pitch/pitch_numbers.py`.

## Ground (EUREF reference stations, RINEX C/N0)
- 13 stations (12 with Galileo E1/E5a/E5b), 2026-11-14T00:00 → 2026-11-28T10:55 UTC, 5-min series, events on 1-min data
- Interference events (≥ 6 dB-Hz below normal for ≥ 3 min, or loss of lock): **1**
  - REDZ00POL 2026-11-23T11:21–11:27 UTC: GPS L1 -9.4 · Galileo E1 -11.2 · GPS L5 -3.0 · Galileo E5a -3.4 dB-Hz (median during event)
- Median drop GPS L1 **-9.4 dB-Hz** vs Galileo E5a **-3.4 dB-Hz** (n = 1 event) — L1-band signals lost far more than the E5/L5 band
- Stations in / next to Lithuania (VLNS, VAIN, DLKS, SWKI): no event
- Note: VLNS00LTU (Vilnius) is an older receiver that tracks GPS only — no Galileo comparison there.

## Air (live ADS-B, Baltic region, H3 res-4 cells, hourly)
- Live collection 2026-11-28T09:28 → 2026-11-28T11:34 UTC (128 polls, every 60 s)
- 396 aircraft with own-GNSS ADS-B seen; **57 (14 %)** reported degraded GNSS (NACp < 8) at least once
- Cells that were red (≥ 10 % of aircraft degraded) at least once: **44** of 450
- Worst complete hour: **2026-11-28T10:00 UTC** — 32 of 98 cells with data red (33 %); under them **2,715,906 people** and **728,925 ha cropland** (Copernicus); 0 of these cells in the Lithuania focus area
- Possible spoofing (impossible position jump > 1,200 km/h): **1** event(s)
  - 2026-11-28T10:00 UTC cell 841f445ffffffff: Possible GNSS spoofing: 1 aircraft reported an impossible position jump (> 1,200 km/h) — treat satellite positions here as untrusted; ground station Suwalki (140 km): no data yet for this hour

## Fusion (air + ground)
- Events: 17 total — air 15, spoofing 1, ground 1, both 0
- Air events where the nearest ground station (≤ 150 km) stayed **clean**: **6** · ground also affected: 0 · ground data not yet published: 7 · no station nearby: 2
- Ground events invisible in air data: the only ground event (23 Nov) predates live air collection (28 Nov) — cannot be compared; say so if asked.

## Copernicus exposure (static)
- Lithuania focus area (89 cells): 4,750,042 people · 4,006,741 ha cropland · 119,425 ha built-up (ESA WorldCover 2021, GHSL 2025; box includes border areas of neighbours)
