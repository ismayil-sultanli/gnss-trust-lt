"""Turn downloaded RINEX 3 files into ground-layer outputs (data contracts in docs/).

Reads only signal-strength (C/N0, "S..") observations — fast pure-Python parser.

Outputs:
  data/ground_stations.geojson   station positions + available signals
  data/ground_timeseries.json    5-min mean C/N0 per band + sidereal baseline
  data/ground_events.json        interference events per station (input for fusion)

Usage:  python3 ground/process.py
"""
import datetime as dt
import json
import math
from collections import defaultdict
from pathlib import Path

import hatanaka
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "raw" / "ground"
DATA = ROOT / "data"
STEP_MIN = 5
TOP_N = 6                 # mean of the N strongest satellites per epoch (less geometry noise)
SIDEREAL_S = 86164.0905
DROP_EVENT_DB = 6.0       # event threshold vs baseline
MIN_EVENT_SAMPLES = 2     # 2 x 5 min = 10 min

# band name -> (system letter, preferred RINEX SNR codes in order)
BANDS = {
    "GPS_L1": ("G", ["S1C", "S1W", "S1X", "S1L"]),
    "GPS_L2": ("G", ["S2W", "S2L", "S2X", "S2S"]),
    "GPS_L5": ("G", ["S5Q", "S5X", "S5I"]),
    "GAL_E1": ("E", ["S1C", "S1X", "S1B"]),
    "GAL_E5a": ("E", ["S5Q", "S5X", "S5I"]),
    "GAL_E5b": ("E", ["S7Q", "S7X", "S7I"]),
    "GAL_E6": ("E", ["S6C", "S6X", "S6B"]),
}


# ---------------------------------------------------------------- RINEX parsing
def read_rinex_text(path: Path) -> str:
    raw = hatanaka.decompress(path.read_bytes())  # handles .gz and Hatanaka .crx
    return raw.decode("ascii", errors="replace")


def parse_header(lines):
    obs_types, pos, i = {}, None, 0
    cur_sys = None
    while i < len(lines):
        ln = lines[i]
        label = ln[60:].strip()
        if label == "APPROX POSITION XYZ":
            pos = [float(x) for x in ln[:60].split()[:3]]
        elif label == "SYS / # / OBS TYPES":
            if ln[0] != " ":
                cur_sys = ln[0]
                obs_types[cur_sys] = []
            obs_types[cur_sys] += ln[7:60].split()
        elif label == "END OF HEADER":
            return obs_types, pos, i + 1
        i += 1
    raise ValueError("no END OF HEADER")


def parse_snr(path: Path):
    """Return (station_xyz, {band: pd.Series of per-epoch mean of top-N C/N0}), codes used."""
    lines = read_rinex_text(path).splitlines()
    obs_types, xyz, i = parse_header(lines)

    # column index of the chosen code per band
    col = {}
    for band, (sysc, codes) in BANDS.items():
        types = obs_types.get(sysc, [])
        for c in codes:
            if c in types:
                col[band] = (sysc, types.index(c), c)
                break

    times, per_band = [], {b: [] for b in col}
    n = len(lines)
    while i < n:
        ln = lines[i]
        if not ln.startswith(">"):
            i += 1
            continue
        flag = int(ln[31:32] or 0)
        nsat = int(ln[32:35])
        if flag > 1:  # event records, skip their special lines
            i += 1 + nsat
            continue
        t = dt.datetime(int(ln[2:6]), int(ln[7:9]), int(ln[10:12]), int(ln[13:15]),
                        int(ln[16:18]), int(float(ln[18:29])))
        vals = defaultdict(list)
        for k in range(1, nsat + 1):
            if i + k >= n:
                break
            sl = lines[i + k]
            sysc = sl[0]
            for band, (bsys, idx, _) in col.items():
                if bsys != sysc:
                    continue
                s = 3 + idx * 16
                field = sl[s:s + 14].strip()
                if field:
                    try:
                        v = float(field)
                    except ValueError:
                        continue
                    if v > 0:
                        vals[band].append(v)
        times.append(t)
        for band in col:
            v = sorted(vals[band], reverse=True)[:TOP_N]
            per_band[band].append(np.mean(v) if v else np.nan)
        i += nsat + 1

    idx = pd.DatetimeIndex(times, tz="UTC")
    series = {b: pd.Series(per_band[b], index=idx) for b in col}
    return xyz, series, {b: col[b][2] for b in col}


def ecef_to_lonlat(x, y, z):
    a, e2 = 6378137.0, 6.69437999014e-3
    lon = math.atan2(y, x)
    p = math.hypot(x, y)
    lat = math.atan2(z, p * (1 - e2))
    for _ in range(5):
        N = a / math.sqrt(1 - e2 * math.sin(lat) ** 2)
        lat = math.atan2(z + e2 * N * math.sin(lat), p)
    return math.degrees(lon), math.degrees(lat)


