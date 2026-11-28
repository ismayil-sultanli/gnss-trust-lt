"""Download daily EUREF (EPN) RINEX 3 observation files for stations around Lithuania.

Usage:
    python3 ground/download.py --days 14                 # all default stations, last 14 days
    python3 ground/download.py --days 1 --stations VLNS00LTU   # quick access test

Files go to raw/ground/<STATION>/ . Already-downloaded files are skipped.
Tries several EPN data centres; prints loudly what worked and what failed.
"""
import argparse
import functools
import datetime as dt
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "raw" / "ground"

# EPN stations in / around Lithuania (IDs confirmed on the EPN station list).
DEFAULT_STATIONS = [
    # in / at the edge of the AOI (lon 20.5-27.0, lat 53.7-56.6)
    "VLNS00LTU",  # Vilnius, LT (Leica GRX1200: GPS + GLONASS only, no Galileo)
    "VAIN00LVA",  # Vainode, LV (near LT north-west border)
    "DLKS00LVA",  # Daugavpils, LV (near LT north-east border)
    "SWKI00POL",  # Suwalki, PL (near LT south-west border)
    # Baltic context (coast / islands)
    "IRBE00LVA",  # Irbene, LV coast
    "ALKS00LVA",  # Aluksne, LV
    "BPDL00POL",  # Biala Podlaska, PL
    "REDZ00POL",  # Redzikowo, PL Baltic coast
    "KURE00EST",  # Kuressaare, EE (Saaremaa)
    "VIS600SWE",  # Visby, SE (Gotland)
]
# Not on the BKG mirror (checked 28 Nov): RIGA00LVA, LAMA00POL.

# Daily-data directory templates (year, day-of-year). First one that answers wins.
MIRRORS = [
    "https://igs.bkg.bund.de/root_ftp/EUREF/obs/{year}/{doy:03d}/",
    # ROB https paths (/pub/obs, /ftp/obs) return 404 — ROB is FTP-only; BKG is enough.
]

HEADERS = {"User-Agent": "gnss-trust-lt-hackathon/0.1"}


@functools.lru_cache(maxsize=None)  # one listing per day directory
def list_dir(url: str) -> list[str]:
    r = requests.get(url, headers=HEADERS, timeout=30)
    r.raise_for_status()
    # works for Apache/nginx style HTML listings
    return sorted(set(re.findall(r'href="([^"?/][^"]*)"', r.text)))


def find_file(names: list[str], station: str) -> str | None:
    # RINEX 3 long name, daily, 30 s, mixed obs, Hatanaka- or plain-compressed
    pat = re.compile(rf"^{station}_[RS]_\d{{11}}_01D_30S_MO\.(crx|rnx)\.gz$", re.I)
    for n in names:
        if pat.match(Path(n).name):
            return n
    return None


def download(day: dt.date, station: str) -> Path | None:
    out_dir = RAW / station
    out_dir.mkdir(parents=True, exist_ok=True)
    doy = day.timetuple().tm_yday
    existing = list(out_dir.glob(f"{station}_*_{day.year}{doy:03d}0000_01D_30S_MO.*"))
    if existing:
        return existing[0]
    for tmpl in MIRRORS:
        url = tmpl.format(year=day.year, doy=doy)
        try:
            names = list_dir(url)
        except Exception as e:  # noqa: BLE001
            print(f"  ! {url} not reachable: {e}")
            continue
        name = find_file(names, station)
        if not name:
            print(f"  - {station} {day} not in {url}")
            continue
        file_url = name if name.startswith("http") else url + Path(name).name
        r = requests.get(file_url, headers=HEADERS, timeout=120)
        if r.status_code != 200:
            print(f"  ! HTTP {r.status_code} for {file_url}")
            continue
        path = out_dir / Path(name).name
        tmp = path.with_suffix(path.suffix + ".part")
        tmp.write_bytes(r.content)
        tmp.replace(path)
        print(f"  ✓ {path.name} ({len(r.content)/1e6:.1f} MB) from {url}")
        return path
    print(f"  ✗ NO DATA for {station} on {day}")
    return None


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=14, help="how many past days (yesterday backwards)")
    ap.add_argument("--stations", nargs="*", default=DEFAULT_STATIONS)
    a = ap.parse_args()

    today = dt.datetime.now(dt.timezone.utc).date()
    days = [today - dt.timedelta(days=i) for i in range(1, a.days + 1)]  # daily files appear ~next day
    # warm the per-day listing cache once, then download station-days in parallel
    jobs = [(d, st) for st in a.stations for d in days]
    with ThreadPoolExecutor(max_workers=4) as ex:
        results = list(ex.map(lambda j: download(*j), jobs))
    ok = sum(r is not None for r in results)
    fail = len(results) - ok
    for st in a.stations:
        n = sum(r is not None for (d, s), r in zip(jobs, results) if s == st)
        print(f"== {st}: {n}/{len(days)} days")
    print(f"\nDONE: {ok} files OK, {fail} missing")
    if ok == 0:
        print("!!! NOTHING DOWNLOADED — check internet / mirror URLs / ask RRT for LitPOS data !!!")
        sys.exit(1)


if __name__ == "__main__":
    main()
