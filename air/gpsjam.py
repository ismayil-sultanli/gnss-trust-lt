"""GPSJam daily layer (history) + independent validation of our live air layer.

GPSJam (gpsjam.org, John Wiseman; ADS-B data from ADS-B Exchange / airplanes.live feeders) publishes
one CSV per UTC day on the same H3 res-4 grid we use: hex, count_good_aircraft, count_bad_aircraft.
Its percentage: 100 * (bad - 1) / (good + bad)  (the -1 suppresses single-aircraft false positives).
Use approved by the RRT mentors (LitPOS data could not be shared).

Outputs:
  data/gpsjam_daily.json   {days, cells: {h3: {pct: [...], n: [...]}}, source}  (our region cells only)
  data/validation.json     per UTC day with both datasets: cell-by-cell agreement of our live layer
                           (aggregated to the day with GPSJam's formula) vs GPSJam

Usage:  python3 air/gpsjam.py [--days 15]
"""
import argparse
import datetime as dt
import glob
import gzip
import io
import json
import sys
from collections import defaultdict
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
RAW = ROOT / "raw" / "gpsjam"
URL = "https://gpsjam.org/data/{day}-h3_4.csv"
HEADERS = {"User-Agent": "gnss-trust-lt-hackathon/0.1"}
YELLOW, RED = 2, 10
sys.path.insert(0, str(ROOT / "air"))
import build_timeseries as B  # noqa: E402  (same filters as our air layer)


def gj_pct(good, bad):
    n = good + bad
    return None if n == 0 else max(0.0, 100.0 * (bad - 1) / n)


def cls(p):
    return None if p is None else "red" if p >= RED else "yellow" if p >= YELLOW else "green"


def fetch(day):
    RAW.mkdir(parents=True, exist_ok=True)
    f = RAW / f"{day}-h3_4.csv"
    if not f.exists():
        r = requests.get(URL.format(day=day), headers=HEADERS, timeout=60)
        if r.status_code != 200:
            return None
        raw = r.content
        try:
            raw = gzip.decompress(raw)
        except OSError:
            pass
        if not raw.startswith(b"hex,"):
            print(f"  ! GPSJam {day}: unexpected content (not the hex CSV) — not cached")
            return None
        f.write_bytes(raw)
    rows = {}
    for line in io.StringIO(f.read_text()).read().splitlines()[1:]:
        h, g, b = line.split(",")
        rows[h] = (int(g), int(b))
    return rows


