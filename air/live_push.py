"""Near-real-time aircraft feed for the dashboard -> branch `live` of the GitHub repo (file live.json).

ADS-B APIs send no CORS headers and GitHub Pages only rebuilds every few minutes, so every LIVE_S seconds this
script takes the newest positions from our collector's recordings (raw/adsb_live, last 4 polls = all 4 poll
circles), keeps each airborne aircraft's latest fix (<= 4 min old) and force-pushes a single-commit `live`
branch. The dashboard reads it from raw.githubusercontent.com (CORS *) and moves each aircraft along its own
reported ground speed and track between updates. Real broadcast data only.

Usage:  python3 air/live_push.py [--loop]
"""
import datetime as dt
import glob
import json
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPO = Path.home() / "gnss-trust-lt-local" / "live-repo"
REMOTE = "https://github.com/ismayil-sultanli/gnss-trust-lt.git"
LIVE_S = 5    # check often; push only when a new poll arrived (about every 30 s)
MAX_AGE_S = 240
LAST = {}
sys.path.insert(0, str(ROOT / "air"))
import build_timeseries as B  # noqa: E402


def log(m):
    print(f"{dt.datetime.now(dt.timezone.utc):%Y-%m-%dT%H:%M:%SZ} {m}", flush=True)


def git(*a):
    return subprocess.run(["git", "-C", str(REPO), *a], capture_output=True, text=True, timeout=60)


def setup():
    if not (REPO / ".git").exists():
        REPO.mkdir(parents=True, exist_ok=True)
        subprocess.run(["git", "init", "-q", "-b", "live", str(REPO)], check=True)
        git("remote", "add", "origin", REMOTE)
        git("config", "user.name", "gnss-trust-lt live feed")
        git("config", "user.email", "gnss-trust-lt@users.noreply.github.com")


CELL_WINDOW_MIN = 60   # rolling window, refreshed with every poll (~30 s)
_SUS = {"t": 0, "set": set()}
_CELLS = {}


def suspects():
    """Aircraft with no GNSS equipment (same rule as the hourly layer); recomputed every 30 min."""
    if time.time() - _SUS["t"] > 1800:
        _SUS["set"] = B.equipment_suspects(sorted(glob.glob(str(ROOT / "raw" / "adsb_live" / "*.jsonl"))))
        _SUS["t"] = time.time()
    return _SUS["set"]


def live_cells(lines, now):
    """Per H3 cell over the last CELL_WINDOW_MIN minutes, same filters and formula inputs as the hourly layer:
    n = own-GNSS aircraft seen, bad = of those, reported NACp < 8 at least once there."""
    import h3
    if not _CELLS:
        grid = json.loads((ROOT / "data" / "hex_grid.geojson").read_text())
        _CELLS["set"] = {f["properties"]["h3"] for f in grid["features"]}
    sus, acs = suspects(), {}
    for l in lines:
        try:
            r = json.loads(l)
        except Exception:  # noqa: BLE001
            continue
        t = dt.datetime.fromisoformat(r["t"].replace("Z", "+00:00"))
        if (now - t).total_seconds() > CELL_WINDOW_MIN * 60:
            continue
        for a in r["ac"]:
            if not B.usable(a) or a["hex"] in sus or a.get("seen_pos", 1e9) > B.MAX_SEEN_POS_S:
                continue
            c = h3.latlng_to_cell(a["lat"], a["lon"], 4)
            if c not in _CELLS["set"]:
                continue
            k = acs.setdefault(c, {})
            k[a["hex"]] = k.get(a["hex"], False) or B.degraded(a)
    return {c: [len(v), sum(v.values())] for c, v in acs.items()}


