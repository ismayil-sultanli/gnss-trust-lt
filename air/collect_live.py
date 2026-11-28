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
# AOI lon 20.5-27.0, lat 53.7-56.6 -> centre ~ (55.2, 23.7); 250 NM covers it fully.
SOURCES = [
    "https://api.adsb.lol/v2/point/55.2/23.7/250",
    # airplanes.live returns HTTP 403 without prior e-mail registration (checked 28 Nov) —
    # kept as a fallback only; adsb.lol is the working source.
    "https://api.airplanes.live/v2/point/55.2/23.7/250",
]
# Only the fields we need (keeps files small).
KEEP = ["hex", "type", "flight", "lat", "lon", "alt_baro", "alt_geom", "gs", "track",
        "nic", "nac_p", "sil", "rc", "version", "seen_pos", "seen", "mlat", "tisb", "category"]
HEADERS = {"User-Agent": "gnss-trust-lt-hackathon/0.1"}


def log(msg: str) -> None:
    print(f"{dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds')} {msg}", flush=True)


def fetch() -> tuple[str, dict] | None:
    for url in SOURCES:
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
        res = fetch()
        now = dt.datetime.now(dt.timezone.utc)
        if res is None:
            fails += 1
            log(f"!!! NO DATA this poll (all sources failed, {fails} in a row)")
        else:
            fails = 0
            url, d = res
            ac = [{k: a[k] for k in KEEP if k in a} for a in d.get("ac", [])]
            rec = {"t": now.isoformat(timespec="seconds").replace("+00:00", "Z"),
                   "src_now_ms": d.get("now"), "source": url.split("/")[2], "ac": ac}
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