def our_daily():
    """Our live data aggregated per UTC day and cell: each aircraft once, bad if it was ever degraded there."""
    files = sorted(glob.glob(str(ROOT / "raw" / "adsb_live" / "*.jsonl")))
    sus = B.equipment_suspects(files)
    import h3
    day_cell = defaultdict(dict)
    for f in files:
        for line in open(f):
            try:
                r = json.loads(line)
            except Exception:  # noqa: BLE001
                continue
            t = dt.datetime.fromisoformat(r["t"].replace("Z", "+00:00"))
            for a in r["ac"]:
                if not B.usable(a) or a["hex"] in sus or a.get("seen_pos", 1e9) > B.MAX_SEEN_POS_S:
                    continue
                tp = t - dt.timedelta(seconds=a["seen_pos"])
                c = h3.latlng_to_cell(a["lat"], a["lon"], 4)
                k = (tp.strftime("%Y-%m-%d"), c)
                day_cell[k][a["hex"]] = day_cell[k].get(a["hex"], False) or B.degraded(a)
    return day_cell, (min(f for f in files) if files else None)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=15)
    a = ap.parse_args()
    grid = json.loads((DATA / "hex_grid.geojson").read_text())
    cells = [f["properties"]["h3"] for f in grid["features"]]
    today = dt.datetime.now(dt.timezone.utc).date()
    days, data = [], {}
    for k in range(a.days, 0, -1):
        d = (today - dt.timedelta(days=k)).isoformat()
        rows = fetch(d)
        if rows is None:
            print(f"  - GPSJam {d}: not published (yet)")
            continue
        days.append(d)
        data[d] = rows
        print(f"  ✓ GPSJam {d}: {len(rows):,} hexes worldwide")
    if not days:
        sys.exit("!!! No GPSJam day could be downloaded — gpsjam_daily.json NOT written !!!")

    out = {c: {"pct": [], "n": [], "bad": []} for c in cells}
    for d in days:
        for c in cells:
            g, b = data[d].get(c, (0, 0))
            p = gj_pct(g, b)
            out[c]["pct"].append(None if p is None else round(p, 1))
            out[c]["n"].append(g + b)
            out[c]["bad"].append(b)
    (DATA / "gpsjam_daily.json").write_text(json.dumps({
        "days": days, "cells": out, "thresholds": {"yellow": YELLOW, "red": RED},
        "source": "GPSJAM (gpsjam.org, John Wiseman) — ADS-B data from ADS-B Exchange / airplanes.live; "
                  "daily UTC, pct = 100*(bad-1)/(good+bad)"}, separators=(",", ":")))
    red_days = {d: sum(1 for c in cells if (out[c]["pct"][i] or 0) >= RED) for i, d in enumerate(days)}
    print("red region cells per day (GPSJam):", red_days)

    # ---- validation: our live layer vs GPSJam, same UTC day, same formula
    ours, _ = our_daily()
    val = []
    for d in days:
        pairs = []
        for c in cells:
            acs = ours.get((d, c))
            if not acs:
                continue
            g_o, b_o = sum(1 for v in acs.values() if not v), sum(acs.values())
            g_j, b_j = data[d].get(c, (0, 0))
            if g_o + b_o < 3 or g_j + b_j < 3:
                continue
            pairs.append((c, cls(gj_pct(g_o, b_o)), cls(gj_pct(g_j, b_j)), g_o + b_o, g_j + b_j))
        if not pairs:
            continue
        agree = sum(1 for p in pairs if p[1] == p[2])
        red_o = {p[0] for p in pairs if p[1] == "red"}
        red_j = {p[0] for p in pairs if p[2] == "red"}
        both = len(red_o & red_j)
        # binary red / not-red confusion matrix and Cohen's kappa (agreement beyond chance)
        N = len(pairs)
        tp = both
        fp = len(red_o - red_j)
        fn = len(red_j - red_o)
        tn = N - tp - fp - fn
        po = (tp + tn) / N
        pe = ((tp + fp) * (tp + fn) + (fn + tn) * (fp + tn)) / (N * N)
        kappa = (po - pe) / (1 - pe) if pe < 1 else None
        prec = tp / (tp + fp) if tp + fp else None
        rec = tp / (tp + fn) if tp + fn else None
        f1 = (2 * prec * rec / (prec + rec) if prec + rec else 0.0) if prec is not None and rec is not None else None
        val.append({"day": d, "cells_compared": N, "class_agreement_pct": round(100 * agree / N, 1),
                    "confusion_red": {"tp": tp, "fp": fp, "fn": fn, "tn": tn},
                    "red_precision_pct": round(100 * prec, 1) if prec is not None else None,
                    "red_recall_pct": round(100 * rec, 1) if rec is not None else None,
                    "red_f1": round(f1, 3) if f1 is not None else None,
                    "cohen_kappa": round(kappa, 3) if kappa is not None else None,
                    "note": "ours = our live collection only (partial UTC day, different receiver network and "
                            "coverage circles); GPSJam = full day, ADS-B Exchange/airplanes.live feeders"})
    (DATA / "validation.json").write_text(json.dumps({
        "method": "Same UTC day, same H3 res-4 cells (≥ 3 aircraft in both), our aircraft aggregated per day with "
                  "GPSJam's formula; classes green < 2 %, yellow 2–10 %, red ≥ 10 %.",
        "days": val}, indent=1))
    print("validation:", val if val else "no overlapping day yet (GPSJam publishes after 00:00 UTC)")
    print("WROTE data/gpsjam_daily.json, data/validation.json")


if __name__ == "__main__":
    main()
