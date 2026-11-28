"""Galileo-only vs GPS-only position check at EUREF stations (RRT rule 1: "positioning can lie").

For each station and epoch we compute two independent single-point positions from broadcast ephemeris:
  GPS     : ionosphere-free L1/L2 code (C1C/C1W + C2W/C2X/C2L/C2S); broadcast clock refers to L1/L2
  Galileo : ionosphere-free E1/E5b code (C1C/C1X + C7Q/C7X/C7I); I/NAV clock refers to E1/E5b
Elevation mask 10°, Saastamoinen-type troposphere, iterative least squares (x, y, z, clock).
Both are compared with the station's marker position (RINEX header, ETRS89 — about 1 m from the broadcast
orbits' ITRF-type frame in 2026, so the absolute error includes that offset). Frame-independent measures are
reported too: scatter around the mean position, and the GPS–Galileo disagreement. On a normal day both should agree
to a few metres. A spoofed or heavily jammed constellation shows up as a large error or a GPS–Galileo
disagreement. This needs no extra hardware; Galileo OSNMA would add cryptographic proof.

Output: data/position_check.json (per station: error statistics per day, plus a 1-min series around
the Redzikowo event on 23 Nov 2026).
Usage:  python3 ground/position.py
"""
import datetime as dt
import gzip
import json
import math
import sys
from pathlib import Path

import hatanaka
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "raw"
DATA = ROOT / "data"
C = 299792458.0
MU = 3.986005e14          # GPS; Galileo uses 3.986004418e14 (difference negligible at this level)
MU_GAL = 3.986004418e14
OMEGA_E = 7.2921151467e-5
F_REL = -4.442807633e-10
FREQ = {"G": (1575.42e6, 1227.60e6), "E": (1575.42e6, 1207.14e6)}
CODES = {"G": (["C1C", "C1W"], ["C2W", "C2X", "C2L", "C2S"]), "E": (["C1C", "C1X"], ["C7Q", "C7X", "C7I"])}
EL_MASK = 10.0
GPS_EPOCH = dt.datetime(1980, 1, 6, tzinfo=dt.timezone.utc)

# fixed jobs: the Redzikowo event day (daily statistics + 30-s series around the event)
EVENT_JOBS = [("REDZ00POL", 327, 300, None), ("REDZ00POL", 327, 30, ("2026-11-23T10:51:00", "2026-11-23T11:57:00"))]
BRDC = "https://igs.bkg.bund.de/root_ftp/EUREF/BRDC/{y}/{doy:03d}/BRDC00WRD_R_{y}{doy:03d}0000_01D_MN.rnx.gz"


def jobs():
    """Every station with a daily file for yesterday (UTC), plus the event jobs."""
    y = dt.datetime.now(dt.timezone.utc).date() - dt.timedelta(days=1)
    doy = y.timetuple().tm_yday
    out = []
    for d in sorted((RAW / "ground").glob("*")):
        if d.is_dir() and any(d.glob(f"*_{y.year}{doy:03d}0000_01D_30S_MO.crx.gz")):
            out.append((d.name, doy, 300, None))
    return out + EVENT_JOBS


def ensure_nav(doy, year=2026):
    f = RAW / "nav" / f"BRDC00WRD_R_{year}{doy:03d}0000_01D_MN.rnx.gz"
    if not f.exists():
        import requests
        f.parent.mkdir(parents=True, exist_ok=True)
        r = requests.get(BRDC.format(y=year, doy=doy), timeout=120, headers={"User-Agent": "gnss-trust-lt-hackathon/0.1"})
        if r.status_code == 200:
            f.write_bytes(r.content)
            print(f"  ↓ broadcast ephemeris day {doy}")
        else:
            print(f"  ! broadcast ephemeris day {doy}: HTTP {r.status_code}")
    return f


