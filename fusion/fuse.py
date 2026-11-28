"""Fuse air and ground interference into one event list with verdicts -> data/events.json.

Air events: cell-hours with pct >= red threshold (and n >= 3), joined into one event when cells
  are H3 neighbours in the same hour or the same cell in consecutive hours.
Ground events: data/ground_events.json (C/N0 drop / loss of lock on EUREF stations, 1-min data).
Match: a ground event and an air event are the same incident ("both") when the station is within
  MATCH_KM of any cell centre of the air event and their time windows overlap.
Ground check for air-only events: the nearest station within MATCH_KM is evaluated over the
  event hours (mean C/N0 drop vs its baseline, per band). This is how we tell users whether
  interference seen by aircraft also reaches the ground.

Usage:  python3 fusion/fuse.py
"""
import datetime as dt
import json
import math
import sys
from pathlib import Path

import h3

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
MATCH_KM = 150.0
DROP_UNRELIABLE, DROP_DEGRADED = 6.0, 3.0
LABEL = {"GPS_L1": "GPS L1", "GPS_L2": "GPS L2", "GPS_L5": "GPS L5", "GAL_E1": "Galileo E1",
         "GAL_E5a": "Galileo E5a", "GAL_E5b": "Galileo E5b", "GAL_E6": "Galileo E6", "EGNOS_L1": "EGNOS L1"}
ORDER = list(LABEL)
HOUR = dt.timedelta(hours=1)


def t(s):
    return dt.datetime.fromisoformat(s.replace("Z", "+00:00"))


def iso(d):
    return d.strftime("%Y-%m-%dT%H:%M:%SZ")


def km(lat1, lon1, lat2, lon2):
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2
    return 2 * 6371.0088 * math.asin(math.sqrt(a))


def load(name, required=True):
    p = DATA / name
    if not p.exists():
        if required:
            sys.exit(f"!!! data/{name} missing — events.json NOT written !!!")
        print(f"  ! data/{name} missing — continuing without it")
        return None
    return json.loads(p.read_text())


def band_status(d):
    if d is None:
        return None
    return "unreliable" if d <= -DROP_UNRELIABLE else "degraded" if d <= -DROP_DEGRADED else "usable"


def verdict_bands(status):
    groups = {"unreliable": [], "degraded": [], "usable": []}
    for b in ORDER:
        if status.get(b) in groups:
            groups[status[b]].append(LABEL[b])
    return "; ".join(f"{', '.join(v)} {k}" for k, v in groups.items() if v)


def air_events(air):
    hours = [t(h) for h in air["hours"]]
    red = air["thresholds"]["red"]
    hot = {}
    for c, v in air["cells"].items():
        for i, p in enumerate(v["pct"]):
            if p is not None and p >= red:
                hot[(c, i)] = (p, v["n"][i], (v.get("spoof") or [0] * len(hours))[i] or 0,
                               (v.get("alt_bad_min") or [None] * len(hours))[i], (v.get("ok_below") or [None] * len(hours))[i],
                               (v.get("bad") or [0] * len(hours))[i])
    seen, events = set(), []
    for key in sorted(hot, key=lambda k: (k[1], k[0])):
        if key in seen:
            continue
        comp, stack = [], [key]
        seen.add(key)
        while stack:
            c, i = stack.pop()
            comp.append((c, i))
            nbrs = [(x, i) for x in h3.grid_disk(c, 1)] + [(c, i - 1), (c, i + 1)]
            for nb in nbrs:
                if nb in hot and nb not in seen:
                    seen.add(nb)
                    stack.append(nb)
        cells = sorted({c for c, _ in comp})
        idx = sorted({i for _, i in comp})
        pcts = [hot[k][0] for k in comp]
        reports = sum(hot[k][5] for k in comp)  # real count of degraded aircraft (pct uses the GPSJam formula)
        events.append({
            "start": hours[idx[0]], "end": hours[idx[-1]] + HOUR, "h3": cells,
            "peak_pct": max(pcts), "cell_hours": len(comp), "degraded_reports": reports,
            "aircraft_n": sum(hot[k][1] for k in comp), "spoof": sum(hot[k][2] for k in comp),
            "last_hour_partial": idx[-1] == len(hours) - 1,
            "alt_floor_ft": min((hot[k][3] for k in comp if hot[k][3] is not None), default=None),
            "ok_below_max": max((hot[k][4] or 0 for k in comp), default=0),
        })
    return events


