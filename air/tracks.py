"""Recorded aircraft tracks for the map's traffic layer -> data/aircraft_tracks.json.

Browsers cannot call the ADS-B APIs directly (no CORS headers), so the dashboard shows what our own
collector recorded: every airborne aircraft position of the last WINDOW_H hours (all transponder types:
ADS-B, MLAT, TIS-B), plus the complete recorded track of every aircraft flagged for a possible spoofing
jump by air/build_timeseries.py (meta.spoof_hexes). Real positions only; nothing is interpolated here.

Each fix: [seconds since t0, lat, lon, alt_baro_ft, nac_p (-1 = not reported), track_deg (-1 = n/a)]
quality per aircraft: "gnss" = own-GNSS ADS-B (NACp meaningful), "other" = MLAT / TIS-B / ADS-R / v0 /
no GNSS fitted (position from ground receivers or not GNSS-rated; colour grey on the map).

Usage:  python3 air/tracks.py
"""
import datetime as dt
import glob
import json
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
sys.path.insert(0, str(ROOT / "air"))
import build_timeseries as B  # noqa: E402

WINDOW_H = 2


def parse(t):
    return dt.datetime.fromisoformat(t.replace("Z", "+00:00"))


def main():
    files = sorted(glob.glob(str(ROOT / "raw" / "adsb_live" / "*.jsonl")))
    if not files:
        sys.exit("!!! no ADS-B recordings in raw/adsb_live — aircraft_tracks.json NOT written !!!")
    air = json.loads((DATA / "air_timeseries.json").read_text())
    spoof_hexes = set(air.get("meta", {}).get("spoof_hexes") or [])
    sus = B.equipment_suspects(files[-3:])
    last = None
    recs = []
    for f in files:
        for line in open(f):
            try:
                r = json.loads(line)
            except Exception:  # noqa: BLE001
                continue
            recs.append(r)
            last = r["t"]
    t_last = parse(last)
    t_from = t_last - dt.timedelta(hours=WINDOW_H)
    t0 = t_from
    live, spoof, meta = defaultdict(set), defaultdict(set), {}
    for r in recs:
        t = parse(r["t"])
        in_win = t >= t_from - dt.timedelta(minutes=1)
        for a in r["ac"]:
            hx = a.get("hex")
            if not in_win and hx not in spoof_hexes:
                continue
            if "lat" not in a or not isinstance(a.get("alt_baro"), (int, float)) or a.get("seen_pos", 99) > B.MAX_SEEN_POS_S:
                continue  # on the ground ("ground") or stale position
            tp = t - dt.timedelta(seconds=a["seen_pos"])
            fx = (round((tp - t0).total_seconds()), round(a["lat"], 4), round(a["lon"], 4), int(a["alt_baro"]),
                  a["nac_p"] if a.get("nac_p") is not None else -1, round(a["track"]) if a.get("track") is not None else -1)
            if in_win and tp >= t_from:
                live[hx].add(fx)
            if hx in spoof_hexes:
                spoof[hx].add(fx)
            m = meta.setdefault(hx, {})
            if a.get("flight") and a["flight"].strip():
                m["cs"] = a["flight"].strip()
            gnss = B.usable(a) and hx not in sus
            m["q"] = "gnss" if gnss or m.get("q") == "gnss" else "other"

    def pack(d):
        return [{"hex": h, "cs": meta[h].get("cs", ""), "q": meta[h]["q"], "fx": sorted(v)} for h, v in sorted(d.items())]

    out = {"generated_utc": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
           "t0": t0.strftime("%Y-%m-%dT%H:%M:%SZ"), "window_utc": [t_from.strftime("%Y-%m-%dT%H:%M:%SZ"), last],
           "fix_fields": ["s_since_t0", "lat", "lon", "alt_baro_ft", "nac_p", "track_deg"],
           "aircraft": pack(live), "spoof": pack(spoof),
           "source": "Recorded by GNSS Trust LT from adsb.lol (ODbL) / adsb.fi open data; positions as broadcast"}
    (DATA / "aircraft_tracks.json").write_text(json.dumps(out, separators=(",", ":")))
    nfx = sum(len(a["fx"]) for a in out["aircraft"])
    print(f"traffic window {out['window_utc'][0]} → {last}: {len(live)} aircraft, {nfx} fixes; "
          f"spoof tracks: {len(spoof)} aircraft")
    print("WROTE data/aircraft_tracks.json")


if __name__ == "__main__":
    main()
