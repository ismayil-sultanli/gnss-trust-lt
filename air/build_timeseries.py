"""Build the air layer from the live ADS-B collection (raw/adsb_live/*.jsonl).

Outputs (contracts in docs/GNSS_Trust_LT_TEAM_HANDOFF.md §7):
  data/hex_grid.geojson      H3 res-4 cells covering the Baltic region (see AOI)
  data/air_timeseries.json   per cell and UTC hour: n aircraft, % degraded, spoof count

Quality filters — only messages where the aircraft itself reports its own GNSS state:
  * type adsb_icao / adsr_icao (excludes MLAT, TIS-B, non-transponder and Mode-S only:
    their position is computed by ground stations, so NIC/NACp say nothing about GNSS)
  * ADS-B version >= 1 (version 0 does not transmit NACp)
  * airborne (alt_baro numeric), position younger than MAX_SEEN_POS_S

Degraded aircraft: NACp < 8 (position accuracy worse than 93 m). NIC < 7 is used only when
NACp is missing. Reason: in our live data some aircraft report a constant low NIC together
with NACp 10-11 (< 10 m accuracy) — an equipment/installation setting, not interference.
Under jamming NACp drops to 0 as well, so NACp alone catches it.

Equipment filter: light aircraft, ultralights, gliders and unknown categories (anything but
A2-A5) that NEVER report NACp >= 8 during the whole collection are excluded — in our data
these are low-flying GA transponders with no certified GNSS source (constant NACp 0), not
interference. Airliners/business jets (A2-A5) are always kept.

Each aircraft is counted once per cell-hour with its worst value. pct = 100 * (bad - 1) / n (the GPSJam
formula, so live hours and the GPSJam history use the same rule; a single degraded aircraft never makes a
cell red). pct = null if n < 3;
`bad` (number of degraded aircraft) is always given, so sparse areas still report what was seen.
Interference floor: `alt_bad_min` = lowest barometric altitude (ft) at which an aircraft was degraded in the
cell-hour; `ok_below` = number of aircraft that stayed healthy there and flew lower. Jammers act by line of
sight, so healthy aircraft below the floor indicate that low-altitude users (drones, ground) are less exposed.

Spoof check (RRT rule 1, "positioning can lie"): consecutive position fixes of one aircraft
implying > 1,200 km/h over > 5 km within <= 5 min, or a jump > 20 km in < 60 s, AND at least one end of the jump is
implausible (ground speed > 700 kt, or < 150 kt above FL150, or NACp < 8). Jumps between two normal-looking
fixes are counted as `weak_jumps_not_shown` (likely ADS-B position-decoding glitches). The flag is counted
per cell-hour in the cell of the plausible end of the jump (where the aircraft really was).

Usage:  python3 air/build_timeseries.py
"""
import datetime as dt
import glob
import json
import math
import sys
from collections import defaultdict
from pathlib import Path

import h3

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "raw" / "adsb_live"
DATA = ROOT / "data"

# Air layer covers the Baltic region around Lithuania (not only the LT box): live traffic over
# Lithuania alone is too sparse for hourly cells, and all 10 ground stations lie in this region.
# Lithuania AOI (lon 20.5-27.0, lat 53.7-56.6) stays the focus of the map and impact layer.
# The 250 NM poll circle around (55.2, 23.7) does not reach the far corners -> those stay null.
AOI = {"lon_min": 16.5, "lon_max": 28.5, "lat_min": 51.5, "lat_max": 59.5}
RES = 4
MIN_N = 3
YELLOW, RED = 2, 10
MAX_SEEN_POS_S = 30
OK_TYPES = {"adsb_icao", "adsr_icao"}
CERTIFIED_CATS = {"A2", "A3", "A4", "A5"}  # small/large/high-vortex/heavy transport aircraft
SPOOF_KMH = 1200.0
SPOOF_MAX_GAP_S = 300
SPOOF_MIN_KM = 5.0
JUMP_KM, JUMP_S = 20.0, 60.0


def iso(t: dt.datetime) -> str:
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


def haversine_km(lat1, lon1, lat2, lon2):
    r = 6371.0088
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def build_grid():
    a = AOI
    ring = [(a["lat_min"], a["lon_min"]), (a["lat_min"], a["lon_max"]),
            (a["lat_max"], a["lon_max"]), (a["lat_max"], a["lon_min"])]
    cells = sorted(h3.h3shape_to_cells(h3.LatLngPoly(ring), RES))
    feats = []
    for c in cells:
        lat, lon = h3.cell_to_latlng(c)
        bnd = [[round(x, 5), round(y, 5)] for y, x in h3.cell_to_boundary(c)]
        bnd.append(bnd[0])
        feats.append({"type": "Feature", "geometry": {"type": "Polygon", "coordinates": [bnd]},
                      "properties": {"h3": c, "center": [round(lon, 4), round(lat, 4)]}})
    return cells, {"type": "FeatureCollection", "features": feats}


