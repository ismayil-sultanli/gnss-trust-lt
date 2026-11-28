"""Turn downloaded RINEX 3 files into ground-layer outputs (data contracts in docs/).

Reads only signal-strength (C/N0, "S..") observations — fast pure-Python parser.

Per station, band and 5-min slot we compute:
  cn0   mean C/N0 of the TOP_N strongest satellites (dB-Hz)
  nsat  number of satellites tracked on that band
  baseline of both = median of the same time-of-day slot over all days (see BASELINE)

Interference event (detected on 1-min data) = for >= 3 min, on a band that is normally tracked:
  C/N0 >= 6 dB-Hz below baseline, OR satellite count < 50 % of baseline (loss of lock).

Outputs:
  data/ground_stations.geojson   station positions + available signals
  data/ground_timeseries.json    5-min C/N0 per band + baseline (+ nsat)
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
TOP_N = 6                  # mean of the N strongest satellites per epoch (less geometry noise)
MIN_SATS_FOR_CN0 = 3       # fewer tracked sats -> C/N0 value not representative (NaN)
SIDEREAL_S = 86164.0905
GPS_UTC_LEAP_S = 18
DROP_UNRELIABLE = 6.0      # dB-Hz below baseline
DROP_DEGRADED = 3.0
LOST_FRACTION = 0.5        # nsat below this fraction of baseline = loss of lock
DETECT_STEP_MIN = 1        # events are detected on 1-min data (5-min means hide short bursts)
MIN_EVENT_MIN = 3          # minimum event duration
MERGE_GAP_MIN = 2          # merge flagged runs separated by <= 2 clean minutes
MIN_DAYS = 7               # stations with fewer days are not published (weak baseline)

# band name -> (system letter, preferred RINEX SNR codes in order)
BANDS = {
    "GPS_L1": ("G", ["S1C", "S1W", "S1X", "S1L"]),
    "GPS_L2": ("G", ["S2W", "S2L", "S2X", "S2S"]),
    "GPS_L5": ("G", ["S5Q", "S5X", "S5I"]),
    "GAL_E1": ("E", ["S1C", "S1X", "S1B"]),
    "GAL_E5a": ("E", ["S5Q", "S5X", "S5I"]),
    "GAL_E5b": ("E", ["S7Q", "S7X", "S7I"]),
    "GAL_E6": ("E", ["S6C", "S6X", "S6B"]),
    "EGNOS_L1": ("S", ["S1C"]),
}
# EGNOS: only the operational EGNOS geostationary satellites (PRN 123, 136); other SBAS (e.g. PRN 121,
# 127-129) are excluded. GEO satellites do not move in the sky, so their C/N0 is a very stable reference.
BAND_PRN = {"EGNOS_L1": {"S23", "S36"}}
BAND_MIN_SATS = {"EGNOS_L1": 1}
LABEL = {"GPS_L1": "GPS L1", "GPS_L2": "GPS L2", "GPS_L5": "GPS L5", "GAL_E1": "Galileo E1",
         "GAL_E5a": "Galileo E5a", "GAL_E5b": "Galileo E5b", "GAL_E6": "Galileo E6", "EGNOS_L1": "EGNOS L1"}

# Official EPN site names; country codes ISO 3166-1 alpha-2.
STATION_META = {
    "VLNS00LTU": ("Vilnius", "LT"), "VAIN00LVA": ("Vainode", "LV"), "DLKS00LVA": ("Daugavpils", "LV"),
    "SWKI00POL": ("Suwalki", "PL"), "IRBE00LVA": ("Irbene", "LV"), "ALKS00LVA": ("Aluksne", "LV"),
    "BPDL00POL": ("Biala Podlaska", "PL"), "REDZ00POL": ("Redzikowo", "PL"),
    "KURE00EST": ("Kuressaare", "EE"), "VIS600SWE": ("Visby", "SE"),
    "RIGA00LVA": ("Riga", "LV"), "LAMA00POL": ("Olsztyn", "PL"),
    "VIR200FIN": ("Virolahti", "FI"), "SUR400EST": ("Suurupi", "EE"), "TOR300EST": ("Toravere", "EE"),
}
ISO3_TO_2 = {"LTU": "LT", "LVA": "LV", "POL": "PL", "EST": "EE", "SWE": "SE", "FIN": "FI"}


# ---------------------------------------------------------------- RINEX parsing
def read_rinex_text(path: Path) -> str:
    raw = hatanaka.decompress(path.read_bytes())  # handles .gz and Hatanaka .crx
    return raw.decode("ascii", errors="replace")


def parse_header(lines):
    obs_types, pos, rec = {}, None, ""
    cur_sys = None
    for i, ln in enumerate(lines):
        label = ln[60:].strip()
        if label == "APPROX POSITION XYZ":
            pos = [float(x) for x in ln[:60].split()[:3]]
        elif label == "REC # / TYPE / VERS":
            rec = ln[20:40].strip()
        elif label == "SYS / # / OBS TYPES":
            if ln[0] != " ":
                cur_sys = ln[0]
                obs_types[cur_sys] = []
            obs_types[cur_sys] += ln[7:60].split()
        elif label == "END OF HEADER":
            return obs_types, pos, rec, i + 1
    raise ValueError("no END OF HEADER")


def parse_snr(path: Path):
    """Return dict with xyz, receiver, codes and per-band epoch Series (cn0 top-N mean, nsat)."""
    lines = read_rinex_text(path).splitlines()
    obs_types, xyz, rec, i = parse_header(lines)

    col = {}  # band -> (system, column index, code)
    for band, (sysc, codes) in BANDS.items():
        types = obs_types.get(sysc, [])
        for c in codes:
            if c in types:
                col[band] = (sysc, types.index(c), c)
                break

    times = []
    cn0 = {b: [] for b in col}
    nsat = {b: [] for b in col}
    n = len(lines)
    bad_epochs = 0
    while i < n:
        ln = lines[i]
        if not ln.startswith(">"):
            i += 1
            continue
        try:
            flag = int(ln[31:32] or 0)
            ns = int(ln[32:35])
        except ValueError:
            bad_epochs += 1
            i += 1
            continue
        if flag > 1:  # event records (header lines etc.), skip their lines
            i += 1 + ns
            continue
        sec = float(ln[18:29])
        # RINEX epochs are in GPS time (header TIME OF FIRST OBS ... GPS); UTC = GPS - 18 s (leap seconds 2017-)
        t = dt.datetime(int(ln[2:6]), int(ln[7:9]), int(ln[10:12]), int(ln[13:15]),
                        int(ln[16:18])) + dt.timedelta(seconds=sec - GPS_UTC_LEAP_S)
        vals = defaultdict(list)
        for k in range(1, ns + 1):
            if i + k >= n:
                break
            sl = lines[i + k]
            sysc = sl[0]
            for band, (bsys, idx, _) in col.items():
                if bsys != sysc:
                    continue
                if band in BAND_PRN and sl[:3] not in BAND_PRN[band]:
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
            v = vals[band]
            nsat[band].append(len(v))
            top = sorted(v, reverse=True)[:TOP_N]
            cn0[band].append(np.mean(top) if len(v) >= BAND_MIN_SATS.get(band, MIN_SATS_FOR_CN0) else np.nan)
        i += ns + 1

    idx = pd.DatetimeIndex(times, tz="UTC")
    return {
        "xyz": xyz, "receiver": rec, "codes": {b: col[b][2] for b in col},
        "cn0": {b: pd.Series(cn0[b], index=idx, dtype=float) for b in col},
        "nsat": {b: pd.Series(nsat[b], index=idx, dtype=float) for b in col},
        "bad_epochs": bad_epochs,
    }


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
def slot_baseline(s: pd.Series, period_s: float, step_min: int = STEP_MIN) -> pd.Series:
    """Median of the same time slot of a repeating period across all days (robust to events)."""
    if s.empty:
        return s
    secs = (s.index - s.index[0].normalize()).total_seconds()
    slot = ((secs % period_s) // (step_min * 60)).astype(int)
    med = s.groupby(slot).median()
    return pd.Series(med.reindex(slot).values, index=s.index)


# GPS geometry repeats every sidereal day. Galileo repeats only every 10 sidereal days; with
# 14 days of data that cannot be used, and on our stations sidereal-day slots fit Galileo as
# well as solar-day slots (robust SD ~0.7 dB-Hz both), so sidereal is used for all systems.
BASELINE_PERIOD = {"G": SIDEREAL_S, "E": SIDEREAL_S, "S": SIDEREAL_S}  # S = EGNOS (GEO, ~constant geometry)


def baselines(cn0: pd.DataFrame, nsat: pd.DataFrame, step_min: int):
    b = pd.DataFrame({k: slot_baseline(cn0[k], BASELINE_PERIOD[BANDS[k][0]], step_min) for k in cn0})
    nb = pd.DataFrame({k: slot_baseline(nsat[k], BASELINE_PERIOD[BANDS[k][0]], step_min) for k in nsat})
    return b, nb


def runs(flag: pd.Series, max_gap: int):
    """Contiguous True runs (allowing max_gap clean slots inside), as index lists."""
    out, cur, gap = [], [], 0
    for t, f in flag.items():
        if f:
            cur.append(t)
            gap = 0
        elif cur:
            gap += 1
            if gap > max_gap:
                out.append(cur)
                cur, gap = [], 0
    if cur:
        out.append(cur)
    return out


def band_status(drop_db, lost) -> str:
    if lost or (drop_db is not None and drop_db <= -DROP_UNRELIABLE):
        return "unreliable"
    if drop_db is not None and drop_db <= -DROP_DEGRADED:
        return "degraded"
    return "usable"


def verdict(status: dict) -> str:
    groups = defaultdict(list)
    for b in BANDS:
        if b in status:
            groups[status[b]].append(LABEL[b])
    parts = [f"{', '.join(groups[k])} {k}" for k in ("unreliable", "degraded", "usable") if groups[k]]
    return "; ".join(parts)


def find_events(station, cn0, base, nsat, nbase, step_min=DETECT_STEP_MIN):
    drop = cn0 - base
    min_sats = pd.Series({b: BAND_MIN_SATS.get(b, MIN_SATS_FOR_CN0) for b in nbase.columns})
    usable_band = nbase.ge(min_sats, axis=1)          # band normally tracked at this time
    lost = (nsat < LOST_FRACTION * nbase) & usable_band
    weak = (drop <= -DROP_UNRELIABLE) & usable_band
    flag = (lost | weak).any(axis=1)
    out = []
    for r in runs(flag, MERGE_GAP_MIN // step_min):
        dur = int((r[-1] - r[0]).total_seconds() / 60) + step_min
        if dur < MIN_EVENT_MIN:
            continue
        seg_drop = drop.loc[r[0]:r[-1]]
        seg_lost = lost.loc[r[0]:r[-1]]
        # drop_db = median drop over the event (typical), peak_drop_db = worst minute.
        # Band status uses the median so one noisy minute does not decide the verdict.
        drop_db, peak_db, status, lost_bands = {}, {}, {}, []
        for b in cn0.columns:
            if not usable_band.loc[r[0]:r[-1], b].any():
                continue
            d, pk = seg_drop[b].median(), seg_drop[b].min()
            d = None if pd.isna(d) else round(float(d), 1)
            peak_db[b] = None if pd.isna(pk) else round(float(pk), 1)
            is_lost = bool(seg_lost[b].any())
            drop_db[b] = d
            if is_lost:
                lost_bands.append(b)
            status[b] = band_status(d, is_lost)
        mags = [-v for v in peak_db.values() if v is not None]
        mag = max(mags, default=0)
        sev = "high" if (mag >= 15 or lost_bands) else "medium" if mag >= 10 else "low"
        out.append({
            "station_id": station,
            "start": r[0].strftime("%Y-%m-%dT%H:%M:%SZ"),
            "end": (r[-1] + pd.Timedelta(minutes=step_min)).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "duration_min": dur,
            "severity": sev,
            "drop_db": drop_db,
            "peak_drop_db": peak_db,
            "lost_lock": lost_bands,
            "status": status,
            "verdict": verdict(status),
        })
    return out


def clean(arr, nd=1):
    return [None if (v is None or (isinstance(v, float) and math.isnan(v))) else round(float(v), nd)
            for v in arr]


def load_station(sdir: Path):
    files = sorted(sdir.glob("*_MO.crx.gz"))
    cn0, nsat, info = defaultdict(list), defaultdict(list), {"xyz": None, "codes": {}, "receiver": ""}
    ok = 0
    for f in files:
        try:
            r = parse_snr(f)
        except Exception as e:  # noqa: BLE001
            print(f"  ! FAILED to parse {f.name}: {e}")
            continue
        ok += 1
        info["xyz"] = info["xyz"] or r["xyz"]
        info["receiver"] = r["receiver"] or info["receiver"]
        info["codes"].update(r["codes"])
        if r["bad_epochs"]:
            print(f"  ! {f.name}: {r['bad_epochs']} malformed epoch lines skipped")
        for b in r["cn0"]:
            cn0[b].append(r["cn0"][b])
            nsat[b].append(r["nsat"][b])
    print(f"  parsed {ok}/{len(files)} RINEX files (daily + hourly), receiver {info['receiver']}")
    if not cn0:
        return None
    cat = lambda parts: pd.DataFrame(  # noqa: E731
        {b: pd.concat(v).sort_index() for b, v in parts.items()}).pipe(lambda d: d[~d.index.duplicated()])
    c30, n30 = cat(cn0), cat(nsat)
    empty = [b for b in c30.columns if c30[b].notna().sum() == 0]  # in header but never tracked
    if empty:
        print(f"  note: {empty} listed in RINEX header but never tracked — dropped")
        c30, n30 = c30.drop(columns=empty), n30.drop(columns=empty)
    rs = lambda d, m: d.resample(f"{m}min").mean()  # noqa: E731
    return (rs(c30, STEP_MIN), rs(n30, STEP_MIN)), (rs(c30, DETECT_STEP_MIN), rs(n30, DETECT_STEP_MIN)), info


def main():
    DATA.mkdir(exist_ok=True)
    stations_geo, ts_out, all_events = [], {}, []
    station_dirs = sorted(p for p in RAW.glob("*") if p.is_dir() and any(p.glob("*_MO.crx.gz")))
    if not station_dirs:
        raise SystemExit("!!! No raw data in raw/ground — run ground/download.py first !!!")

    for sdir in station_dirs:
        st = sdir.name
        print(f"== {st}")
        loaded = load_station(sdir)
        if loaded is None:
            print(f"  ! {st}: no usable data — SKIPPED")
            continue
        (cn0, nsat), (cn0_1, nsat_1), info = loaded
        base, _ = baselines(cn0, nsat, STEP_MIN)
        base_1, nbase_1 = baselines(cn0_1, nsat_1, DETECT_STEP_MIN)
        missing = [b for b in BANDS if b not in cn0.columns]
        if missing:
            print(f"  note: no {missing} on this receiver")
        # count only UTC days with >= 12 h of data (the GPS->UTC shift leaves one stray epoch before day 1)
        days = int((cn0.notna().any(axis=1).groupby(cn0.index.normalize()).sum() >= 144).sum())
        if days < MIN_DAYS:
            # a median baseline from a few days is not robust -> would create false events
            print(f"  ! {st}: only {days} days of data (< {MIN_DAYS}) — NOT published until the download is complete")
            continue

        name, cc = STATION_META.get(st, (st[:4], ISO3_TO_2.get(st[-3:], st[-3:])))
        lon, lat = ecef_to_lonlat(*info["xyz"]) if info["xyz"] else (None, None)
        if lon is None:
            print(f"  ! {st}: no position in header — SKIPPED from map")
            continue
        stations_geo.append({
            "type": "Feature",
            "geometry": {"type": "Point", "coordinates": [round(lon, 5), round(lat, 5)]},
            "properties": {"station_id": st, "name": name, "country": cc, "source": "EUREF",
                           "receiver": info["receiver"],
                           "signals": [f"{b}:{info['codes'][b]}" for b in cn0.columns]},
        })
        ts_out[st] = {
            "t": [t.strftime("%Y-%m-%dT%H:%M:%SZ") for t in cn0.index],
            "cn0": {b: clean(cn0[b].values) for b in cn0.columns},
            "baseline": {b: clean(base[b].values) for b in base.columns},
            "nsat": {b: clean(nsat[b].values) for b in nsat.columns},
        }
        ev = find_events(st, cn0_1, base_1, nsat_1, nbase_1)
        print(f"  {days} days, {len(cn0)} slots, bands {list(cn0.columns)}, {len(ev)} events")
        all_events += ev

    (DATA / "ground_stations.geojson").write_text(json.dumps(
        {"type": "FeatureCollection", "features": stations_geo}))
    (DATA / "ground_timeseries.json").write_text(json.dumps(
        {"step_minutes": STEP_MIN, "stations": ts_out}, separators=(",", ":")))
    (DATA / "ground_events.json").write_text(json.dumps(all_events, indent=1))
    print(f"\nWROTE data/ground_*.json — {len(stations_geo)} stations, {len(all_events)} events")
    key = lambda e: (e["severity"] == "high", e["duration_min"], -min(  # noqa: E731
        [v for v in e["drop_db"].values() if v is not None], default=0))
    for e in sorted(all_events, key=key, reverse=True)[:8]:
        print(f"  TOP: {e['station_id']} {e['start']} {e['duration_min']} min {e['severity']}: {e['verdict']}")


if __name__ == "__main__":
    main()
