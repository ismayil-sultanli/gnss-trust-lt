"""Live ADS-B collector for the GNSS Trust LT air layer.

Every POLL_S seconds, fetch all aircraft within 250 NM of the AOI centre from
adsb.lol (fallback: airplanes.live) and append one JSON line per poll to
raw/adsb_live/YYYYMMDD.jsonl (UTC date). Never crashes on network errors:
logs loudly and retries on the next cycle.

Run all weekend:
    caffeinate -i nohup python3 air/collect_live.py > raw/adsb_live/collector.out 2>&1 &
"""
import datetime as dt
import json
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "raw" / "adsb_live"
POLL_S = 60
# Poll points (lat, lon), 250 NM radius each. The first covers Lithuania fully; the others fill
# the corners of the Baltic air region (lon 16.5-28.5, lat 51.5-59.5): Gotland/Stockholm approach,
# Gulf of Finland, southern Baltic coast. Aircraft are merged by ICAO hex (freshest position wins).
POINTS = [(55.2, 23.7), (58.3, 19.5), (59.0, 26.5), (52.8, 18.0)]
SOURCES = [
    "https://api.adsb.lol/v2/point/{lat}/{lon}/250",
    # airplanes.live returns HTTP 403 without prior e-mail registration (checked 28 Nov) —
    # kept as a fallback only; adsb.lol is the working source.
    "https://api.airplanes.live/v2/point/{lat}/{lon}/250",
]
# Only the fields we need (keeps files small).
KEEP = ["hex", "type", "flight", "lat", "lon", "alt_baro", "alt_geom", "gs", "track",
        "nic", "nac_p", "sil", "rc", "version", "seen_pos", "seen", "mlat", "tisb", "category"]
HEADERS = {"User-Agent": "gnss-trust-lt-hackathon/0.1"}


def log(msg: str) -> None:
    print(f"{dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds')} {msg}", flush=True)


def fetch(lat, lon) -> tuple[str, dict] | None:
    for tmpl in SOURCES:
        url = tmpl.format(lat=lat, lon=lon)
        try:
            req = urllib.request.Request(url, headers=HEADERS)
            with urllib.request.urlopen(req, timeout=25) as r:
                return url, json.load(r)
        except Exception as e:  # noqa: BLE001
            log(f"! FAILED {url}: {e}")
    return None


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    log(f"collector started, polling every {POLL_S}s -> {OUT}")
    fails = 0
    while True:
        t0 = time.time()
        merged, ok_pts, src, now_ms = {}, 0, set(), None
        for lat, lon in POINTS:
            res = fetch(lat, lon)
            if res is None:
                continue
            ok_pts += 1
            url, d = res
            src.add(url.split("/")[2])
            now_ms = d.get("now") or now_ms
            for a in d.get("ac", []):
                if "hex" not in a:
                    continue
                prev = merged.get(a["hex"])
                if prev is None or a.get("seen_pos", 1e9) < prev.get("seen_pos", 1e9):
                    merged[a["hex"]] = {k: a[k] for k in KEEP if k in a}
        now = dt.datetime.now(dt.timezone.utc)
        if ok_pts == 0:
            fails += 1
            log(f"!!! NO DATA this poll (all sources failed, {fails} in a row)")
        else:
            fails = 0
            ac = list(merged.values())
            if ok_pts < len(POINTS):
                log(f"! only {ok_pts}/{len(POINTS)} poll points answered")
            rec = {"t": now.isoformat(timespec="seconds").replace("+00:00", "Z"),
                   "src_now_ms": now_ms, "source": ",".join(sorted(src)), "points": ok_pts, "ac": ac}
            path = OUT / f"{now:%Y%m%d}.jsonl"
            with path.open("a") as f:
                f.write(json.dumps(rec, separators=(",", ":")) + "\n")
            bad = sum(1 for a in ac if (a.get("nic") is not None and a["nic"] < 7)
                      or (a.get("nac_p") is not None and a["nac_p"] < 8))
            log(f"ok {rec['source']}: {len(ac)} aircraft, {bad} with NIC<7 or NACp<8 -> {path.name}")
        time.sleep(max(1, POLL_S - (time.time() - t0)))


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(0)
