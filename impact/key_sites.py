"""Key sites in Lithuania from OpenStreetMap (Overpass API) -> data/key_sites.geojson.

Airports with an IATA code, the Klaipeda seaport (OSM way 183315136, port authority), and all
places tagged place=city or place=town (towns are searchable, not drawn on the map).
Each site gets the H3 res-4 cell it lies in (property `h3`), so the dashboard can look up
air interference and the nearest ground station for a search like "Klaipeda".

Usage:  python3 impact/key_sites.py      (run once; OSM data does not change during the demo)
"""
import json
import sys
from pathlib import Path

import h3
import requests

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "key_sites.geojson"
OVERPASS = ["https://overpass-api.de/api/interpreter", "https://overpass.kumi.systems/api/interpreter"]
QUERY = """
[out:json][timeout:90];
area["ISO3166-1"="LT"][admin_level=2]->.lt;
(
  nwr["aeroway"="aerodrome"]["iata"](area.lt);
  way(183315136);  // Klaipedos valstybinio juru uosto direkcija (port authority) — the seaport
                   // itself has no port/harbour polygon in OSM (checked 28 Nov), so its authority
                   // building marks "Klaipeda seaport"
  node["place"="city"](area.lt);
  node["place"="town"](area.lt);
);
out center tags;
"""


def main():
    data = None
    for url in OVERPASS:
        try:
            r = requests.post(url, data={"data": QUERY}, timeout=120,
                              headers={"User-Agent": "gnss-trust-lt-hackathon/0.1"})
            r.raise_for_status()
            data = r.json()
            print(f"✓ Overpass {url}: {len(data['elements'])} elements")
            break
        except Exception as e:  # noqa: BLE001
            print(f"! Overpass {url} failed: {e}")
    if data is None:
        sys.exit("!!! Overpass unreachable — key_sites.geojson NOT written !!!")

    feats, seen = [], set()
    for el in data["elements"]:
        t = el.get("tags", {})
        lat = el.get("lat") or el.get("center", {}).get("lat")
        lon = el.get("lon") or el.get("center", {}).get("lon")
        if lat is None:
            continue
        if t.get("aeroway") == "aerodrome":
            typ, name = "airport", f"{t.get('name:en') or t.get('name')} ({t['iata']})"
        elif t.get("place") in ("city", "town"):
            typ, name = t["place"], t.get("name")
        else:
            typ, name = "port", "Klaipėda seaport"
        key = (typ, name if typ != "port" else "port")
        if not name or key in seen:   # keep one feature for the port (several OSM objects)
            continue
        seen.add(key)
        props = {"name": name, "type": typ, "h3": h3.latlng_to_cell(lat, lon, 4),
                 "osm": f"{el['type']}/{el['id']}"}
        if t.get("population"):
            props["population_osm"] = t["population"]
        if t.get("name:en") and t.get("name:en") != name:
            props["name_en"] = t["name:en"]
        feats.append({"type": "Feature", "geometry": {"type": "Point", "coordinates": [round(lon, 5), round(lat, 5)]},
                      "properties": props})
    OUT.write_text(json.dumps({"type": "FeatureCollection", "features": feats,
                               "source": "© OpenStreetMap contributors (ODbL), via Overpass API"}, ensure_ascii=False, indent=1))
    for f in feats:
        print(f"  {f['properties']['type']:8s} {f['properties']['name']}  {f['geometry']['coordinates']}")
    print(f"WROTE {OUT.relative_to(ROOT)} ({len(feats)} sites)")


if __name__ == "__main__":
    main()
