# GNSS Trust LT — pitch numbers (generated 2026-11-28 12:55 UTC)

All numbers come from the files in `data/` (and the raw live ADS-B log). Re-run `python3 pitch/pitch_numbers.py`.

## Ground (EUREF reference stations, RINEX C/N0)
- 13 stations (12 with Galileo E1/E5a/E5b), 2026-11-14T00:00 → 2026-11-28T11:55 UTC, 5-min series, events on 1-min data
- Interference events (≥ 6 dB-Hz below normal for ≥ 3 min, or loss of lock): **1**
  - REDZ00POL 2026-11-23T11:21–11:27 UTC: GPS L1 -9.4 · Galileo E1 -11.2 · GPS L5 -3.0 · Galileo E5a -3.4 dB-Hz (median during event)
- Median drop GPS L1 **-9.4 dB-Hz** vs Galileo E5a **-3.4 dB-Hz** (n = 1 event) — L1-band signals lost far more than the E5/L5 band
- Stations in / next to Lithuania (VLNS, VAIN, DLKS, SWKI): no event
- Note: VLNS00LTU (Vilnius) is an older receiver that tracks GPS only — no Galileo comparison there.

## Air (live ADS-B, Baltic region, H3 res-4 cells, hourly)
- Live collection 2026-11-28T09:28 → 2026-11-28T12:48 UTC (202 polls, every 60 s)
- 735 aircraft with own-GNSS ADS-B seen; **105 (14 %)** reported degraded GNSS (NACp < 8) at least once
- Cells that were red (≥ 10 % of aircraft degraded) at least once: **71** of 450
- Worst complete hour: **2026-11-28T10:00 UTC** — 32 of 98 cells with data red (33 %); under them **2,715,906 people** and **728,925 ha cropland** (Copernicus); 0 of these cells in the Lithuania focus area
- Possible spoofing (impossible position jump > 1,200 km/h): **9** event(s)
  - 2026-11-28T10:00 UTC cell 841f445ffffffff: Possible GNSS spoofing: 1 aircraft reported an impossible position jump (> 1,200 km/h) — treat satellite positions here as untrusted; ground station Suwalki (140 km): all signals usable
  - 2026-11-28T11:00 UTC cell 841f5edffffffff: Possible GNSS spoofing: 1 aircraft reported an impossible position jump (> 1,200 km/h) — treat satellite positions here as untrusted; ground station Biala Podlaska (40 km): no data yet for this hour
  - 2026-11-28T12:00 UTC cell 8408907ffffffff: Possible GNSS spoofing: 1 aircraft reported an impossible position jump (> 1,200 km/h) — treat satellite positions here as untrusted; ground station Visby (94 km): no data yet for this hour
  - 2026-11-28T12:00 UTC cell 8408981ffffffff: Possible GNSS spoofing: 1 aircraft reported an impossible position jump (> 1,200 km/h) — treat satellite positions here as untrusted; ground station Suurupi (65 km): no data yet for this hour
  - 2026-11-28T12:00 UTC cell 841f091ffffffff: Possible GNSS spoofing: 1 aircraft reported an impossible position jump (> 1,200 km/h) — treat satellite positions here as untrusted; ground station Redzikowo (97 km): no data yet for this hour
  - 2026-11-28T12:00 UTC cell 841f099ffffffff: Possible GNSS spoofing: 1 aircraft reported an impossible position jump (> 1,200 km/h) — treat satellite positions here as untrusted; ground station Redzikowo (70 km): no data yet for this hour
  - 2026-11-28T12:00 UTC cell 841f52dffffffff: Possible GNSS spoofing: 1 aircraft reported an impossible position jump (> 1,200 km/h) — treat satellite positions here as untrusted
  - 2026-11-28T12:00 UTC cell 841f567ffffffff: Possible GNSS spoofing: 1 aircraft reported an impossible position jump (> 1,200 km/h) — treat satellite positions here as untrusted
  - 2026-11-28T12:00 UTC cell 841f569ffffffff: Possible GNSS spoofing: 1 aircraft reported an impossible position jump (> 1,200 km/h) — treat satellite positions here as untrusted

## Fusion (air + ground)
- Events: 37 total — air 27, spoofing 9, ground 1, both 0
- Air events where the nearest ground station (≤ 150 km) stayed **clean**: **14** · ground also affected: 0 · ground data not yet published: 10 · no station nearby: 3
- The only ground event (23 Nov) predates our live air collection; GPSJam's daily air map for that day shows red cells around the station (see below), so air and ground were affected on the same day.

## Altitude floor, position integrity, external history
- Red cell-hours where **≥ 2 healthy aircraft flew below the lowest affected aircraft**: **50 of 89** (median lowest affected altitude 35,000 ft) — line of sight: low altitude/ground less exposed
- Single-point position error at the stations (95 %, horizontal): GPS 2.39–3.54 m, **Galileo 1.37–1.96 m**; Galileo more accurate in **13 of 13** station-days
- GPSJam history: 15 days (2026-11-13 → 2026-11-27); on 23 Nov daily air data 2026-11-23: 14 of 30 cells within 150 km red
- External validation vs GPSJam: pending (GPSJam publishes 28 Nov after 00:00 UTC)

## Copernicus exposure (static)
- Lithuania focus area (89 cells): 4,750,042 people · 4,006,741 ha cropland · 119,425 ha built-up (ESA WorldCover 2021, GHSL 2025; box includes border areas of neighbours)
