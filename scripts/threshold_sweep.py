"""Why 6 dB / 3 min and NACp < 8? Empirical threshold sweep on the real data -> data/sweep.json.

Ground: for every station and band, the 1-min C/N0 residual vs the sidereal baseline (same as
ground/process.py). Robust noise sigma = 1.4826 * MAD. For thresholds 3/4/5/6/8 dB and minimum
durations 1/3/5 min we count detections per station-day (any band, 2-min merge gap) — the empirical
alarm rate. We also report the z-score (drop / sigma) of the Redzikowo event per band.
Air: number of red cell-hours (GPSJam formula, >= 3 aircraft) if "degraded" meant NACp < 7, < 8 or < 9.

Usage:  python3 scripts/threshold_sweep.py
"""
import glob
import json
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "ground"))
sys.path.insert(0, str(ROOT / "air"))
import process as P  # noqa: E402
import build_timeseries as B  # noqa: E402
import h3  # noqa: E402

THRESH = [3, 4, 5, 6, 8]
DURS = [1, 3, 5]


def runs(flag, gap=2):
    out, cur, g = [], [], 0
    for t, f in flag.items():
        if f:
            cur.append(t)
            g = 0
        elif cur:
            g += 1
            if g > gap:
                out.append(cur)
                cur, g = [], 0
    if cur:
        out.append(cur)
    return out


def ground():
    counts = {f"{T}dB_{D}min": 0 for T in THRESH for D in DURS}
    station_days = 0
    sigma = {}
    redz = {}
    for sdir in sorted((ROOT / "raw" / "ground").glob("*")):
        if not sdir.is_dir():
            continue
        loaded = P.load_station(sdir)
        if loaded is None:
            continue
        _, (c1, n1), _ = loaded
        days = int((c1.notna().any(axis=1).groupby(c1.index.normalize()).sum() >= 720).sum())  # days with >= 12 h
        if days < P.MIN_DAYS:
            continue
        base, _ = P.baselines(c1, n1, 1)
        r = c1 - base
        station_days += days
        sd = {b: float(1.4826 * (r[b] - r[b].median()).abs().median()) for b in r if r[b].notna().sum() > 100}
        sigma[sdir.name] = {b: round(v, 2) for b, v in sd.items()}
        for T in THRESH:
            flag = (r <= -T).any(axis=1)
            rr = runs(flag)
            for D in DURS:
                counts[f"{T}dB_{D}min"] += sum(1 for x in rr if (x[-1] - x[0]).total_seconds() / 60 + 1 >= D)
        if sdir.name == "REDZ00POL":
            w = r.loc["2026-11-23T11:20Z":"2026-11-23T11:25Z"].median()
            redz = {b: {"median_drop_db": round(float(w[b]), 1), "sigma_db": round(sd[b], 2),
                        "z": round(float(w[b]) / sd[b], 1)} for b in sd if b in w and not np.isnan(w[b])}
    rate = {k: {"detections": v, "per_station_day": round(v / station_days, 4)} for k, v in counts.items()}
    return {"station_days": station_days, "detections": rate, "noise_sigma_db": sigma, "redzikowo_z": redz}


def air():
    files = sorted(glob.glob(str(ROOT / "raw" / "adsb_live" / "*.jsonl")))
    sus = B.equipment_suspects(files)
    grid = json.loads((ROOT / "data" / "hex_grid.geojson").read_text())
    cellset = {f["properties"]["h3"] for f in grid["features"]}  # same region as the live layer
    import datetime as dt
    cell = defaultdict(dict)
    for f in files:
        for line in open(f):
            r = json.loads(line)
            t = dt.datetime.fromisoformat(r["t"].replace("Z", "+00:00"))
            for a in r["ac"]:
                if not B.usable(a) or a["hex"] in sus or a.get("seen_pos", 99) > B.MAX_SEEN_POS_S or a.get("nac_p") is None:
                    continue
                tp = t - dt.timedelta(seconds=a["seen_pos"])
                c = h3.latlng_to_cell(a["lat"], a["lon"], 4)
                if c not in cellset:
                    continue
                k = (c, tp.strftime("%Y-%m-%dT%H"))
                cell[k][a["hex"]] = min(cell[k].get(a["hex"], 99), a["nac_p"])
    out = {}
    for cut in (7, 8, 9):
        red = 0
        for acs in cell.values():
            n = len(acs)
            bad = sum(1 for v in acs.values() if v < cut)
            if n >= 3 and 100 * (bad - 1) / n >= 10:
                red += 1
        out[f"NACp<{cut}"] = red
    return {"red_cell_hours_by_cut": out, "cell_hours_total": len(cell)}


def main():
    g = ground()
    a = air()
    (ROOT / "data" / "sweep.json").write_text(json.dumps({"ground": g, "air": a}, indent=1))
    print(f"ground: {g['station_days']} station-days")
    for k, v in g["detections"].items():
        print(f"  {k:10s} {v['detections']:5d} detections  {v['per_station_day']:.4f} per station-day")
    print("Redzikowo z-scores:", {b: v["z"] for b, v in g["redzikowo_z"].items()})
    print("air red cell-hours by NACp cut:", a)


if __name__ == "__main__":
    main()
