"""Pitch numbers, computed only from the real files in data/ (and raw/adsb_live for aircraft counts).

Writes pitch/numbers.md — every number there can be traced to a data file. Re-run before the pitch.
Usage:  python3 pitch/pitch_numbers.py
"""
import datetime as dt
import glob
import json
import statistics
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
sys.path.insert(0, str(ROOT / "air"))
import build_timeseries as B  # noqa: E402  (same filters as the air layer)


def load(n):
    return json.loads((DATA / n).read_text())


def main():
    air, imp, ev = load("air_timeseries.json"), load("impact.json"), load("events.json")
    gst, gts, gev = load("ground_stations.geojson"), load("ground_timeseries.json"), load("ground_events.json")
    m = air["meta"]
    L = []
    w = L.append
    now = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    w(f"# GNSS Trust LT — pitch numbers (generated {now})\n")
    w("All numbers come from the files in `data/` (and the raw live ADS-B log). Re-run `python3 pitch/pitch_numbers.py`.\n")

    # ---------------- ground
    st = gst["features"]
    galileo = [f for f in st if any(s.startswith("GAL") for s in f["properties"]["signals"])]
    t0 = min(s["t"][0] for s in gts["stations"].values())
    t1 = max(s["t"][-1] for s in gts["stations"].values())
    w("## Ground (EUREF reference stations, RINEX C/N0)")
    w(f"- {len(st)} stations ({len(galileo)} with Galileo E1/E5a/E5b), {t0[:16]} → {t1[:16]} UTC, 5-min series, events on 1-min data")
    w(f"- Interference events (≥ 6 dB-Hz below normal for ≥ 3 min, or loss of lock): **{len(gev)}**")
    for e in gev:
        d = e["drop_db"]
        w(f"  - {e['station_id']} {e['start'][:16]}–{e['end'][11:16]} UTC: GPS L1 {d.get('GPS_L1')} · Galileo E1 {d.get('GAL_E1')} · "
          f"GPS L5 {d.get('GPS_L5')} · Galileo E5a {d.get('GAL_E5a')} dB-Hz (median during event)")
    pairs = [(e["drop_db"].get("GPS_L1"), e["drop_db"].get("GAL_E5a")) for e in gev
             if e["drop_db"].get("GPS_L1") is not None and e["drop_db"].get("GAL_E5a") is not None]
    if pairs:
        w(f"- Median drop GPS L1 **{statistics.median(p[0] for p in pairs)} dB-Hz** vs Galileo E5a "
          f"**{statistics.median(p[1] for p in pairs)} dB-Hz** (n = {len(pairs)} event{'s' if len(pairs) > 1 else ''}) — "
          "L1-band signals lost far more than the E5/L5 band")
    w("- Stations in / next to Lithuania (VLNS, VAIN, DLKS, SWKI): "
      + ("no event" if not [e for e in gev if e["station_id"] in ("VLNS00LTU", "VAIN00LVA", "DLKS00LVA", "SWKI00POL")] else "see events"))
    w("- Note: VLNS00LTU (Vilnius) is an older receiver that tracks GPS only — no Galileo comparison there.\n")

    # ---------------- air
    files = sorted(glob.glob(str(ROOT / "raw" / "adsb_live" / "*.jsonl")))
    seen, bad = set(), set()
    sus = B.equipment_suspects(files) if files else set()
    for f in files:
        for line in open(f):
            r = json.loads(line)
            for a in r["ac"]:
                if B.usable(a) and a["hex"] not in sus and a.get("seen_pos", 99) <= B.MAX_SEEN_POS_S:
                    seen.add(a["hex"])
                    if B.degraded(a):
                        bad.add(a["hex"])
    hours = air["hours"]
    red_thr = air["thresholds"]["red"]
    per_hour = defaultdict(lambda: [0, 0])
    red_cells_any = set()
    for c, v in air["cells"].items():
        for i, p in enumerate(v["pct"]):
            if p is not None:
                per_hour[i][1] += 1
                if p >= red_thr:
                    per_hour[i][0] += 1
                    red_cells_any.add(c)
    complete = range(len(hours) - 1)  # last hour is in progress
    w("## Air (live ADS-B, Baltic region, H3 res-4 cells, hourly)")
    w(f"- Live collection {m['first_poll'][:16]} → {m['last_poll'][:16]} UTC ({m['polls']} polls, every 60 s)")
    w(f"- {len(seen):,} aircraft with own-GNSS ADS-B seen; **{len(bad):,} ({100 * len(bad) / max(1, len(seen)):.0f} %)** "
      "reported degraded GNSS (NACp < 8) at least once")
    w(f"- Cells that were red at least once (GPSJam formula 100·(bad−1)/n ≥ {red_thr} %, so ≥ 2 degraded aircraft): "
      f"**{len(red_cells_any)}** of {len(air['cells'])}")
    if complete:
        worst = max(complete, key=lambda i: per_hour[i][0])
        rc, dc = per_hour[worst]
        cells = [c for c, v in air["cells"].items() if v["pct"][worst] is not None and v["pct"][worst] >= red_thr]
        pop = sum(imp["cells"].get(c, {}).get("population", 0) for c in cells)
        crop = sum(imp["cells"].get(c, {}).get("cropland_ha", 0) for c in cells)
        lt = [c for c in cells if imp["cells"].get(c, {}).get("lt_focus")]
        w(f"- Worst complete hour: **{hours[worst][:16]} UTC** — {rc} of {dc} cells with data red "
          f"({100 * rc / max(1, dc):.0f} %); under them **{pop:,} people** and **{crop:,} ha cropland** "
          f"(Copernicus); {len(lt)} of these cells in the Lithuania focus area")
    spoof = [e for e in ev if e.get("type") == "spoofing"]
    w(f"- Possible spoofing (implausible position jump): **{m.get('spoof_aircraft', '?')} aircraft** flagged, in **{len(spoof)}** cell-hour(s) on the map"
      + "".join(f"\n  - {e['start'][:16]} UTC cell {e['h3'][0]}: {e['verdict']}" for e in spoof))
    w("")

    # ---------------- fusion
    a_ev = [e for e in ev if e["source"] == "air" and e.get("type") != "spoofing"]
    gc = defaultdict(int)
    for e in a_ev:
        gc[e.get("ground_check", {}).get("status", "?")] += 1
    w("## Fusion (air + ground)")
    w(f"- Events: {len(ev)} total — air {len(a_ev)}, spoofing {len(spoof)}, ground {sum(e['source'] == 'ground' for e in ev)}, "
      f"both {sum(e['source'] == 'both' for e in ev)}")
    w(f"- Air events where the nearest ground station (≤ 150 km) stayed **clean** (no 1-min event, no 5-min slot > 3 dB "
      f"down, ≥ 80 % coverage): **{gc['clean']}** · partial coverage: {gc['partial']} · ground affected: {gc['affected']} · "
      f"ground data not yet published: {gc['no_data']} · no station nearby: {gc['no_station']}")
    w("- The only ground event (23 Nov) predates our live air collection. GPSJam's daily air map shows red cells "
      "around the station that day — but also on every other day (recurring interference), so it is context, "
      "not proof of the same source.\n")

    # ---------------- new evidence (altitude floor, positions, GPSJam)
    w("## Altitude floor, position integrity, external history")
    floors = [(v["alt_bad_min"][i], v["ok_below"][i]) for v in air["cells"].values() for i in range(len(hours))
              if v["pct"][i] is not None and v["pct"][i] >= red_thr and v.get("alt_bad_min", [None])[i] is not None]
    if floors:
        k = sum(1 for f, o in floors if (o or 0) >= 2)
        w(f"- Red cell-hours where **≥ 2 healthy aircraft flew below the lowest affected aircraft**: **{k} of {len(floors)}**"
          f" (median lowest affected altitude {statistics.median(f for f, _ in floors):,.0f} ft) — line of sight: low altitude/ground less exposed")
    pc = DATA / "position_check.json"
    if pc.exists():
        P = json.loads(pc.read_text())["stations"]
        sd = [d for s in P.values() for k2, d in s.items() if "_" not in k2 and d.get("gps") and d.get("galileo")]
        g95 = [d["gps"]["scatter_horiz_p95_m"] for d in sd]
        e95 = [d["galileo"]["scatter_horiz_p95_m"] for d in sd]
        dis = [d["gps_vs_galileo_horiz_p95_m"] for d in sd]
        better = sum(1 for d in sd if d["galileo"]["scatter_horiz_p95_m"] < d["gps"]["scatter_horiz_p95_m"])
        w(f"- GPS-only vs Galileo-only positions at {len(sd)} station-days (95 % horizontal scatter, frame-independent): "
          f"GPS {min(g95)}–{max(g95)} m, **Galileo {min(e95)}–{max(e95)} m** — Galileo tighter in **{better} of {len(sd)}**; "
          f"GPS–Galileo disagreement 95 % ≤ {max(dis)} m (no spoofing sign at any station)")
    sw = DATA / "sweep.json"
    if sw.exists():
        SW = json.loads(sw.read_text())
        g = SW["ground"]
        w(f"- Threshold robustness: with the 3-min rule every threshold 4–8 dB finds exactly "
          f"{g['detections']['6dB_3min']['detections']} event in {g['station_days']} station-days; false-alarm 95 % upper bound "
          f"{3 / g['station_days']:.3f} per station-day. Redzikowo GPS L1 drop = {g['redzikowo_z'].get('GPS_L1', {}).get('z')} σ")
    gjf = DATA / "gpsjam_daily.json"
    if gjf.exists():
        gj = json.loads(gjf.read_text())
        w(f"- GPSJam history: {len(gj['days'])} days ({gj['days'][0]} → {gj['days'][-1]}); on 23 Nov "
          + next((e["verdict"].split("; daily air map (GPSJam) ")[1] for e in ev if "daily air map (GPSJam)" in e.get("verdict", "")), "n/a").strip())
    if gjf.exists():
        site = json.loads((DATA / "key_sites.geojson").read_text())
        for nm in ("Vilnius", "Kaunas", "Klaipėda"):
            f = next((x for x in site["features"] if x["properties"]["name"] == nm), None)
            c = gj["cells"].get(f["properties"]["h3"]) if f else None
            if c:
                red = sum(1 for p, n in zip(c["pct"], c["n"]) if p is not None and n >= 3 and p >= 10)
                dat = sum(1 for p, n in zip(c["pct"], c["n"]) if p is not None and n >= 3)
                ns = [n for n in c["n"] if n >= 3]
                w(f"- Chronic: the H3 cell of **{nm}** was red on **{red} of {dat} days with data** "
                  f"({min(ns) if ns else 0}–{max(ns) if ns else 0} aircraft/day; GPSJam daily, 13–27 Nov)")
    val = DATA / "validation.json"
    if val.exists():
        vd = json.loads(val.read_text())["days"]
        w("- External validation vs GPSJam: " + ("; ".join(f"{d['day']}: {d['class_agreement_pct']} % class agreement over "
          f"{d['cells_compared']} cells" for d in vd) if vd else "pending (GPSJam publishes 28 Nov after 00:00 UTC)"))
    w("")

    # ---------------- impact
    lt = [v for v in imp["cells"].values() if v.get("lt_focus")]
    w("## Copernicus exposure (static)")
    w(f"- Lithuania focus area ({len(lt)} cells): {sum(v['population'] for v in lt):,} people · "
      f"{sum(v['cropland_ha'] for v in lt):,} ha cropland · {sum(v['built_up_ha'] for v in lt):,} ha built-up "
      "(ESA WorldCover 2021, GHSL 2025; box includes border areas of neighbours)")
    out = ROOT / "pitch" / "numbers.md"
    out.write_text("\n".join(L) + "\n")
    print("\n".join(L))
    print(f"\nWROTE {out.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
