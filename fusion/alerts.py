"""Machine-readable outputs for integrators (B2G / B2B): CAP 1.2 alerts, an RSS feed and a place API.

  data/alerts/cap/<id>.xml   one OASIS CAP 1.2 alert per event of the last 24 h (severity medium/high,
                             plus all spoofing events); area = the event's H3 cells as polygons
  data/alerts.rss            RSS 2.0 feed of the same alerts (newest first)
  data/api/places.json       per key place: air situation within 40 km over the last 24 h, nearest ground
                             station status per band, Copernicus exposure of the place's cell

CAP status is "Test": these are research outputs, not official warnings (stated in every alert).
Alert identifiers are stable hashes of the event content (event_id numbers change between refreshes).

Usage:  python3 fusion/alerts.py
"""
import datetime as dt
import hashlib
import json
import math
from pathlib import Path
from xml.sax.saxutils import escape

import h3

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
SITE = "https://ismayil-sultanli.github.io/gnss-trust-lt"
SENDER = "gnss-trust-lt@users.noreply.github.com"
PLACE_KM = 40.0
LABEL = {"GPS_L1": "GPS L1", "GPS_L2": "GPS L2", "GPS_L5": "GPS L5", "GAL_E1": "Galileo E1",
         "GAL_E5a": "Galileo E5a", "GAL_E5b": "Galileo E5b", "GAL_E6": "Galileo E6", "EGNOS_L1": "EGNOS L1"}


def t(s):
    return dt.datetime.fromisoformat(s.replace("Z", "+00:00"))


def capt(d):
    return d.strftime("%Y-%m-%dT%H:%M:%S-00:00")  # CAP 1.2: UTC must be written as "-00:00"


def km(lat1, lon1, lat2, lon2):
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2
    return 2 * 6371.0088 * math.asin(math.sqrt(a))


def stable_id(e):
    key = json.dumps([e.get("source"), e.get("type"), e["start"], sorted(e.get("h3") or []), e.get("station_id")])
    return "GTL-" + hashlib.sha1(key.encode()).hexdigest()[:16]


def cap_xml(e, now):
    ident = stable_id(e)
    sev = {"high": "Severe", "medium": "Moderate", "low": "Minor"}[e["severity"]]
    spoof = e.get("type") == "spoofing"
    event = "Possible GNSS spoofing" if spoof else "GNSS interference"
    cert = "Possible" if spoof else "Observed"
    polys = []
    for c in (e.get("h3") or [])[:20]:
        ring = [(la, lo) for la, lo in h3.cell_to_boundary(c)]
        ring.append(ring[0])
        polys.append(" ".join(f"{la:.4f},{lo:.4f}" for la, lo in ring))
    area = "".join(f"<polygon>{p}</polygon>" for p in polys)
    desc = (f"{e['verdict']} Source: {e['source']} data (GNSS Trust LT). "
            "Research output of the CASSINI Hackathon project GNSS Trust LT — NOT an official warning.")
    return ident, f"""<?xml version="1.0" encoding="UTF-8"?>
<alert xmlns="urn:oasis:names:tc:emergency:cap:1.2">
  <identifier>{ident}</identifier>
  <sender>{SENDER}</sender>
  <sent>{capt(now)}</sent>
  <status>Test</status>
  <msgType>Alert</msgType>
  <scope>Public</scope>
  <note>Not an official warning. Real open data (ADS-B, EUREF RINEX), automated analysis.</note>
  <info>
    <language>en-GB</language>
    <category>Infra</category>
    <category>Transport</category>
    <event>{event}</event>
    <urgency>{"Immediate" if t(e["end"]) > now else "Past"}</urgency>
    <severity>{sev}</severity>
    <certainty>{cert}</certainty>
    <effective>{capt(t(e["start"]))}</effective>
    <expires>{capt(t(e["end"]) + dt.timedelta(hours=1))}</expires>
    <senderName>GNSS Trust LT</senderName>
    <headline>{escape(event)} {t(e["start"]):%Y-%m-%d %H:%M} UTC</headline>
    <description>{escape(desc)}</description>
    <instruction>{escape("Do not rely on satellite positioning alone in this area; cross-check with other means. " + ("Treat reported positions as possibly false." if spoof else "Prefer receivers that can use Galileo E5a/E5b or GPS L5."))}</instruction>
    <web>{SITE}/web/#event={"spoofing" if spoof else e.get("event_id", "")}</web>
    <area>
      <areaDesc>{escape("H3 cells " + ", ".join((e.get("h3") or [])[:5]) + (" …" if len(e.get("h3") or []) > 5 else ""))}</areaDesc>
      {area}
    </area>
  </info>
</alert>
"""


