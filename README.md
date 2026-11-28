# GNSS Trust LT

**Where and when satellite positioning can't be trusted around Lithuania — in the air and on the ground — who is affected, and which signal still works.**

12th CASSINI Hackathon "EU Space for Peace & Resilience", Kaunas 2026 · Challenge #1: Cybersecurity for space-based strategic enablers.

**Live demo:** https://ismayil-sultanli.github.io/gnss-trust-lt/ (data refreshed every 30 min, works offline once opened)

Demo deep links: `#event=spoofing` · `#event=ground` · `#place=Klaipeda` · `#h=2026-11-28T10` (append to `/web/`).

---

## What it does

| Layer | Data (real, open) | What we compute |
|---|---|---|
| **Air** | Live ADS-B from [adsb.lol](https://adsb.lol) (ODbL), fallback [adsb.fi](https://adsb.fi) open data; 2 requests/min (Lithuania + rotating corner point) | Share of aircraft per H3 cell (≈45 km) and hour that report degraded GNSS (NACp < 8); impossible position jumps (> 1,200 km/h) as a spoofing signature |
| **Ground** | RINEX 3 from 13 EUREF Permanent Network stations around the Baltic (daily + hourly near-real-time files) | C/N0 per band (**GPS L1/L2/L5, Galileo E1/E5a/E5b/E6**) vs. each station's sidereal-day baseline; events (≥ 6 dB-Hz drop ≥ 3 min, or loss of lock) with a per-signal verdict |
| **Impact** | **Copernicus**: ESA WorldCover 2021 (Sentinel-1/2), GHSL GHS-POP 2025 (JRC / Copernicus EMS) | People, cropland, built-up and forest area under every cell |
| **Fusion** | all of the above + OpenStreetMap places | Air + ground incidents matched within 150 km / overlapping time; place verdicts ("Klaipėda: …") |

The dashboard follows the five design rules of RRT (Communications Regulatory Authority of Lithuania):
positioning can lie (spoofing check) · network can be down (offline cache + offline pack) · more than one EU signal (Galileo vs GPS per band) · fail loudly (freshness chips, "no data" states, validation before publishing) · Lithuanian conditions.

## Findings so far (from `pitch/numbers.md`, regenerated from the data)

- One ground interference event in 14 days across 13 stations: **Redzikowo (PL), 23 Nov 2026 11:21–11:27 UTC**. GPS L1 dropped −9.4, Galileo E1 −11.2 dB-Hz, while **Galileo E5a dropped only −3.4 dB-Hz** and stayed tracked.
- A clear share of aircraft over the Baltic report degraded GNSS at least once (current figure in `pitch/numbers.md`). Ground reference stations under those areas stay clean almost all the time, so interference mainly hits airborne receivers.
- One impossible-jump track over central Lithuania (28 Nov), consistent with spoofing.

## Repository

```
air/        collect_live.py (ADS-B collector) · build_timeseries.py (hex grid, hourly %, spoof check)
ground/     download.py (EUREF daily + nrt hourly RINEX) · process.py (C/N0 parser, baselines, events)
impact/     build_impact.py (WorldCover COG overviews + GHSL zonal sums) · key_sites.py (OSM Overpass)
fusion/     fuse.py (air + ground events, verdicts, spoofing events)
scripts/    refresh.sh (download → process → validate → publish, --loop) · validate_data.py (data contracts)
web/        static dashboard (Leaflet, Chart.js; service worker for offline use) — no build step
data/       published outputs (contracts in docs/GNSS_Trust_LT_TEAM_HANDOFF.md §7)
pitch/      pitch deck, demo script, numbers (pitch_numbers.py), screenshots
```

## Run it yourself

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python3 ground/download.py --days 14 --nrt      # EUREF RINEX (≈ 50 MB per station)
nohup python3 air/collect_live.py &              # live ADS-B (keep running)
python3 ground/process.py && python3 air/build_timeseries.py
python3 impact/build_impact.py && python3 impact/key_sites.py && python3 fusion/fuse.py
python3 scripts/validate_data.py
python3 -m http.server 8000                      # open http://localhost:8000/web/
```

`scripts/refresh.sh --loop` runs the whole pipeline every 30 minutes and publishes validated data.

## Limitations

- Air data starts on 28 Nov 2026 (live collection). The open historical ADS-B archives (≈ 3.5 GB/day) were too large for the weekend.
- Only one EUREF station is inside Lithuania (Vilnius), and it tracks GPS only. A LitPOS partnership would add dense Lithuanian ground truth.
- Reference-station antennas are better than consumer receivers, so a clean station does not guarantee a clean phone or tractor nearby.
- The spoofing flag is a kinematic signature, not cryptographic proof (Galileo OSNMA is on the roadmap).

## Data credits

EUREF Permanent Network / BKG · adsb.lol contributors (ODbL) · ESA WorldCover 2021 (contains modified Copernicus Sentinel data) · GHSL, European Commission JRC · © OpenStreetMap contributors (ODbL).

Code: MIT licence (see `LICENSE`).
