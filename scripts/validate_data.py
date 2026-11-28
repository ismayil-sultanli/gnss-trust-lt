"""Validate every data/ file against the data contracts before it is published.

Exit code 0 = all good, 1 = at least one ERROR (refresh.sh then does not publish).
Checks: JSON parses, required keys, array lengths aligned, value ranges, coordinates inside the
region, timestamps ISO-8601 UTC and not in the future, file sizes < 20 MB.

Usage:  python3 scripts/validate_data.py
"""
import datetime as dt
import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
REGION = (10.0, 48.0, 35.0, 62.0)  # generous lon/lat box around the Baltic region
NOW = dt.datetime.now(dt.timezone.utc) + dt.timedelta(minutes=10)
errors, warnings = [], []


def err(f, msg):
    errors.append(f"{f}: {msg}")


def warn(f, msg):
    warnings.append(f"{f}: {msg}")


def ts(f, s, what, future_ok=dt.timedelta(0)):
    try:
        t = dt.datetime.fromisoformat(str(s).replace("Z", "+00:00"))
    except ValueError:
        err(f, f"{what} not ISO-8601: {s!r}")
        return None
    if t.tzinfo is None:
        err(f, f"{what} has no timezone: {s!r}")
    elif t > NOW + future_ok:
        err(f, f"{what} in the future: {s}")
    return t


def in_region(f, lon, lat, what):
    if not (REGION[0] <= lon <= REGION[2] and REGION[1] <= lat <= REGION[3]):
        err(f, f"{what} outside region: {lon}, {lat}")


def num(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def load(name, required=True):
    p = DATA / name
    if not p.exists():
        (err if required else warn)(name, "missing")
        return None
    if p.stat().st_size > 20e6:
        err(name, f"{p.stat().st_size / 1e6:.1f} MB > 20 MB")
    try:
        return json.loads(p.read_text())
    except Exception as e:  # noqa: BLE001
        err(name, f"invalid JSON: {e}")
        return None


def main():
    grid = load("hex_grid.geojson")
    ids = set()
    if grid:
        for f in grid.get("features", []):
            p = f.get("properties", {})
            if "h3" not in p or "center" not in p:
                err("hex_grid.geojson", "feature without h3/center")
                continue
            ids.add(p["h3"])
            in_region("hex_grid.geojson", *p["center"], p["h3"])
        if not ids:
            err("hex_grid.geojson", "no cells")

    air = load("air_timeseries.json")
    if air:
        hours = air.get("hours", [])
        tt = [ts("air_timeseries.json", h, "hour") for h in hours]
        if any(b and a and b - a != dt.timedelta(hours=1) for a, b in zip(tt, tt[1:])):
            err("air_timeseries.json", "hours not consecutive")
        if ids and set(air.get("cells", {})) != ids:
            err("air_timeseries.json", "cells differ from hex_grid.geojson")
        for c, v in air.get("cells", {}).items():
            for k in ("pct", "n"):
                if len(v.get(k, [])) != len(hours):
                    err("air_timeseries.json", f"{c}.{k} length != hours")
                    break
            for p, n in zip(v.get("pct", []), v.get("n", [])):
                if p is not None and not (num(p) and 0 <= p <= 100):
                    err("air_timeseries.json", f"{c} pct out of range: {p}")
                    break
                if (p is None) != (n < 3):
                    err("air_timeseries.json", f"{c} pct/null does not match n={n}")
                    break
        if air.get("thresholds") != {"yellow": 2, "red": 10}:
            err("air_timeseries.json", f"thresholds changed: {air.get('thresholds')}")
        lp = ts("air_timeseries.json", air.get("meta", {}).get("last_poll"), "meta.last_poll")
        if lp and NOW - lp > dt.timedelta(hours=2):
            warn("air_timeseries.json", f"last poll {lp:%H:%M} UTC is > 2 h old — collector running?")

    gst = load("ground_stations.geojson")
    sids = set()
    if gst:
        for f in gst.get("features", []):
            p = f.get("properties", {})
            sids.add(p.get("station_id"))
            in_region("ground_stations.geojson", *f["geometry"]["coordinates"], p.get("station_id"))
            if not p.get("signals"):
                err("ground_stations.geojson", f"{p.get('station_id')} has no signals")

    gts = load("ground_timeseries.json")
    if gts:
        if gts.get("step_minutes") != 5:
            err("ground_timeseries.json", "step_minutes != 5")
        if sids and set(gts.get("stations", {})) != sids:
            err("ground_timeseries.json", "stations differ from ground_stations.geojson")
        for st, s in gts.get("stations", {}).items():
            n = len(s.get("t", []))
            if not n:
                err("ground_timeseries.json", f"{st} empty")
                continue
            ts("ground_timeseries.json", s["t"][-1], f"{st} last t")
            for k in ("cn0", "baseline"):
                for b, arr in s.get(k, {}).items():
                    if len(arr) != n:
                        err("ground_timeseries.json", f"{st}.{k}.{b} length {len(arr)} != {n}")
                    bad = [x for x in arr if x is not None and not (num(x) and 10 <= x <= 70)]
                    if bad:
                        err("ground_timeseries.json", f"{st}.{k}.{b} C/N0 outside 10–70 dB-Hz: {bad[:3]}")

    for name in ("ground_events.json", "events.json"):
        ev = load(name, required=(name == "ground_events.json"))
        if ev is None:
            continue
        if not isinstance(ev, list):
            err(name, "not a list")
            continue
        for e in ev:
            a = ts(name, e.get("start"), "start")
            b = ts(name, e.get("end"), "end", future_ok=dt.timedelta(hours=1))  # hour in progress
            if a and b and b <= a:
                err(name, f"end <= start in {e.get('event_id', e.get('station_id'))}")
            if e.get("severity") not in ("low", "medium", "high"):
                err(name, f"bad severity {e.get('severity')}")
            if not e.get("verdict"):
                err(name, "event without verdict")
            if e.get("station_id") and sids and e["station_id"] not in sids:
                err(name, f"unknown station {e['station_id']}")
            if name == "events.json" and e.get("source") not in ("air", "ground", "both"):
                err(name, f"bad source {e.get('source')}")

    gj = load("gpsjam_daily.json", required=False)
    if gj:
        for c, v in gj.get("cells", {}).items():
            if not (len(v["pct"]) == len(v["n"]) == len(gj["days"])):
                err("gpsjam_daily.json", f"{c} arrays not aligned with days")
                break
            if any(p is not None and not (0 <= p <= 100) for p in v["pct"]):
                err("gpsjam_daily.json", f"{c} pct out of range")
                break
        if ids and set(gj.get("cells", {})) != ids:
            err("gpsjam_daily.json", "cells differ from hex_grid.geojson")

    imp = load("impact.json", required=False)
    if imp and ids and set(imp.get("cells", {})) != ids:
        err("impact.json", "cells differ from hex_grid.geojson")
    sites = load("key_sites.geojson", required=False)
    if sites:
        for f in sites.get("features", []):
            in_region("key_sites.geojson", *f["geometry"]["coordinates"], f["properties"].get("name"))

    for w in warnings:
        print("WARN ", w)
    for e in errors:
        print("ERROR", e)
    print(f"validate_data: {len(errors)} error(s), {len(warnings)} warning(s)")
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()