def gps_sow(t):
    s = (t - GPS_EPOCH).total_seconds()
    return s % 604800, int(s // 604800)


def fnum(x):
    x = x.strip().replace("D", "E")
    return float(x) if x else 0.0


def read_nav(path):
    """Broadcast ephemerides for G and E from a RINEX 3 mixed nav file."""
    lines = gzip.open(path, "rt", errors="replace").read().splitlines()
    i = next(k for k, l in enumerate(lines) if "END OF HEADER" in l) + 1
    eph = {"G": {}, "E": {}}
    n = len(lines)
    while i < n:
        l = lines[i]
        sysc = l[:1]
        nlines = {"G": 8, "E": 8, "C": 8, "J": 8, "I": 8, "R": 4, "S": 4}.get(sysc, 1)
        if sysc in ("G", "E") and i + 7 < n:
            prn = l[:3]
            toc = dt.datetime(int(l[4:8]), int(l[9:11]), int(l[12:14]), int(l[15:17]), int(l[18:20]),
                              int(l[21:23]), tzinfo=dt.timezone.utc)
            v = [fnum(l[23:42]), fnum(l[42:61]), fnum(l[61:80])]
            for k in range(1, 8):
                ln = lines[i + k] + " " * 80
                v += [fnum(ln[4 + 19 * j: 23 + 19 * j]) for j in range(4)]
            e = dict(toc=toc, af0=v[0], af1=v[1], af2=v[2], iode=v[3], crs=v[4], dn=v[5], m0=v[6], cuc=v[7], e=v[8],
                     cus=v[9], sqa=v[10], toe=v[11], cic=v[12], om0=v[13], cis=v[14], i0=v[15], crc=v[16], w=v[17],
                     omd=v[18], idot=v[19], src=v[20], health=v[24])
            ok = e["health"] == 0 and e["sqa"] > 1000
            if sysc == "E":
                src = int(e["src"])
                ok = ok and bool(src & 0b101) and bool(src & 512)  # I/NAV with E5b/E1 clock
            if ok:
                eph[sysc].setdefault(prn, []).append(e)
        i += nlines
    return eph


def sat_pos(e, t_sow, sysc):
    mu = MU_GAL if sysc == "E" else MU
    a = e["sqa"] ** 2
    tk = t_sow - e["toe"]
    tk -= 604800 * round(tk / 604800)
    n = math.sqrt(mu / a ** 3) + e["dn"]
    M = e["m0"] + n * tk
    E = M
    for _ in range(10):
        E = M + e["e"] * math.sin(E)
    nu = math.atan2(math.sqrt(1 - e["e"] ** 2) * math.sin(E), math.cos(E) - e["e"])
    phi = nu + e["w"]
    du = e["cus"] * math.sin(2 * phi) + e["cuc"] * math.cos(2 * phi)
    dr = e["crs"] * math.sin(2 * phi) + e["crc"] * math.cos(2 * phi)
    di = e["cis"] * math.sin(2 * phi) + e["cic"] * math.cos(2 * phi)
    u, r, inc = phi + du, a * (1 - e["e"] * math.cos(E)) + dr, e["i0"] + di + e["idot"] * tk
    x, y = r * math.cos(u), r * math.sin(u)
    om = e["om0"] + (e["omd"] - OMEGA_E) * tk - OMEGA_E * e["toe"]
    X = x * math.cos(om) - y * math.cos(inc) * math.sin(om)
    Y = x * math.sin(om) + y * math.cos(inc) * math.cos(om)
    Z = y * math.sin(inc)
    toc_sow, _ = gps_sow(e["toc"])
    dtc = t_sow - toc_sow
    dtc -= 604800 * round(dtc / 604800)
    clk = e["af0"] + e["af1"] * dtc + e["af2"] * dtc ** 2 + F_REL * e["e"] * e["sqa"] * math.sin(E)
    return np.array([X, Y, Z]), clk


def pick(ephs, t_sow):
    best = None
    for e in ephs:
        d = abs(((t_sow - e["toe"]) + 302400) % 604800 - 302400)
        if best is None or d < best[0]:
            best = (d, e)
    return best[1] if best and best[0] < 4 * 3600 else None


def ecef_to_geo(p):
    x, y, z = p
    a, e2 = 6378137.0, 6.69437999014e-3
    lon = math.atan2(y, x)
    r = math.hypot(x, y)
    lat = math.atan2(z, r * (1 - e2))
    for _ in range(6):
        N = a / math.sqrt(1 - e2 * math.sin(lat) ** 2)
        h = r / math.cos(lat) - N
        lat = math.atan2(z, r * (1 - e2 * N / (N + h)))
    return lat, lon, h


def enu(dx, lat, lon):
    sl, cl, sp, cp = math.sin(lon), math.cos(lon), math.sin(lat), math.cos(lat)
    R = np.array([[-sl, cl, 0], [-sp * cl, -sp * sl, cp], [cp * cl, cp * sl, sp]])
    return R @ dx


def solve(obs, eph, sysc, t_sow, x0):
    """Iterative least squares with iono-free code; returns position or None."""
    f1, f2 = FREQ[sysc]
    meas = []
    for prn, (p1, p2) in obs.items():
        if prn not in eph[sysc]:
            continue
        e = pick(eph[sysc][prn], t_sow)
        if e is None:
            continue
        meas.append((prn, (f1 ** 2 * p1 - f2 ** 2 * p2) / (f1 ** 2 - f2 ** 2), e))
    x = np.array(x0, dtype=float)
    b = 0.0
    lat, lon, hgt = ecef_to_geo(x)
    for _ in range(8):
        H, res = [], []
        for prn, P, e in meas:
            tt = t_sow - P / C
            for _ in range(2):
                sp, clk = sat_pos(e, tt, sysc)
                tt = t_sow - P / C - clk
            rho0 = np.linalg.norm(sp - x)
            th = OMEGA_E * rho0 / C           # Earth rotation during signal flight
            sp = np.array([sp[0] * math.cos(th) + sp[1] * math.sin(th), -sp[0] * math.sin(th) + sp[1] * math.cos(th), sp[2]])
            d = sp - x
            rho = np.linalg.norm(d)
            u = enu(d / rho, lat, lon)
            el = math.asin(max(-1, min(1, u[2])))
            if math.degrees(el) < EL_MASK:
                continue
            trop = 2.3 * math.exp(-0.000116 * max(hgt, 0)) / math.sin(math.sqrt(el ** 2 + 0.0349 ** 2))
            res.append(P - (rho + b - C * clk + trop))
            H.append([-d[0] / rho, -d[1] / rho, -d[2] / rho, 1.0])
        if len(res) < 5:
            return None, len(res)
        H, res = np.array(H), np.array(res)
        dxx = np.linalg.lstsq(H, res, rcond=None)[0]
        x += dxx[:3]
        b += dxx[3]
        lat, lon, hgt = ecef_to_geo(x)
        if np.linalg.norm(dxx[:3]) < 1e-3:
            break
    resid = res - H @ np.linalg.lstsq(H, res, rcond=None)[0]
    if np.sqrt(np.mean(resid ** 2)) > 30:       # gross outlier in the fit
        return None, len(res)
    return x, len(res)


def read_obs(path, step, window):
    txt = hatanaka.decompress(path.read_bytes()).decode("ascii", "replace").splitlines()
    types, ref, i = {}, None, 0
    cur = None
    for i, l in enumerate(txt):
        lab = l[60:].strip()
        if lab == "APPROX POSITION XYZ":
            ref = np.array([float(v) for v in l[:60].split()[:3]])
        elif lab == "SYS / # / OBS TYPES":
            if l[0] != " ":
                cur = l[0]
                types[cur] = []
            types[cur] += l[7:60].split()
        elif lab == "END OF HEADER":
            break
    col = {}
    for s in ("G", "E"):
        t = types.get(s, [])
        c1 = next((t.index(c) for c in CODES[s][0] if c in t), None)
        c2 = next((t.index(c) for c in CODES[s][1] if c in t), None)
        if c1 is not None and c2 is not None:
            col[s] = (c1, c2)
    w0 = dt.datetime.fromisoformat(window[0]).replace(tzinfo=dt.timezone.utc) if window else None
    w1 = dt.datetime.fromisoformat(window[1]).replace(tzinfo=dt.timezone.utc) if window else None
    epochs = []
    k, n = i + 1, len(txt)
    while k < n:
        l = txt[k]
        if not l.startswith(">"):
            k += 1
            continue
        ns = int(l[32:35])
        if int(l[31:32] or 0) > 1:
            k += 1 + ns
            continue
        sec = float(l[18:29])
        t = dt.datetime(int(l[2:6]), int(l[7:9]), int(l[10:12]), int(l[13:15]), int(l[16:18]), tzinfo=dt.timezone.utc) \
            + dt.timedelta(seconds=sec)
        tod = t.hour * 3600 + t.minute * 60 + t.second
        use = tod % step == 0 and (not window or w0 <= t < w1)
        if use:
            obs = {"G": {}, "E": {}}
            for sl in txt[k + 1: k + 1 + ns]:
                s = sl[0]
                if s not in col:
                    continue
                f = [sl[3 + 16 * j: 17 + 16 * j].strip() for j in col[s]]
                if all(f):
                    obs[s][sl[:3]] = (float(f[0]), float(f[1]))
            epochs.append((t, obs))
        k += 1 + ns
    return ref, epochs


def stats(errs):
    """Error vs the station marker (includes a ~1 m ETRS89-vs-ITRF frame offset, audit 28 Nov) and the
    frame-independent scatter around the mean position (precision)."""
    if not errs:
        return None
    E = np.array(errs)
    h = np.hypot(E[:, 0], E[:, 1])
    v = np.abs(E[:, 2])
    m = E.mean(axis=0)
    hs = np.hypot(E[:, 0] - m[0], E[:, 1] - m[1])
    return {"n": len(errs), "horiz_median_m": round(float(np.median(h)), 2), "horiz_p95_m": round(float(np.percentile(h, 95)), 2),
            "vert_median_m": round(float(np.median(v)), 2), "vert_p95_m": round(float(np.percentile(v, 95)), 2),
            "mean_offset_en_m": [round(float(m[0]), 2), round(float(m[1]), 2)],
            "scatter_horiz_median_m": round(float(np.median(hs)), 2), "scatter_horiz_p95_m": round(float(np.percentile(hs, 95)), 2)}


def main():
    out = {"method": __doc__.split("\n\n")[1].strip(), "stations": {}, "event_series": {}}
    for st, doy, step, window in jobs():
        obsf = next((RAW / "ground" / st).glob(f"{st}_*_2026{doy:03d}0000_01D_30S_MO.crx.gz"), None)
        navf = ensure_nav(doy)
        if obsf is None or not navf.exists():
            print(f"  ! {st} day {doy}: missing obs or nav — skipped")
            continue
        eph = read_nav(navf)
        ref, epochs = read_obs(obsf, step, window)
        lat, lon, _ = ecef_to_geo(ref)
        res = {"G": [], "E": []}
        series = []
        for t, obs in epochs:
            sow, _ = gps_sow(t)
            row = {"t": (t - dt.timedelta(seconds=18)).strftime("%Y-%m-%dT%H:%M:%SZ")}  # GPS time -> UTC label
            pos = {}
            for s in ("G", "E"):
                x, nsat = solve(obs[s], eph, s, sow, ref)
                row[f"n_{s}"] = nsat
                if x is not None:
                    d = enu(x - ref, lat, lon)
                    res[s].append(d)
                    pos[s] = x
                    row[f"h_{s}"] = round(math.hypot(d[0], d[1]), 2)
                    row[f"v_{s}"] = round(float(d[2]), 2)
            if "G" in pos and "E" in pos:
                dd = enu(pos["G"] - pos["E"], lat, lon)
                row["h_GPS_vs_GAL"] = round(math.hypot(dd[0], dd[1]), 2)
            series.append(row)
        diff = [r["h_GPS_vs_GAL"] for r in series if "h_GPS_vs_GAL" in r]
        key = f"{doy}" + ("_event" if window else "")
        rec = {"gps": stats(res["G"]), "galileo": stats(res["E"]), "epochs": len(epochs), "step_s": step,
               "gps_vs_galileo_horiz_median_m": round(float(np.median(diff)), 2) if diff else None,
               "gps_vs_galileo_horiz_p95_m": round(float(np.percentile(diff, 95)), 2) if diff else None}
        if rec["gps"] is None and rec["galileo"] is None:
            print(f"  ! {st} day {doy}: no position solution (missing dual-frequency codes?)")
            continue
        out["stations"].setdefault(st, {})[key] = rec
        if window:
            out["event_series"][st] = series
        g, e = rec["gps"] or {}, rec["galileo"] or {}
        print(f"  {st} day {doy}{' event window' if window else ''}: GPS h50 {g.get('horiz_median_m')} m h95 {g.get('horiz_p95_m')} m | "
              f"GAL h50 {e.get('horiz_median_m')} m h95 {e.get('horiz_p95_m')} m | GPS-GAL h50 {rec['gps_vs_galileo_horiz_median_m']} m "
              f"({len(res['G'])}/{len(res['E'])} of {len(epochs)} epochs)")
    (DATA / "position_check.json").write_text(json.dumps(out, separators=(",", ":")))
    print("WROTE data/position_check.json")


if __name__ == "__main__":
    sys.exit(main())