class Ground:
    def __init__(self, stations, ts, gevents):
        self.st = {f["properties"]["station_id"]: f for f in stations["features"]}
        self.ts = ts["stations"]
        self.events = gevents
        for s in self.ts.values():
            s["_t0"] = t(s["t"][0])
            s["_tN"] = t(s["t"][-1])

    def pos(self, sid):
        lon, lat = self.st[sid]["geometry"]["coordinates"]
        return lat, lon

    def name(self, sid):
        return self.st[sid]["properties"]["name"]

    def nearest(self, cells):
        best = None
        for sid in self.st:
            la, lo = self.pos(sid)
            d = min(km(la, lo, *h3.cell_to_latlng(c)) for c in cells)
            if best is None or d < best[1]:
                best = (sid, d)
        return best

    def check(self, sid, start, end):  # noqa: C901
        """Mean drop per band over [start, end) from the 5-min series; None if no data."""
        s = self.ts.get(sid)
        if not s or end <= s["_t0"] or start > s["_tN"]:
            return None
        i0 = max(0, int((start - s["_t0"]).total_seconds() // 300))
        i1 = min(len(s["t"]), int((end - s["_t0"]).total_seconds() // 300))
        drops, worst, have = {}, {}, set()
        for b, vals in s["cn0"].items():
            base = s["baseline"].get(b, [])
            d = [(i, vals[i] - base[i]) for i in range(i0, i1) if vals[i] is not None and base[i] is not None]
            if d:
                drops[b] = round(sum(x for _, x in d) / len(d), 1)
                worst[b] = round(min(x for _, x in d), 1)   # worst 5-min slot, not the mean
                have.update(i for i, _ in d)
        if not drops:
            return None
        coverage = round(len(have) / max(1, (end - start).total_seconds() / 300), 2)
        # 1-min ground events at this station overlapping the window (short bursts vanish in means)
        ev = [e for e in self.events if e["station_id"] == sid and t(e["start"]) < end and t(e["end"]) > start]
        return {"drops": drops, "worst": worst, "status": {b: band_status(v) for b, v in worst.items()},
                "coverage": coverage, "ground_events": len(ev)}


def main():
    air = load("air_timeseries.json")
    stations, ts = load("ground_stations.geojson"), load("ground_timeseries.json")
    gev = load("ground_events.json", required=False) or []
    g = Ground(stations, ts, gev)
    aev = air_events(air)
    out, used_ground = [], set()

    for e in aev:
        matches = []
        for k, ge in enumerate(gev):
            if t(ge["start"]) < e["end"] and t(ge["end"]) > e["start"]:
                la, lo = g.pos(ge["station_id"])
                d = min(km(la, lo, *h3.cell_to_latlng(c)) for c in e["h3"])
                if d <= MATCH_KM:
                    matches.append((k, d))
        air_txt = (f"Aircraft: GNSS degraded (peak {e['peak_pct']:.0f} % of aircraft, "
                   f"{e['cell_hours']} cell-hour{'s' if e['cell_hours'] > 1 else ''})")
        if e["degraded_reports"] <= 1:
            air_txt += " — single aircraft report, could be on-board equipment"
        if e["alt_floor_ft"] is not None:
            fl = f"FL{round(e['alt_floor_ft'] / 100):03d}"
            air_txt += (f"; affected from {fl} up, {e['ok_below_max']} aircraft below stayed OK" if e["ok_below_max"] >= 2
                        else f"; lowest affected aircraft {fl}")
        rec = {"start": iso(e["start"]), "end": iso(e["end"]), "h3": e["h3"],
               "air": {k: e[k] for k in ("peak_pct", "cell_hours", "degraded_reports", "aircraft_n", "spoof",
                                         "last_hour_partial", "alt_floor_ft", "ok_below_max")}}
        sev = "high" if (e["peak_pct"] >= 50 and e["degraded_reports"] >= 3) or e["cell_hours"] >= 6 else \
              "medium" if e["degraded_reports"] >= 2 else "low"
        if matches:
            k, d = min(matches, key=lambda x: x[1])
            ge = gev[k]
            used_ground.add(k)
            rec.update(source="both", station_id=ge["station_id"], severity=ge["severity"],
                       drop_db=ge["drop_db"], status=ge.get("status"), distance_km=round(d),
                       verdict=f"{ge['verdict']} — confirmed on the ground at {g.name(ge['station_id'])} "
                               f"({round(d)} km) and by aircraft")
        else:
            near = g.nearest(e["h3"])
            if near and near[1] <= MATCH_KM:
                sid, d = near
                chk = g.check(sid, e["start"], e["end"])
                rec.update(station_id=sid, distance_km=round(d))
                if chk is None:
                    gtxt = f"ground station {g.name(sid)} ({round(d)} km): no data yet for these hours"
                    rec["ground_check"] = {"status": "no_data"}
                else:
                    bad = [b for b, s in chk["status"].items() if s != "usable"] or chk["ground_events"] > 0
                    if bad:
                        st_ = "affected"
                        gtxt = (f"ground station {g.name(sid)} ({round(d)} km): {verdict_bands(chk['status'])}"
                                + (" — a 1-min ground event overlaps" if chk["ground_events"] else ""))
                    elif chk["coverage"] < 0.8:
                        st_ = "partial"
                        gtxt = (f"ground station {g.name(sid)} ({round(d)} km): signals usable in the "
                                f"{round(100 * chk['coverage'])} % of the window with data — not conclusive")
                    else:
                        st_ = "clean"
                        gtxt = f"ground station {g.name(sid)} ({round(d)} km): all signals usable (no 5-min slot > 3 dB down)"
                    rec["ground_check"] = {"status": st_, "bands": chk["status"], "drops": chk["drops"],
                                           "worst_5min": chk["worst"], "coverage": chk["coverage"],
                                           "ground_events_1min": chk["ground_events"]}
                    rec["drop_db"] = chk["drops"]
            else:
                gtxt = "no ground reference station within 150 km"
                rec["ground_check"] = {"status": "no_station"}
            rec.update(source="air", severity=sev, verdict=f"{air_txt}; {gtxt}")
        out.append(rec)

    # spoofing: aircraft whose reported position jumped impossibly (RRT rule 1)
    hours = air["hours"]
    for c, v in air["cells"].items():
        for i, sp in enumerate(v.get("spoof") or []):
            if not sp:
                continue
            start = t(hours[i])
            near = g.nearest([c])
            gtxt = ""
            if near and near[1] <= MATCH_KM:
                chk = g.check(near[0], start, start + HOUR)
                if chk is None:
                    gs_txt = "no data yet for this hour"
                elif chk["ground_events"] or any(x != "usable" for x in chk["status"].values()):
                    gs_txt = verdict_bands(chk["status"]) + (" (1-min ground event)" if chk["ground_events"] else "")
                elif chk["coverage"] < 0.8:
                    gs_txt = f"signals usable in the {round(100 * chk['coverage'])} % of the hour with data — not conclusive"
                else:
                    gs_txt = "all signals usable"
                gtxt = f"; ground station {g.name(near[0])} ({round(near[1])} km): {gs_txt}"
            out.append({"start": iso(start), "end": iso(start + HOUR), "source": "air", "type": "spoofing",
                        "h3": [c], "severity": "high" if sp >= 2 else "medium", "air": {"spoof_aircraft": sp},
                        "verdict": f"Possible GNSS spoofing: {sp} aircraft reported an impossible position jump "
                                   f"(> 1,200 km/h) — treat satellite positions here as untrusted{gtxt}"})

    gj = load("gpsjam_daily.json", required=False)
    for k, ge in enumerate(gev):
        if k in used_ground:
            continue
        la, lo = g.pos(ge["station_id"])
        # daily air context from GPSJam for ground events before our live collection
        air_ctx = ""
        day = ge["start"][:10]
        if gj and day in gj["days"]:
            di = gj["days"].index(day)
            ring = [c for c in gj["cells"] if km(la, lo, *h3.cell_to_latlng(c)) <= MATCH_KM]
            near = [(c, gj["cells"][c]["pct"][di]) for c in ring if gj["cells"][c]["pct"][di] is not None]
            red = [c for c, p in near if p >= gj["thresholds"]["red"]]
            per_day = [sum(1 for c in ring if (gj["cells"][c]["pct"][k] or 0) >= gj["thresholds"]["red"]) for k in range(len(gj["days"]))]
            # context, not corroboration: show how that day compares with the other days (audit 28 Nov)
            air_ctx = (f"; daily air map (GPSJam) {day}: {len(red)} red cells within {MATCH_KM:.0f} km "
                       f"(other days {min(per_day)}–{max(per_day)}; interference in the area is recurring)"
                       if near else f"; GPSJam {day}: no aircraft data within {MATCH_KM:.0f} km")
            ge = {**ge, "air_daily": {"source": "GPSJam", "day": day, "red_cells_150km": len(red), "cells_150km": len(near)}}
        out.append({"start": ge["start"], "end": ge["end"], "source": "ground", "station_id": ge["station_id"],
                    "h3": [h3.latlng_to_cell(la, lo, 4)], "severity": ge["severity"], "drop_db": ge["drop_db"],
                    "peak_drop_db": ge.get("peak_drop_db"), "status": ge.get("status"),
                    "lost_lock": ge.get("lost_lock", []), "duration_min": ge.get("duration_min"),
                    "air_daily": ge.get("air_daily"),
                    "verdict": f"{ge['verdict']} — ground station {g.name(ge['station_id'])}" + air_ctx})

    out.sort(key=lambda r: r["start"])
    for i, r in enumerate(out, 1):
        r["event_id"] = f"EV-{i:03d}"
        if "duration_min" not in r or r["duration_min"] is None:
            r["duration_min"] = int((t(r["end"]) - t(r["start"])).total_seconds() // 60)
    (DATA / "events.json").write_text(json.dumps(out, indent=1, ensure_ascii=False))

    n = lambda f: sum(1 for r in out if f(r))  # noqa: E731
    print(f"events: {len(out)} (air {n(lambda r: r['source'] == 'air')}, ground {n(lambda r: r['source'] == 'ground')}, "
          f"both {n(lambda r: r['source'] == 'both')})")
    print(f"air events with partial ground coverage: {n(lambda r: r.get('ground_check', {}).get('status') == 'partial')}; "
          f"ground affected: {n(lambda r: r.get('ground_check', {}).get('status') == 'affected')}")
    print(f"air events with a clean ground station within {MATCH_KM:.0f} km: "
          f"{n(lambda r: r.get('ground_check', {}).get('status') == 'clean')}; "
          f"ground data not yet available: {n(lambda r: r.get('ground_check', {}).get('status') == 'no_data')}; "
          f"no station nearby: {n(lambda r: r.get('ground_check', {}).get('status') == 'no_station')}")
    print(f"spoofing events: {n(lambda r: r.get('type') == 'spoofing')}")
    print(f"single-aircraft air events: {n(lambda r: r.get('air', {}).get('degraded_reports', 9) <= 1)}")
    for r in out[-6:]:
        print(f"  {r['event_id']} {r['start'][5:16]} {r['source']:6s} {r['severity']:6s} {r['verdict'][:140]}")
    print("WROTE data/events.json")


if __name__ == "__main__":
    main()