def snapshot():
    files = sorted(glob.glob(str(ROOT / "raw" / "adsb_live" / "*.jsonl")))[-2:]
    lines = []
    for f in files:
        with open(f) as fh:
            lines += fh.readlines()[-(CELL_WINDOW_MIN * 2 + 4):]
    recs = []
    for l in lines[-4:]:
        try:
            recs.append(json.loads(l))
        except Exception:  # noqa: BLE001
            pass
    if not recs:
        return None
    try:
        spoof = set(json.loads((ROOT / "data" / "air_timeseries.json").read_text())["meta"].get("spoof_hexes") or [])
    except Exception:  # noqa: BLE001
        spoof = set()
    now = dt.datetime.now(dt.timezone.utc)
    best = {}
    for r in recs:
        t = dt.datetime.fromisoformat(r["t"].replace("Z", "+00:00"))
        for a in r["ac"]:
            if "lat" not in a or not isinstance(a.get("alt_baro"), (int, float)) or a.get("seen_pos", 99) > 60:
                continue
            tp = t - dt.timedelta(seconds=a["seen_pos"])
            if (now - tp).total_seconds() > MAX_AGE_S:
                continue
            if a["hex"] in best and best[a["hex"]]["_t"] >= tp:
                continue
            best[a["hex"]] = {"_t": tp, "hex": a["hex"], "cs": (a.get("flight") or "").strip(),
                              "cat": a.get("category") or "", "lat": round(a["lat"], 5), "lon": round(a["lon"], 5),
                              "alt": int(a["alt_baro"]), "gs": a.get("gs"), "trk": a.get("track"),
                              "nacp": a.get("nac_p") if B.usable(a) else None, "gnss": bool(B.usable(a)), "src": a.get("type") or "",
                              "spoof": a["hex"] in spoof}
    ac = []
    for v in best.values():
        v["t"] = v.pop("_t").strftime("%Y-%m-%dT%H:%M:%SZ")
        ac.append(v)
    return {"generated_utc": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "newest_poll_utc": recs[-1]["t"],
            "cells_window_min": CELL_WINDOW_MIN, "cells": live_cells(lines, now),
            "polls": [r.get("point_list") for r in recs], "aircraft": ac,
            "source": "GNSS Trust LT collector — adsb.lol (ODbL) / adsb.fi open data, as broadcast"}


SLOT_S = 30
KEEP_SLOTS = 20


def push(snap):
    """raw.githubusercontent.com caches each path for 5 min and ignores query strings, so every 30-s slot gets
    its own file s/<unix slot>.json (a new path is always fetched fresh); the browser asks for recent slots."""
    body = json.dumps(snap, separators=(",", ":"))
    (REPO / "live.json").write_text(body)
    sd = REPO / "s"
    sd.mkdir(exist_ok=True)
    slot = int(time.time()) // SLOT_S * SLOT_S
    (sd / f"{slot}.json").write_text(body)
    for f in sd.glob("*.json"):
        if int(f.stem) < slot - KEEP_SLOTS * SLOT_S:
            f.unlink()
    git("add", "-A", ".")
    git("commit", "-q", "--amend", "-m", "live aircraft feed") if git("rev-parse", "HEAD").returncode == 0 \
        else git("commit", "-q", "-m", "live aircraft feed")
    r = git("push", "-q", "-f", "origin", "live")
    return r.returncode == 0, r.stderr.strip()[-200:]


def main():
    setup()
    loop = "--loop" in sys.argv
    while True:
        t0 = time.time()
        try:
            s = snapshot()
            if s is not None and s["newest_poll_utc"] == LAST.get("poll"):
                pass  # nothing new
            elif s is None:
                log("!!! no recordings — nothing pushed")
            else:
                ok, err = push(s)
                if ok:
                    LAST["poll"] = s["newest_poll_utc"]
                log(f"{'ok' if ok else '!!! PUSH FAILED'} {len(s['aircraft'])} aircraft, newest poll {s['newest_poll_utc']} {err}")
        except Exception as e:  # noqa: BLE001
            log(f"!!! live push error: {e}")
        if not loop:
            break
        time.sleep(max(5, LIVE_S - (time.time() - t0)))


if __name__ == "__main__":
    main()
