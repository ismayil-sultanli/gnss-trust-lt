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
POLL_S = 30   # 29 Nov: 30 s, hosts alternate so each still gets only 2 requests/min
# Poll points (lat, lon), 250 NM radius each. The first covers Lithuania fully; the others fill
# the corners of the Baltic air region (lon 16.5-28.5, lat 51.5-59.5): Gotland/Stockholm approach,
# Gulf of Finland, southern Baltic coast. Aircraft are merged by ICAO hex (freshest position wins).
# Rate limit: 4 requests/min triggered HTTP 429 from adsb.lol (28 Nov 13:06 UTC). Now 2 requests/min:
# the Lithuania point every poll + ONE of the corner points in rotation; exponential back-off on 429.
POINTS = [(55.2, 23.7), (58.3, 19.5), (59.0, 26.5), (52.8, 18.0)]
SOURCES = [
    "https://api.adsb.lol/v2/point/{lat}/{lon}/250",
    # fallback (same readsb fields incl. nic/nac_p; key "aircraft"): adsb.fi open data, non-commercial,
    # max 1 request/s — used when adsb.lol rate-limits us. airplanes.live needs registration (403).
    "https://opendata.adsb.fi/api/v2/lat/{lat}/lon/{lon}/dist/250",
]
RATE_LIMITED = {"hit": False}
BREAKER = {}          # host -> unix time until which it is skipped after a 429 (circuit breaker)
BREAK_S = 600
# Only the fields we need (keeps files small).
KEEP = ["hex", "type", "flight", "lat", "lon", "alt_baro", "alt_geom", "gs", "track",
        "nic", "nac_p", "sil", "rc", "version", "seen_pos", "seen", "mlat", "tisb", "category"]
HEADERS = {"User-Agent": "gnss-trust-lt-hackathon/0.1"}


def log(msg: str) -> None:
    print(f"{dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds')} {msg}", flush=True)


def fetch(lat, lon, k=0) -> tuple[str, dict] | None:
    for tmpl in (SOURCES if k % 2 == 0 else SOURCES[::-1]):   # alternate the primary host per poll
        url = tmpl.format(lat=lat, lon=lon)
        host = url.split("/")[2]
        if BREAKER.get(host, 0) > time.time():
            continue  # host rate-limited us recently: do not keep hammering it
        time.sleep(1.1)  # adsb.fi allows max 1 request/s; also gentle on adsb.lol
        try:
            req = urllib.request.Request(url, headers=HEADERS)
            with urllib.request.urlopen(req, timeout=25) as r:
                d = json.load(r)
                d["ac"] = d.get("ac") or d.get("aircraft") or []
                d["_fetched"] = time.time()   # when this response arrived (seen_pos is relative to it)
                return url, d
        except Exception as e:  # noqa: BLE001
            if "429" in str(e):
                RATE_LIMITED["hit"] = True
                BREAKER[host] = time.time() + BREAK_S
                log(f"! {host} rate-limited — skipping it for {BREAK_S} s")
            log(f"! FAILED {url}: {e}")
    return None


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    log(f"collector started, polling every {POLL_S}s -> {OUT}")
    fails, backoff, k = 0, POLL_S, 0
    while True:
        t0 = time.time()
        RATE_LIMITED["hit"] = False
        k += 1
        points = [POINTS[0], POINTS[1 + k % (len(POINTS) - 1)]]
        got, ok_pts, src = [], 0, set()
        ok_points = []
        for lat, lon in points:
            res = fetch(lat, lon, k)
            if res is None:
                continue
            ok_pts += 1
            ok_points.append([lat, lon])
            got.append(res)
        now = dt.datetime.now(dt.timezone.utc)
        t_rec = now.timestamp()
        merged = {}
        for url, d in got:
            src.add(url.split("/")[2])
            lag = max(0.0, t_rec - d["_fetched"])  # make seen_pos relative to the record time t
            for a in d.get("ac", []):
                if "hex" not in a:
                    continue
                a = {k: a[k] for k in KEEP if k in a}
                if "seen_pos" in a:
                    a["seen_pos"] = round(a["seen_pos"] + lag, 1)
                prev = merged.get(a["hex"])
                if prev is None or a.get("seen_pos", 1e9) < prev.get("seen_pos", 1e9):
                    merged[a["hex"]] = a
        if ok_pts == 0:
            fails += 1
            log(f"!!! NO DATA this poll (all sources failed, {fails} in a row)")
        else:
            fails = 0
            ac = list(merged.values())
            if ok_pts < len(points):
                log(f"! only {ok_pts}/{len(points)} poll points answered")
            rec = {"t": now.isoformat(timespec="seconds").replace("+00:00", "Z"),
                   "source": ",".join(sorted(src)), "points": ok_pts,
                   "point_list": ok_points, "ac": ac}
            path = OUT / f"{now:%Y%m%d}.jsonl"
            with path.open("a") as f:
                f.write(json.dumps(rec, separators=(",", ":")) + "\n")
            bad = sum(1 for a in ac if (a.get("nic") is not None and a["nic"] < 7)
                      or (a.get("nac_p") is not None and a["nac_p"] < 8))
            log(f"ok {rec['source']}: {len(ac)} aircraft, {bad} with NIC<7 or NACp<8 -> {path.name}")
        if RATE_LIMITED["hit"] and ok_pts == 0:
            backoff = min(600, backoff * 2)
            log(f"!!! rate limited (HTTP 429) — backing off {backoff} s")
            time.sleep(backoff)
            continue
        backoff = POLL_S
        time.sleep(max(1, POLL_S - (time.time() - t0)))


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(0)