def main():
    now = dt.datetime.now(dt.timezone.utc)
    ev = json.loads((DATA / "events.json").read_text())
    recent = [e for e in ev if t(e["end"]) > now - dt.timedelta(hours=24)
              and (e["severity"] in ("medium", "high") or e.get("type") == "spoofing")]
    cap_dir = DATA / "alerts" / "cap"
    cap_dir.mkdir(parents=True, exist_ok=True)
    keep = set()
    items = []
    for e in sorted(recent, key=lambda e: e["start"], reverse=True):
        ident, xml = cap_xml(e, now)
        (cap_dir / f"{ident}.xml").write_text(xml)
        keep.add(f"{ident}.xml")
        items.append(f"""    <item>
      <title>{escape(("Possible GNSS spoofing" if e.get("type") == "spoofing" else "GNSS interference") + f" — {e['severity']} — {t(e['start']):%Y-%m-%d %H:%M} UTC")}</title>
      <link>{SITE}/data/alerts/cap/{ident}.xml</link>
      <guid isPermaLink="false">{ident}</guid>
      <pubDate>{t(e['start']).strftime('%a, %d %b %Y %H:%M:%S +0000')}</pubDate>
      <description>{escape(e['verdict'])}</description>
    </item>""")
    for old in cap_dir.glob("*.xml"):
        if old.name not in keep:
            old.unlink()
    (DATA / "alerts.rss").write_text(f"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0">
  <channel>
    <title>GNSS Trust LT — interference alerts (last 24 h)</title>
    <link>{SITE}/</link>
    <description>Automated GNSS interference and possible-spoofing alerts around Lithuania from open data. Not official warnings.</description>
    <lastBuildDate>{now.strftime('%a, %d %b %Y %H:%M:%S +0000')}</lastBuildDate>
{chr(10).join(items)}
  </channel>
</rss>
""")

    # ---------------- place API
    air = json.loads((DATA / "air_timeseries.json").read_text())
    grid = json.loads((DATA / "hex_grid.geojson").read_text())
    centers = {f["properties"]["h3"]: f["properties"]["center"] for f in grid["features"]}
    sites = json.loads((DATA / "key_sites.geojson").read_text())
    gst = json.loads((DATA / "ground_stations.geojson").read_text())
    gts = json.loads((DATA / "ground_timeseries.json").read_text())["stations"]
    imp = json.loads((DATA / "impact.json").read_text())["cells"]
    hours = air["hours"]
    last = len(hours) - 1
    window = range(max(0, last - 23), last + 1)
    red = air["thresholds"]["red"]
    places = []
    for f in sites["features"]:
        lon, lat = f["geometry"]["coordinates"]
        near = [c for c, (clo, cla) in centers.items() if km(lat, lon, cla, clo) <= PLACE_KM]
        red_h = data_h = spoof = seen = bad = 0
        for i in window:
            any_d = any_r = False
            for c in near:
                v = air["cells"][c]
                if v["pct"][i] is not None:
                    any_d = True
                    any_r |= v["pct"][i] >= red
                spoof += (v.get("spoof") or [0] * len(hours))[i] or 0
                seen += v["n"][i]
                bad += (v.get("bad") or [0] * len(hours))[i] or 0
            data_h += any_d
            red_h += any_r
        st = min(gst["features"], key=lambda s: km(lat, lon, s["geometry"]["coordinates"][1], s["geometry"]["coordinates"][0]))
        sid = st["properties"]["station_id"]
        s = gts[sid]
        # latest hour with data: mean drop per band over its 12 five-minute slots
        bands = {}
        for b, vals in s["cn0"].items():
            base = s["baseline"][b]
            d = [vals[i] - base[i] for i in range(len(vals) - 12, len(vals)) if vals[i] is not None and base[i] is not None]
            if d:
                m = sum(d) / len(d)
                bands[b] = {"drop_db": round(m, 1), "status": "unreliable" if m <= -6 else "degraded" if m <= -3 else "usable"}
        cell = imp.get(f["properties"]["h3"], {})
        places.append({
            "name": f["properties"]["name"], "type": f["properties"]["type"], "lon": lon, "lat": lat,
            "air_24h": {"window_utc": [hours[window[0]], hours[last]], "hours_with_data": data_h,
                        "hours_with_interference": red_h, "aircraft_hours": seen, "degraded_aircraft_hours": bad,
                        "spoof_jumps": spoof, "radius_km": PLACE_KM},
            "ground": {"station_id": sid, "name": st["properties"]["name"],
                       "distance_km": round(km(lat, lon, st["geometry"]["coordinates"][1], st["geometry"]["coordinates"][0]), 1),
                       "as_of_utc": s["t"][-12], "bands": bands},
            "exposure": {k: cell.get(k) for k in ("population", "cropland_ha", "built_up_ha", "forest_ha")},
        })
    api = DATA / "api"
    api.mkdir(exist_ok=True)
    (api / "places.json").write_text(json.dumps({
        "generated_utc": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "doc": f"{SITE}/ — fields: air_24h (aircraft within radius_km, last 24 h of live data), ground (nearest EUREF "
               "station, mean C/N0 drop vs its baseline in the latest published hour), exposure (Copernicus).",
        "places": places}, ensure_ascii=False, separators=(",", ":")))
    print(f"CAP alerts: {len(keep)} · RSS items: {len(items)} · places: {len(places)}")
    print("WROTE data/alerts/cap/*.xml, data/alerts.rss, data/api/places.json")


if __name__ == "__main__":
    main()