def degraded(a) -> bool:
    nacp = a.get("nac_p")
    if nacp is not None:
        return nacp < 8
    nic = a.get("nic")
    return nic is not None and nic < 7


def usable(a) -> bool:
    return (a.get("type") in OK_TYPES and (a.get("version") or 0) >= 1
            and isinstance(a.get("alt_baro"), (int, float)) and "lat" in a)


def equipment_suspects(files):
    """Non-transport aircraft that never report NACp >= 8 -> no usable GNSS source fitted."""
    ever_good, cat = defaultdict(bool), {}
    for f in files:
        with open(f) as fh:
            for line in fh:
                try:
                    rec = json.loads(line)
                except Exception:  # noqa: BLE001  (reported in main pass)
                    continue
                for a in rec["ac"]:
                    if not usable(a):
                        continue
                    if a.get("category"):
                        cat[a["hex"]] = a["category"]
                    nacp = a.get("nac_p")
                    ever_good[a["hex"]] |= nacp is not None and nacp >= 8
    return {h for h, g in ever_good.items() if not g and cat.get(h) not in CERTIFIED_CATS}


def main():
    files = sorted(glob.glob(str(RAW / "*.jsonl")))
    if not files:
        sys.exit("!!! No live ADS-B data in raw/adsb_live — is air/collect_live.py running? !!!")
    suspects = equipment_suspects(files)

    cells, grid = build_grid()
    cellset = set(cells)
    stats = defaultdict(int)
    # (cell, hour) -> {hex: worst_degraded_bool}
    ch = defaultdict(dict)
    alt = defaultdict(dict)  # (cell, hour) -> {hex: [min alt degraded, min alt]}
    fixes = defaultdict(list)  # hex -> [(t_pos, lat, lon)]
    polls, t_first, t_last = 0, None, None
    coverage = {}  # UTC hour -> polls, poll points, sources (gaps = Mac asleep, rate limits)

    for f in files:
        with open(f) as fh:
            for ln_no, line in enumerate(fh, 1):
                try:
                    rec = json.loads(line)
                    t = dt.datetime.fromisoformat(rec["t"].replace("Z", "+00:00"))
                except Exception as e:  # noqa: BLE001
                    print(f"  ! {Path(f).name}:{ln_no} unreadable line skipped ({e})")
                    stats["bad_lines"] += 1
                    continue
                polls += 1
                hk = iso(t.replace(minute=0, second=0, microsecond=0))
                cv = coverage.setdefault(hk, {"polls": 0, "points": 0, "sources": set(), "minutes": set()})
                cv["polls"] += 1
                cv["minutes"].add(t.minute)
                cv["points"] += rec.get("points", 1)
                cv["sources"].update(x for x in rec.get("source", "").split(",") if x)
                t_first = t if t_first is None else min(t_first, t)
                t_last = t if t_last is None else max(t_last, t)
                for a in rec["ac"]:
                    stats["records"] += 1
                    if a.get("type") not in OK_TYPES:
                        stats["drop_type"] += 1
                        continue
                    if (a.get("version") or 0) < 1:
                        stats["drop_v0"] += 1
                        continue
                    if not isinstance(a.get("alt_baro"), (int, float)):
                        stats["drop_ground_or_noalt"] += 1
                        continue
                    if "lat" not in a or a.get("seen_pos", 1e9) > MAX_SEEN_POS_S:
                        stats["drop_stale_pos"] += 1
                        continue
                    if a["hex"] in suspects:
                        stats["drop_no_gnss_equipment"] += 1
                        continue
                    tpos = t - dt.timedelta(seconds=a["seen_pos"])
                    fixes[a["hex"]].append((tpos, a["lat"], a["lon"], a.get("gs"), a.get("nac_p"), a["alt_baro"]))
                    c = h3.latlng_to_cell(a["lat"], a["lon"], RES)
                    if c not in cellset:
                        stats["outside_aoi"] += 1
                        continue
                    stats["used"] += 1
                    key = (c, tpos.replace(minute=0, second=0, microsecond=0))
                    ch[key][a["hex"]] = ch[key].get(a["hex"], False) or degraded(a)
                    # altitudes for the interference floor (feet, barometric)
                    al = alt[key].setdefault(a["hex"], [None, None, None])  # [min alt degraded, min alt, max alt degraded]
                    if degraded(a):
                        al[0] = a["alt_baro"] if al[0] is None else min(al[0], a["alt_baro"])
                        al[2] = a["alt_baro"] if al[2] is None else max(al[2], a["alt_baro"])
                    al[1] = a["alt_baro"] if al[1] is None else min(al[1], a["alt_baro"])

    # spoof check over each aircraft's own track (whole 250 NM area, attributed in AOI cells)
    spoof = defaultdict(set)
    flagged_ac, weak_jumps = set(), 0

    def implausible(f):
        """A fix that cannot be a real airliner state: absurd ground speed for its altitude, or no integrity."""
        _, _, _, gs, nacp, altf = f
        bad_gs = gs is not None and (gs > 700 or (altf is not None and altf > 15000 and gs < 150))
        return bad_gs or (nacp is not None and nacp < 8)

    for hx, fx in fixes.items():
        fx = sorted(set(fx), key=lambda x: x[0])
        for f1, f2 in zip(fx, fx[1:]):
            (t1, la1, lo1), (t2, la2, lo2) = f1[:3], f2[:3]
            ds = (t2 - t1).total_seconds()
            if ds <= 0:
                continue
            km = haversine_km(la1, lo1, la2, lo2)
            # speed rule only across short gaps: after a long gap (> 5 min) an aircraft may simply have been
            # out of receiver coverage, so an "implied speed" is not evidence (audit 28 Nov)
            fast = km > SPOOF_MIN_KM and km / (ds / 3600) > SPOOF_KMH and ds <= SPOOF_MAX_GAP_S
            jump = km > JUMP_KM and ds < JUMP_S
            # the jump must exceed what the aircraft's own reported speed explains by > 5 km: guards against
            # timestamp jitter between receiver networks on a normally moving (e.g. jammed) aircraft (audit 2)
            gsmax = max(x for x in (f1[3], f2[3], 0) if x is not None)
            excess = km - gsmax * 1.852 * ds / 3600
            if excess <= SPOOF_MIN_KM:
                fast = jump = False
            if not (fast or jump):
                continue
            i1, i2 = implausible(f1), implausible(f2)
            if not (i1 or i2):
                # both ends look like a normal airliner state -> more likely an ADS-B position-decoding
                # (CPR) glitch than spoofing: counted, not shown as spoofing
                weak_jumps += 1
                continue
            flagged_ac.add(hx)
            # attribute to the PLAUSIBLE end (where the aircraft really was); if both ends are implausible,
            # use the plausible fix of this aircraft nearest in time; if it has none, the true position is
            # unknown -> not placed on the map (counted as spoof_unlocated)
            if not i1:
                real = f1
            elif not i2:
                real = f2
            else:
                ok = [f for f in fx if not implausible(f)]
                real = min(ok, key=lambda f: abs((f[0] - t1).total_seconds())) if ok else None
                if real is None or abs((real[0] - t1).total_seconds()) > 1800:
                    stats["spoof_unlocated"] += 1
                    continue
            c = h3.latlng_to_cell(real[1], real[2], RES)
            if c in cellset:
                spoof[(c, real[0].replace(minute=0, second=0, microsecond=0))].add(hx)
    stats["weak_jumps_not_shown"] = weak_jumps

    h0 = t_first.replace(minute=0, second=0, microsecond=0)
    h1 = t_last.replace(minute=0, second=0, microsecond=0)
    hours = []
    h = h0
    while h <= h1:
        hours.append(h)
        h += dt.timedelta(hours=1)

    out_cells = {}
    red_cell_hours = 0
    for c in cells:
        pct, ns, sp, bad, floor, okb = [], [], [], [], [], []
        for h in hours:
            ac = ch.get((c, h), {})
            n = len(ac)
            ns.append(n)
            bad.append(sum(ac.values()))
            # interference floor: lowest altitude at which an aircraft was degraded, and how many aircraft
            # that stayed healthy in this cell-hour flew lower (line of sight: lower = less exposed)
            al = alt.get((c, h), {})
            lows = [v[0] for hx, v in al.items() if ac.get(hx) and v[0] is not None]
            if lows:
                f0 = min(lows)
                floor.append(int(f0))
                okb.append(sum(1 for hx, v in al.items() if not ac.get(hx) and v[1] is not None and v[1] < f0))
            else:
                floor.append(None)
                okb.append(None)
            if n >= MIN_N:
                # GPSJam formula: one degraded aircraft never colours a cell on its own (audit 28 Nov: 71 of
                # 100 red cell-hours came from a single aircraft, e.g. NACp recovering after leaving a jammed area)
                p = round(max(0.0, 100.0 * (sum(ac.values()) - 1) / n), 1)
                red_cell_hours += p >= RED
            else:
                p = None
            pct.append(p)
            sp.append(len(spoof.get((c, h), ())) if n > 0 else None)
        out_cells[c] = {"pct": pct, "n": ns, "bad": bad, "spoof": sp, "alt_bad_min": floor, "ok_below": okb}

    # affected-airspace footprint per hour: outline of the red cells + altitude band of degraded aircraft
    footprints = {}
    for i, h in enumerate(hours):
        red_cells = [c for c in cells if out_cells[c]["pct"][i] is not None and out_cells[c]["pct"][i] >= RED]
        if not red_cells:
            continue
        geo = h3.cells_to_h3shape(red_cells).__geo_interface__
        lows, highs = [], []
        for c in red_cells:
            for hx, v in alt.get((c, h), {}).items():
                if v[0] is not None:
                    lows.append(v[0])
                    highs.append(v[2])
        footprints[iso(h)] = {"geometry": geo, "cells": len(red_cells),
                              "area_km2": round(sum(h3.cell_area(c, "km^2") for c in red_cells)),
                              "alt_min_ft": min(lows) if lows else None, "alt_max_ft": max(highs) if highs else None}

    DATA.mkdir(exist_ok=True)
    (DATA / "footprints.json").write_text(json.dumps(
        {"note": "Outline of cells with >= 10 % degraded aircraft per UTC hour and the altitude band (ft) of the "
                 "degraded aircraft in them. Describes the affected airspace only — no source location estimate.",
         "hours": footprints}, separators=(",", ":")))
    (DATA / "hex_grid.geojson").write_text(json.dumps(grid, separators=(",", ":")))
    out = {
        "hours": [iso(h) for h in hours],
        "cells": out_cells,
        "thresholds": {"yellow": YELLOW, "red": RED},
        "meta": {
            "source": "adsb.lol live API (ODbL), fallback adsb.fi open data (non-commercial); polled about every 60 s by air/collect_live.py",
            "spoof_aircraft": len(flagged_ac),
            "spoof_hexes": sorted(flagged_ac),
            "generated": iso(dt.datetime.now(dt.timezone.utc)),
            "first_poll": iso(t_first), "last_poll": iso(t_last), "polls": polls,
            "last_hour_partial": True,
            "degraded_rule": "NACp < 8 (NIC < 7 only if NACp missing); ADS-B v>=1, airborne, adsb_icao/adsr_icao",
            "pct_formula": "100 * (bad - 1) / n  (GPSJam formula; n >= 3)",
            "min_n": MIN_N, "res": RES, "region": AOI,
            "equipment_filter": "non-A2..A5 aircraft never reporting NACp>=8 are excluded",
            "excluded_aircraft": len(suspects),
            "spoof_rule": f"> {SPOOF_KMH:.0f} km/h over > {SPOOF_MIN_KM:.0f} km within <= {SPOOF_MAX_GAP_S} s, or > {JUMP_KM:.0f} km in < {JUMP_S:.0f} s; one end implausible",
            "counts": dict(stats),
            "coverage": {h: {"polls": v["polls"], "minutes": len(v["minutes"]), "avg_points": round(v["points"] / v["polls"], 2),
                             "sources": sorted(v["sources"])} for h, v in sorted(coverage.items())},
        },
    }
    (DATA / "air_timeseries.json").write_text(json.dumps(out, separators=(",", ":")))

    filled = sum(1 for c in cells for p in out_cells[c]["pct"] if p is not None)
    print(f"polls {polls} ({iso(t_first)} → {iso(t_last)}), {len(hours)} hours, {len(cells)} cells")
    print("records:", dict(stats))
    print(f"cell-hours with n>={MIN_N}: {filled} / {len(cells) * len(hours)}; red (>= {RED} %): {red_cell_hours}")
    print(f"spoof-flagged aircraft (whole area): {len(flagged_ac)}; in AOI cell-hours: {len(spoof)}")
    if filled == 0:
        print("!!! No cell-hour has enough aircraft yet — collect longer !!!")
    print("WROTE data/hex_grid.geojson, data/air_timeseries.json")


if __name__ == "__main__":
    main()
