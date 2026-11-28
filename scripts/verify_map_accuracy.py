#!/usr/bin/env python3
# Usage (repo root): python3 scripts/verify_map_accuracy.py — independent recount of the map data (see docs/NEXT_FEATURES_PLAN.md)
"""Independent accuracy checks of what the map shows (separate code path from the pipeline)."""
import json, glob, random, math, datetime as dt, sys
from collections import defaultdict
random.seed(1)
D = lambda n: json.load(open('data/' + n))
grid, air, imp, gst, sites = D('hex_grid.geojson'), D('air_timeseries.json'), D('impact.json'), D('ground_stations.geojson'), D('key_sites.geojson')
poly = {f['properties']['h3']: f['geometry']['coordinates'][0] for f in grid['features']}

def pip(lon, lat, ring):  # ray casting point-in-polygon on the GeoJSON ring the map draws
    ins = False
    for (x1, y1), (x2, y2) in zip(ring, ring[1:]):
        if (y1 > lat) != (y2 > lat) and lon < (x2 - x1) * (lat - y1) / (y2 - y1) + x1:
            ins = not ins
    return ins

# 1) independent recount of cell-hours from raw: own filters written from the documented rules
recs = [json.loads(l) for f in sorted(glob.glob('raw/adsb_live/*.jsonl')) for l in open(f)]
ever_good, cat = defaultdict(bool), {}
for r in recs:
    for a in r['ac']:
        if a.get('category'): cat[a['hex']] = a['category']
        if a.get('nac_p') is not None and a['nac_p'] >= 8: ever_good[a['hex']] = True
cells = defaultdict(dict)
alts = defaultdict(dict)
miss_poly = tot = 0
for r in recs:
    t = dt.datetime.fromisoformat(r['t'].replace('Z', '+00:00'))
    for a in r['ac']:
        if a.get('type') not in ('adsb_icao', 'adsr_icao') or (a.get('version') or 0) < 1: continue
        if not isinstance(a.get('alt_baro'), (int, float)) or 'lat' not in a or a.get('seen_pos', 99) > 30: continue
        if not ever_good[a['hex']] and cat.get(a['hex']) not in ('A2', 'A3', 'A4', 'A5'): continue
        hit = [c for c, ring in poly.items() if pip(a['lon'], a['lat'], ring)]
        tot += 1
        if not hit:
            if 16.6 < a['lon'] < 28.4 and 51.6 < a['lat'] < 59.4: miss_poly += 1
            continue
        h = (t - dt.timedelta(seconds=a['seen_pos'])).strftime('%Y-%m-%dT%H:00:00Z')
        bad = a['nac_p'] < 8 if a.get('nac_p') is not None else (a.get('nic') is not None and a['nic'] < 7)
        cells[(hit[0], h)][a['hex']] = cells[(hit[0], h)].get(a['hex'], False) or bad
        al = alts[(hit[0], h)].setdefault(a['hex'], [None, None])
        if bad: al[0] = a['alt_baro'] if al[0] is None else min(al[0], a['alt_baro'])
        al[1] = a['alt_baro'] if al[1] is None else min(al[1], a['alt_baro'])
hi = {h: i for i, h in enumerate(air['hours'])}
agree = diff = 0; worst = []
for (c, h), acs in cells.items():
    if h not in hi: continue
    n = len(acs); p = round(max(0.0, 100 * (sum(acs.values()) - 1) / n), 1) if n >= 3 else None
    v = air['cells'][c]
    if v['n'][hi[h]] == n and v['pct'][hi[h]] == p: agree += 1
    else: diff += 1; worst.append((c, h, n, p, v['n'][hi[h]], v['pct'][hi[h]]))
from collections import Counter as _C

print(f'1) AIR cell-hours recomputed independently (point-in-polygon on map geometry): {agree} identical, {diff} different')
for w in worst[:5]: print('   diff', w)
print('   diff hours:', dict(_C(w[1] for w in worst)))
print(f'   aircraft fixes inside region but in no drawn polygon (gaps): {miss_poly} of {tot}')

# 1b) interference altitude floor + healthy aircraft below it, recomputed independently
fa = fd = 0; fdiff = []
for (c, h), acs in cells.items():
    if h not in hi: continue
    al = alts[(c, h)]
    lows = [v[0] for hx, v in al.items() if acs.get(hx) and v[0] is not None]
    floor = min(lows) if lows else None
    okb = sum(1 for hx, v in al.items() if not acs.get(hx) and v[1] is not None and v[1] < floor) if lows else None
    v = air['cells'][c]
    if v.get('alt_bad_min', [None])[hi[h]] == floor and v.get('ok_below', [None])[hi[h]] == okb: fa += 1
    else: fd += 1; fdiff.append((c, h, floor, okb, v.get('alt_bad_min', [None])[hi[h]], v.get('ok_below', [None])[hi[h]]))
print(f'1b) altitude floor / ok_below recomputed independently: {fa} identical, {fd} different', fdiff[:3])

# 2) station markers vs RINEX header position (map uses header XYZ)
known = {'VLNS00LTU': (25.2987, 54.6531), 'REDZ00POL': (17.1175, 54.4724)}  # from RINEX headers (APPROX POSITION)
for f in gst['features']:
    p = f['properties']; lon, lat = f['geometry']['coordinates']
    if p['station_id'] in known:
        kl, kb = known[p['station_id']]
        print(f"2) station {p['station_id']} map {lon:.4f},{lat:.4f} vs ref {kl},{kb}: {111*math.hypot((lon-kl)*math.cos(math.radians(lat)), lat-kb)*1000:.0f} m")

# 3) key sites: airport reference points (published AIP ARP, rounded) vs map
arp = {'Vilnius International Airport (VNO)': (25.2858, 54.6341), 'Kaunas International Airport (KUN)': (24.0848, 54.9639),
       'Palanga International Airport (PLQ)': (21.0939, 55.9732)}
for f in sites['features']:
    n = f['properties']['name']
    if n in arp:
        lon, lat = f['geometry']['coordinates']; kl, kb = arp[n]
        print(f"3) {n}: {111*math.hypot((lon-kl)*math.cos(math.radians(lat)), lat-kb):.2f} km from published ARP")

# 4) population sanity: cells around Vilnius vs official Vilnius city (~0.6 M) and county (~0.85 M)
vil = [c for c, ring in poly.items() if pip(25.28, 54.687, ring)][0]
print(f"4) population of the H3 cell containing central Vilnius: {imp['cells'][vil]['population']:,} (cell ≈ 1,770 km²)")
lt_cells = [c for c in poly if imp['cells'][c].get('lt_focus')]
print(f"   built-up share in LT focus box: {100*sum(imp['cells'][c]['built_up_ha'] for c in lt_cells)/sum(1770*100 for c in lt_cells):.2f} %")

# 5) cell area / count sanity
lat0 = 55; areas = []
for c, ring in list(poly.items())[:50]:
    a = 0
    for (x1, y1), (x2, y2) in zip(ring, ring[1:]): a += (x1*y2 - x2*y1)
    areas.append(abs(a)/2 * 111.32**2 * math.cos(math.radians(lat0)))
print(f"5) hexagon area on map: {min(areas):.0f}–{max(areas):.0f} km² (H3 res 4 nominal ≈ 1,770 km²)")
