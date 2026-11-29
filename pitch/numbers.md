# GNSS Trust LT — pitch numbers (generated 2026-11-29 07:52 UTC)

All numbers come from the files in `data/` (and the raw live ADS-B log). Re-run `python3 pitch/pitch_numbers.py`.

## Ground (EUREF reference stations, RINEX C/N0)
- 13 stations (12 with Galileo E1/E5a/E5b), 2026-11-13T23:55 → 2026-11-28T21:55 UTC, 5-min series, events on 1-min data
- Interference events (≥ 6 dB-Hz below normal for ≥ 3 min, or loss of lock): **1**
  - REDZ00POL 2026-11-23T11:20–11:26 UTC: GPS L1 -9.6 · Galileo E1 -11.3 · GPS L5 -2.9 · Galileo E5a -3.3 dB-Hz (median during event)
- Median drop GPS L1 **-9.6 dB-Hz** vs Galileo E5a **-3.3 dB-Hz** (n = 1 event) — L1-band signals lost far more than the E5/L5 band
- Stations in / next to Lithuania (VLNS, VAIN, DLKS, SWKI): no event
- Note: VLNS00LTU (Vilnius) is an older receiver that tracks GPS only — no Galileo comparison there.

## Air (live ADS-B, Baltic region, H3 res-4 cells, hourly)
- Live collection 2026-11-28T09:28 → 2026-11-28T22:19 UTC (374 polls, every 60 s)
- 1,261 aircraft with own-GNSS ADS-B seen; **232 (18 %)** reported degraded GNSS (NACp < 8) at least once
- Cells that were red at least once (GPSJam formula 100·(bad−1)/n ≥ 10 %, so ≥ 2 degraded aircraft): **34** of 450
- Worst complete hour: **2026-11-28T12:00 UTC** — 16 of 157 cells with data red (10 %); under them **1,110,566 people** and **360,737 ha cropland** (Copernicus); 0 of these cells in the Lithuania focus area
- Possible spoofing (implausible position jump): **7 aircraft** flagged, in **10** cell-hour(s) on the map
  - 2026-11-28T12:00 UTC cell 841f091ffffffff: Possible GNSS spoofing: 1 aircraft reported an impossible position jump (> 1,200 km/h) — treat satellite positions here as untrusted; ground station Redzikowo (97 km): all signals usable
  - 2026-11-28T12:00 UTC cell 841f099ffffffff: Possible GNSS spoofing: 1 aircraft reported an impossible position jump (> 1,200 km/h) — treat satellite positions here as untrusted; ground station Redzikowo (70 km): all signals usable
  - 2026-11-28T12:00 UTC cell 841f52dffffffff: Possible GNSS spoofing: 1 aircraft reported an impossible position jump (> 1,200 km/h) — treat satellite positions here as untrusted
  - 2026-11-28T12:00 UTC cell 841f567ffffffff: Possible GNSS spoofing: 1 aircraft reported an impossible position jump (> 1,200 km/h) — treat satellite positions here as untrusted
  - 2026-11-28T12:00 UTC cell 841f569ffffffff: Possible GNSS spoofing: 1 aircraft reported an impossible position jump (> 1,200 km/h) — treat satellite positions here as untrusted
  - 2026-11-28T13:00 UTC cell 841f407ffffffff: Possible GNSS spoofing: 1 aircraft reported an impossible position jump (> 1,200 km/h) — treat satellite positions here as untrusted; ground station Vilnius (47 km): all signals usable
  - 2026-11-28T13:00 UTC cell 841f56dffffffff: Possible GNSS spoofing: 1 aircraft reported an impossible position jump (> 1,200 km/h) — treat satellite positions here as untrusted
  - 2026-11-28T17:00 UTC cell 841f46bffffffff: Possible GNSS spoofing: 1 aircraft reported an impossible position jump (> 1,200 km/h) — treat satellite positions here as untrusted; ground station Suwalki (103 km): all signals usable
  - 2026-11-28T21:00 UTC cell 841f403ffffffff: Possible GNSS spoofing: 1 aircraft reported an impossible position jump (> 1,200 km/h) — treat satellite positions here as untrusted; ground station Vilnius (9 km): no data yet for this hour
  - 2026-11-28T21:00 UTC cell 841f601ffffffff: Possible GNSS spoofing: 1 aircraft reported an impossible position jump (> 1,200 km/h) — treat satellite positions here as untrusted; ground station Irbene (136 km): all signals usable

## Fusion (air + ground)
- Events: 34 total — air 23, spoofing 10, ground 1, both 0
- Air events where the nearest ground station (≤ 150 km) stayed **clean** (no 1-min event, no 5-min slot > 3 dB down, ≥ 80 % coverage): **19** · partial coverage: 0 · ground affected: 0 · ground data not yet published: 0 · no station nearby: 4
- The only ground event (23 Nov) predates our live air collection. GPSJam's daily air map shows red cells around the station that day — but also on every other day (recurring interference), so it is context, not proof of the same source.

## Altitude floor, position integrity, external history
- Red cell-hours where **≥ 2 healthy aircraft flew below the lowest affected aircraft**: **18 of 42** (median lowest affected altitude 34,012 ft) — line of sight: low altitude/ground less exposed
- GPS-only vs Galileo-only positions at 13 station-days (95 % horizontal scatter, frame-independent): GPS 1.99–2.88 m, **Galileo 0.84–1.42 m** — Galileo tighter in **13 of 13**; GPS–Galileo disagreement 95 % ≤ 3.13 m (no spoofing sign at any station)
- Threshold robustness: with the 3-min rule every threshold 4–8 dB finds exactly 1 event in 194 station-days; false-alarm 95 % upper bound 0.015 per station-day. Redzikowo GPS L1 drop = -47.1 σ
- GPSJam history: 15 days (2026-11-14 → 2026-11-28); on 23 Nov 2026-11-23: 14 red cells within 150 km (other days 6–16; interference in the area is recurring)
- Chronic: the H3 cell of **Vilnius** was red on **0 of 15 days with data** (41–59 aircraft/day; GPSJam daily, 13–27 Nov)
- Chronic: the H3 cell of **Kaunas** was red on **13 of 15 days with data** (18–40 aircraft/day; GPSJam daily, 13–27 Nov)
- Chronic: the H3 cell of **Klaipėda** was red on **5 of 13 days with data** (3–12 aircraft/day; GPSJam daily, 13–27 Nov)
- External validation vs GPSJam: 2026-11-28: 58.7 % class agreement over 242 cells

## Copernicus exposure (static)
- Lithuania focus area (89 cells): 4,750,042 people · 4,006,741 ha cropland · 119,425 ha built-up (ESA WorldCover 2021, GHSL 2025; box includes border areas of neighbours)
