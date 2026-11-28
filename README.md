# GNSS Trust LT

Where and when GNSS can't be trusted in Lithuania — in the air and on the ground — and which signal still works.
12th CASSINI Hackathon (EU Space for Peace & Resilience), Kaunas 2026 — Challenge #1.

Team docs: `docs/GNSS_Trust_LT_TEAM_HANDOFF.md` (single source of truth).

| Folder | Owner | What |
|---|---|---|
| `ground/`, `fusion/` | A | Reference-station RINEX → GPS vs Galileo C/N0, events, air+ground fusion |
| `air/`, `impact/` | B | ADS-B integrity → hex time series; Copernicus land cover + population |
| `web/`, `pitch/` | C | Dashboard, key sites, pitch |
| `data/` | each file owned by one role | Small processed outputs (raw data stays in `raw/`, git-ignored) |

## Ground layer quick start
```
python3 -m venv .venv && source .venv/bin/activate
pip install -r ground/requirements.txt
python3 ground/download.py --days 1 --stations VLNS00LTU   # access test
python3 ground/download.py --days 14                       # full download
python3 ground/process.py                                  # -> data/ground_*.json
```