# ---------------------------------------------------------------- analysis
def sidereal_baseline(s: pd.Series) -> pd.Series:
    """Median of the same sidereal 5-min slot across all days (robust to rare events)."""
    if s.empty:
        return s
    t0 = s.index[0]
    secs = (s.index - t0).total_seconds()
    slot = ((secs % SIDEREAL_S) // (STEP_MIN * 60)).astype(int)
    med = s.groupby(slot).median()
    return pd.Series(med.reindex(slot).values, index=s.index)


def find_events(station, df, base):
    drop = df - base  # negative = weaker than normal
    flag = (drop.get("GPS_L1", pd.Series(dtype=float)) <= -DROP_EVENT_DB) | \
           (drop.get("GAL_E1", pd.Series(dtype=float)) <= -DROP_EVENT_DB)
    flag = flag.reindex(df.index).fillna(False)
    events, run = [], []
    for t, f in flag.items():
        if f:
            run.append(t)
        elif run:
            events.append(run)
            run = []
    if run:
        events.append(run)
    out = []
    for r in events:
        if len(r) < MIN_EVENT_SAMPLES:
            continue
        seg = drop.loc[r[0]:r[-1]]
        worst = {b: round(float(seg[b].min()), 1) for b in seg.columns if seg[b].notna().any()}
        mag = max(-v for v in worst.values()) if worst else 0
        out.append({
            "station_id": station,
            "start": r[0].strftime("%Y-%m-%dT%H:%M:%SZ"),
            "end": (r[-1] + pd.Timedelta(minutes=STEP_MIN)).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "severity": "high" if mag >= 15 else "medium" if mag >= 10 else "low",
            "drop_db": worst,
            "verdict": verdict(worst),
        })
    return out


def verdict(worst: dict) -> str:
    bad = [b for b, v in worst.items() if v <= -6]
    ok = [b for b, v in worst.items() if v > -3 and b.startswith("GAL")]
    nice = lambda b: b.replace("_", " ").replace("GAL", "Galileo")  # noqa: E731
    txt = (", ".join(nice(b) for b in bad) + " unreliable") if bad else "No band unreliable"
    if ok:
        txt += "; " + ", ".join(nice(b) for b in ok) + " usable"
    return txt


def clean(arr):
    return [None if (v is None or (isinstance(v, float) and math.isnan(v))) else round(float(v), 1)
            for v in arr]


def main():
    DATA.mkdir(exist_ok=True)
    stations_geo, ts_out, all_events = [], {}, []
    station_dirs = sorted(p for p in RAW.glob("*") if p.is_dir())
    if not station_dirs:
        raise SystemExit("!!! No raw data in raw/ground — run ground/download.py first !!!")

    for sdir in station_dirs:
        st = sdir.name
        files = sorted(sdir.glob("*.gz"))
        print(f"== {st}: {len(files)} files")
        parts, xyz, codes = defaultdict(list), None, {}
        for f in files:
            try:
                x, series, c = parse_snr(f)
            except Exception as e:  # noqa: BLE001
                print(f"  ! failed {f.name}: {e}")
                continue
            xyz = xyz or x
            codes.update(c)
            for b, s in series.items():
                parts[b].append(s)
        if not parts:
            print(f"  ! {st}: no usable data — SKIPPED")
            continue

        df = pd.DataFrame({b: pd.concat(v).sort_index() for b, v in parts.items()})
        df = df[~df.index.duplicated()].resample(f"{STEP_MIN}min").mean()
        base = df.apply(sidereal_baseline)
        missing = [b for b in BANDS if b not in df.columns]
        if missing:
            print(f"  note: {st} has no {missing}")

        lon, lat = ecef_to_lonlat(*xyz) if xyz else (None, None)
        stations_geo.append({
            "type": "Feature",
            "geometry": {"type": "Point", "coordinates": [round(lon, 5), round(lat, 5)]},
            "properties": {"station_id": st, "name": st[:4], "country": st[-3:-1],
                           "source": "EUREF", "signals": [f"{b}:{codes[b]}" for b in df.columns]},
        })
        ts_out[st] = {
            "t": [t.strftime("%Y-%m-%dT%H:%M:%SZ") for t in df.index],
            "cn0": {b: clean(df[b].values) for b in df.columns},
            "baseline": {b: clean(base[b].values) for b in base.columns},
        }
        ev = find_events(st, df, base)
        print(f"  {len(df)} samples, bands {list(df.columns)}, {len(ev)} events")
        all_events += ev

    (DATA / "ground_stations.geojson").write_text(json.dumps(
        {"type": "FeatureCollection", "features": stations_geo}))
    (DATA / "ground_timeseries.json").write_text(json.dumps(
        {"step_minutes": STEP_MIN, "stations": ts_out}))
    (DATA / "ground_events.json").write_text(json.dumps(all_events, indent=1))
    print(f"\nWROTE data/ground_*.json — {len(stations_geo)} stations, {len(all_events)} events")
    for e in sorted(all_events, key=lambda e: min(e['drop_db'].values(), default=0))[:5]:
        print(f"  TOP: {e['station_id']} {e['start']} {e['severity']} {e['verdict']}")


if __name__ == "__main__":
    main()
