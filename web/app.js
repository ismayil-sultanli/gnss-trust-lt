/* GNSS Trust LT dashboard — reads only real files from ../data/ (no build step).
   Missing or stale data is shown loudly (RRT rule 4), never hidden or invented. */
"use strict";

const DATA = "../data/";
const HOUR = 3600e3;
const DROP_UNRELIABLE = 6, DROP_DEGRADED = 3;     // same thresholds as ground/process.py
const AIR_STALE_MIN = 90, GROUND_STALE_MIN = 180;

const BAND_LABEL = { GPS_L1: "GPS L1", GPS_L2: "GPS L2", GPS_L5: "GPS L5", GAL_E1: "Galileo E1",
  GAL_E5a: "Galileo E5a", GAL_E5b: "Galileo E5b", GAL_E6: "Galileo E6", EGNOS_L1: "EGNOS L1" };
const BAND_ORDER = ["GPS_L1", "GPS_L2", "GPS_L5", "GAL_E1", "GAL_E5a", "GAL_E5b", "GAL_E6", "EGNOS_L1"];
// Fixed colour per band (entity), validated categorical order; hidden-by-default bands toggle via legend.
const BAND_STYLE = {
  GPS_L1: { color: "#2a78d6", show: true }, GAL_E1: { color: "#eb6834", show: true },
  GAL_E5a: { color: "#1baf7a", show: true }, GPS_L5: { color: "#eda100", show: true },
  GPS_L2: { color: "#e87ba4", show: false }, GAL_E5b: { color: "#008300", show: false },
  GAL_E6: { color: "#6250d6", show: false }, EGNOS_L1: { color: "#e34948", show: true },
};
const STATUS_COLOR = { usable: "#0ca30c", degraded: "#fab219", unreliable: "#d03b3b", none: "#b9b8b2" };
const STATUS_RANK = { none: -1, usable: 0, degraded: 1, unreliable: 2 };

const S = { hours: [], idx: 0, air: null, airIdx: new Map(), grid: null, gst: null, gts: null,
  events: [], eventsSource: null, impact: null, sites: null, station: null, chart: null, timer: null };

const $ = (id) => document.getElementById(id);
const fmt = (ms) => new Date(ms).toISOString().slice(0, 16).replace("T", " ");
// Lithuanian local time (EET/EEST) for non-expert users; UTC stays the reference
const fmtLT = (ms) => new Intl.DateTimeFormat(typeof LANG !== "undefined" && LANG === "lt" ? "lt-LT" : "en-GB", { timeZone: "Europe/Vilnius", day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit", hour12: false }).format(new Date(ms));
const fmtDay = (ms) => new Date(ms).toISOString().slice(5, 16).replace("T", " ");
const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const n0 = (x) => Math.round(x).toLocaleString("en-US");
const nC = (x) => (Math.abs(x) >= 1e5 ? new Intl.NumberFormat("en", { notation: "compact", maximumFractionDigits: 2 }).format(x) : n0(x));

function alertMsg(text) {
  const d = document.createElement("div");
  d.textContent = text;
  $("alerts").appendChild(d);
}

async function load(name) {
  try {
    const r = await fetch(DATA + name, { cache: "no-cache" });
    if (!r.ok) return { missing: true, status: r.status };
    const cachedAt = r.headers.get("X-GTL-Cached-At");
    if (cachedAt && (!S.fromCache || cachedAt < S.fromCache)) S.fromCache = cachedAt;
    return { data: await r.json() };
  } catch (e) {
    return { missing: true, error: e.message };
  }
}

// ------------------------------------------------------------------ ground helpers
function groundIndex(st) {
  // station -> {t0, step} to find 5-min slots quickly (t is a regular 5-min grid)
  const s = S.gts.stations[st];
  if (!s || !s.t.length) return null;
  if (!s._t0) { s._t0 = Date.parse(s.t[0]); s._tN = Date.parse(s.t[s.t.length - 1]); }
  return s;
}

function bandStatus(drop) {
  if (drop == null) return "none";
  if (drop <= -DROP_UNRELIABLE) return "unreliable";
  if (drop <= -DROP_DEGRADED) return "degraded";
  return "usable";
}

function verdictText(status) {
  const groups = { unreliable: [], degraded: [], usable: [] };
  for (const b of BAND_ORDER) if (status[b] && groups[status[b]]) groups[status[b]].push(BAND_LABEL[b]);
  if (LANG === "lt") return ["unreliable", "degraded", "usable"].filter((k) => groups[k].length)
    .map((k) => `${T("grp_" + k)}: ${groups[k].join(", ")}`).join("; ").replace(/^./, (c) => c.toUpperCase());
  return ["unreliable", "degraded", "usable"].filter((k) => groups[k].length)
    .map((k) => `${groups[k].join(", ")} ${k}`).join("; ");
}

function eventsAt(st, h) {
  // only events measured AT this station (ground / both), not air events that merely name it as nearest
  return S.events.filter((e) => e.station_id === st && e.source !== "air" &&
    Date.parse(e.start) < h + HOUR && Date.parse(e.end) > h)
    .map((e) => e.status ? e : { ...e, status: Object.fromEntries(Object.entries(e.drop_db || {}).map(([b, d]) => [b, bandStatus(d)])) });
}

/** Status of a station for hour h: a detected event wins (1-min detection); otherwise hourly mean drop. */
function stationStatus(st, h) {
  const ev = eventsAt(st, h);
  if (ev.length) {
    const e = ev.reduce((a, b) => (Object.values(b.status || {}).filter((x) => x === "unreliable").length >
      Object.values(a.status || {}).filter((x) => x === "unreliable").length ? b : a));
    const worst = Object.values(e.status || {}).reduce((a, b) => (STATUS_RANK[b] > STATUS_RANK[a] ? b : a), "usable");
    return { status: worst, bands: e.status, drops: e.drop_db, verdict: verdictText(e.status), event: e };
  }
  const s = groundIndex(st);
  // EUREF hourly files arrive 1–2 h late: for the newest hours use the latest published hour, labelled "as of"
  const lag = s && h > s._tN - 55 * 60e3 && h - s._tN <= 3 * HOUR;
  if (!s || h < s._t0 || (h > s._tN && !lag)) return { status: "none", bands: {}, drops: {}, verdict: T("no_ground") };
  const hh = lag ? Math.min(h, Math.floor((s._tN - 55 * 60e3) / HOUR) * HOUR) : h;
  const i0 = Math.round((hh - s._t0) / (5 * 60e3));
  const bands = {}, drops = {};
  let any = false;
  for (const b of Object.keys(s.cn0)) {
    let sum = 0, n = 0;
    for (let i = i0; i < i0 + 12 && i < s.t.length; i++) {
      const c = s.cn0[b][i], base = s.baseline[b] && s.baseline[b][i];
      if (c != null && base != null) { sum += c - base; n++; }
    }
    if (n) { any = true; drops[b] = Math.round((sum / n) * 10) / 10; bands[b] = bandStatus(drops[b]); }
  }
  if (!any) return { status: "none", bands: {}, drops: {}, verdict: T("no_ground") };
  const worst = Object.values(bands).reduce((a, b) => (STATUS_RANK[b] > STATUS_RANK[a] ? b : a), "usable");
  return { status: worst, bands, drops, verdict: verdictText(bands) + (hh !== h ? ` (latest published: ${fmt(hh).slice(11)}–${fmt(hh + HOUR).slice(11)} UTC)` : ""), asOf: hh !== h ? hh : null };
}

/** GPS-only vs Galileo-only position check (ground spoofing / integrity test). */
function positionHtml(st, h) {
  const p = S.pos && S.pos.stations[st];
  if (!p) return "";
  const day = new Date(h).getUTCFullYear() === 2026 ? String(Math.floor((h - Date.UTC(2026, 0, 1)) / 864e5) + 1) : null;
  const keys = Object.keys(p).filter((k) => !k.includes("_")).sort();
  const k = keys.includes(day) ? day : keys[keys.length - 1];
  const r = p[k];
  if (!r || !r.gps) return "";
  if (!r.galileo) {  // GPS-only receiver (e.g. Vilnius): show GPS scatter, no comparison
    return `<div class="card-label" style="margin-top:10px">${T("pos_title")} · GPS-only</div>` +
      `<ul class="bands"><li><span>GPS-only position scatter (95 %)</span><span>${r.gps.scatter_horiz_p95_m ?? r.gps.horiz_p95_m} m</span></li></ul>` +
      `<div class="note">This receiver does not track Galileo, so no GPS–Galileo comparison is possible here.</div>`;
  }
  const ok = r.gps_vs_galileo_horiz_p95_m != null && r.gps_vs_galileo_horiz_p95_m < 10;
  const date = new Date(Date.UTC(2026, 0, +k)).toISOString().slice(0, 10);
  return `<div class="card-label" style="margin-top:10px">${T("pos_title")} · GPS-only vs Galileo-only · ${date}</div>` +
    `<ul class="bands"><li><span>GPS-only position scatter (95 %)</span><span>${r.gps.scatter_horiz_p95_m ?? r.gps.horiz_p95_m} m</span></li>` +
    `<li><span>Galileo-only position scatter (95 %)</span><span>${r.galileo.scatter_horiz_p95_m ?? r.galileo.horiz_p95_m} m</span></li>` +
    `<li><span>GPS vs Galileo disagreement (95 %)</span><span>${r.gps_vs_galileo_horiz_p95_m} m</span></li></ul>` +
    `<div class="note">Scatter = spread around the mean position (frame-independent). Offset from the station marker ≈ ${Math.round(Math.hypot(...r.galileo.mean_offset_en_m || [0, 0]) * 10) / 10} m, the same for both systems (reference-frame difference, not an error of either).</div>` +
    `<div class="verdict ${ok ? "good" : "crit"}"><span class="mark ${ok ? "good" : "crit"}">${ok ? "✓" : "!"}</span><span>${ok ? "GPS and Galileo positions agree on this day. No sign of spoofing at this station." :
      "GPS and Galileo positions disagree. Possible spoofing or strong interference."}</span></div>`;
}

const MARK = { good: "✓", warn: "!", crit: "!", none: "?" };
const markHtml = (cls) => `<span class="mark ${cls}" aria-hidden="true">${MARK[cls]}</span>`;
function devicesHtml(bands) {
  if (!bands || !Object.keys(bands).length || typeof deviceVerdicts !== "function") return "";
  const d = deviceVerdicts(bands);
  const key = { "Phone / basic drone (single-frequency L1/E1)": "dev_l1", "Dual-frequency phone / drone (L1 + L5/E5a)": "dev_dual",
    "RTK / survey / precision farming (multi-band)": "dev_rtk", "Aviation (GPS L1 C/A + EGNOS)": "dev_avi" };
  return d.length ? `<div class="card-label" style="margin-top:10px">${esc(T("dev_title"))}</div><ul class="devices">` +
    d.map((x) => `<li><span>${esc(key[x.device] ? T(key[x.device]) : x.device)}</span><span class="status-tag ${x.status}">${esc(T(x.status))}</span><small>${esc(x.why)}</small></li>`).join("") + "</ul>" : "";
}

/** Chronic interference: on how many of the GPSJam history days was this cell red? */
function chronic(h3) {
  const g = S.gj && S.gj.cells[h3];
  if (!g) return null;
  let red = 0, data = 0;
  g.pct.forEach((p, i) => { if (p != null && g.n[i] >= 3) { data++; if (p >= S.gj.thresholds.red) red++; } });
  return data ? { red, data } : null;
}

/** Interference floor (line of sight): lowest degraded altitude and healthy aircraft below it. */
function floorText(p, sep) {
  if (p.floor == null) return "";
  const fl = p.floor < 1500 ? `near ground (${Math.max(0, Math.round(p.floor / 100) * 100)} ft)` : "FL" + String(Math.round(p.floor / 100)).padStart(3, "0");
  if (p.okBelow >= 2) return `${sep}Affected from ${fl} up; ${p.okBelow} aircraft flying lower in this cell stayed OK (line of sight: lower altitude can be less exposed)`;
  return `${sep}Lowest affected aircraft at ${fl}` + (p.okBelow === 1 ? " (1 aircraft below stayed OK — too few to conclude)" : " (no healthy aircraft below to compare)");
}

// ------------------------------------------------------------------ map
let map, hexLayer, spoofLayer, stationLayer, siteLayer, fpLayer;
const stationMarkers = {};

function airCell(h3) { return S.air ? S.air.cells[h3] : null; }
// LIVE mode (latest hour selected and a fresh live feed): colour cells from the rolling last 60 min of aircraft,
// recomputed by air/live_push.py with every poll (~30 s) using the same filters and formula as the hourly layer
function liveCellsOn(h) {
  return typeof TR !== "undefined" && TR.live && TR.live.cells && S.nowIdx != null && S.idx >= S.nowIdx &&
    h === S.hours[S.idx] && Date.now() - Date.parse(TR.live.newest_poll_utc) < 10 * 60e3;
}
function airPct(h3, h) {
  const i = S.airIdx.get(h);
  const c = airCell(h3);
  if (liveCellsOn(h)) {
    const v = TR.live.cells[h3], n = v ? v[0] : 0, bad = v ? v[1] : 0;
    const li = S.air.hours.length - 1, lc = airCell(h3);
    return { pct: n >= 3 ? Math.max(0, Math.round(1000 * (bad - 1) / n) / 10) : null, n, bad,
      spoof: lc && lc.spoof ? lc.spoof[li] : null, has: n > 0, src: "live60" };
  }
  if (h == null || !isFinite(h)) return { pct: null, n: 0, spoof: null, has: false };
  // GPSJam daily value for that UTC day (history before our live data, and fallback where live data is thin)
  const d = S.gj && S.gjIdx.get(new Date(h).toISOString().slice(0, 10));
  const g = d != null && S.gj.cells[h3];
  const gj = g ? { pct: g.n[d] >= 3 ? g.pct[d] : null, n: g.n[d], bad: g.bad[d], spoof: null, has: true, src: "gpsjam" } : null;
  if (i != null && c) {
    const live = { pct: c.pct[i], n: c.n[i], bad: c.bad ? c.bad[i] : null, spoof: c.spoof ? c.spoof[i] : null,
      floor: c.alt_bad_min ? c.alt_bad_min[i] : null, okBelow: c.ok_below ? c.ok_below[i] : null, has: true, src: "live" };
    // our collector offline most of that hour: show GPSJam's full-day value for the same cell instead (dashed outline = daily history), keeping our own spoofing flags
    const cov = S.air.meta.coverage && S.air.meta.coverage[new Date(h).toISOString().slice(0, 19) + "Z"];
    const thin = S.air.meta.coverage && (!cov || (cov.minutes ?? cov.polls) < 20) && i !== S.air.hours.length - 1;
    if (thin && gj && gj.pct != null) return { ...gj, spoof: live.spoof, liveN: live.n };
    return live;
  }
  return gj || { pct: null, n: 0, spoof: null, has: false };
}
function airSrcAt(h) {
  if (S.airIdx.has(h)) return "live";
  if (h == null || !isFinite(h)) return null;
  return S.gj && S.gjIdx.has(new Date(h).toISOString().slice(0, 10)) ? "gpsjam" : null;
}
function hexStyle(p) {
  if (p.pct == null) return { color: "#a8a7a1", weight: 0.3, fillColor: "#b9b8b2", fillOpacity: p.has ? 0.06 : 0.0 };
  const t = S.air.thresholds;
  const col = p.pct >= t.red ? STATUS_COLOR.unreliable : p.pct >= t.yellow ? STATUS_COLOR.degraded : STATUS_COLOR.usable;
  if (p.src === "gpsjam") return { color: "#52514e", weight: 0.8, dashArray: "3 3", fillColor: col, fillOpacity: p.pct >= t.yellow ? 0.45 : 0.25 };
  return { color: "#ffffff", weight: 1, dashArray: null, fillColor: col, fillOpacity: p.pct >= t.yellow ? 0.6 : 0.35 };
}

function initMap() {
  map = L.map("map", { zoomControl: true, preferCanvas: false }).setView([55.6, 22.8], 6);
  L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
    maxZoom: 12, crossOrigin: true,
    attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
  }).addTo(map);
  // Lithuania focus box (AOI used for impact)
  L.rectangle([[53.7, 20.5], [56.6, 27.0]], { color: "#3a3a3c", weight: 1.5, dashArray: "6 4", fill: false, interactive: false })
    .addTo(map).bindTooltip("Lithuania focus area");
}

function drawHexes() {
  if (!S.grid || !S.air) return;
  hexLayer = L.geoJSON(S.grid, {
    style: (f) => hexStyle(airPct(f.properties.h3, S.hours[S.idx])),
    onEachFeature: (f, layer) => {
      layer.bindTooltip(() => {
        const p = airPct(f.properties.h3, S.hours[S.idx]);
        const ch = chronic(f.properties.h3);
        const chTxt = ch ? `<br><span style="color:#6e6e73">Red on ${ch.red} of ${ch.data} days in the last two weeks (GPSJam)</span>` : "";
        if (!p.has) return "No air data for this hour" + chTxt;
        if (p.src === "gpsjam") return (p.pct == null ? `GPSJam daily: not enough aircraft (${p.n})` :
          `GPSJam daily (24 h): <b>${p.pct}%</b> of ${p.n} aircraft with low accuracy`) + chTxt;
        if (p.pct == null) return `Not enough aircraft (${p.n} &lt; 3)` + chTxt;
        return `<b>${p.pct}%</b> of ${p.n} aircraft with degraded GNSS` + (p.src === "live60" ? " <span style=\"color:#e0201b\">· LIVE, last 60 min</span>" : "") + floorText(p, "<br>") +
          (p.spoof ? `<br><b>Possible spoofing:</b> ${p.spoof} aircraft with an impossible position jump` : "") + chTxt;
      }, { sticky: true });
    },
  }).addTo(map);
  spoofLayer = L.layerGroup().addTo(map);
  // hexagons are for the mouse; keyboard users use search, station list and events (no 450 tab stops)
  hexLayer.eachLayer((l) => { const el = l.getElement && l.getElement(); if (el) { el.setAttribute("tabindex", "-1"); el.setAttribute("aria-hidden", "true"); } });
}

const ST_SYM = { usable: "✓", degraded: "!", unreliable: "✕", none: "–" };
function stationIcon(status) {
  return L.divIcon({ className: "", iconSize: [20, 20], iconAnchor: [10, 10],
    html: `<div class="station-marker" style="background:${STATUS_COLOR[status]}">${ST_SYM[status]}</div>` });
}

function drawStations() {
  if (!S.gst) return;
  stationLayer = L.layerGroup().addTo(map);
  for (const f of S.gst.features) {
    const p = f.properties, [lon, lat] = f.geometry.coordinates;
    const m = L.marker([lat, lon], { icon: stationIcon("none"), keyboard: false, riseOnHover: true });
    m.bindTooltip(() => {
      const s = stationStatus(p.station_id, S.hours[S.idx]);
      return `<b>${esc(p.name)}</b> (${esc(p.country)}) — ${esc(s.verdict)}`;
    });
    m.on("click", () => { selectStation(p.station_id); showTab("station"); });
    m.addTo(stationLayer);
    stationMarkers[p.station_id] = m;
  }
  const sel = $("station-select");
  if (sel) {
    sel.innerHTML = `<option value="">Choose a station…</option>` + S.gst.features.slice()
      .sort((a, b) => a.properties.name.localeCompare(b.properties.name))
      .map((f) => `<option value="${esc(f.properties.station_id)}">${esc(f.properties.name)} (${esc(f.properties.country)})</option>`).join("");
    sel.addEventListener("change", () => { if (sel.value) { S.place = null; selectStation(sel.value); map.flyTo(stationMarkers[sel.value].getLatLng(), 7, { duration: 0.6 }); } });
  }
}

function drawSites() {
  if (!S.sites) return;
  siteLayer = L.layerGroup().addTo(map);
  const icon = { airport: "✈", port: "⚓", hospital: "✚", city: "●" };
  for (const f of S.sites.features) {
    const p = f.properties, [lon, lat] = f.geometry.coordinates;
    if (p.type === "town") continue;  // searchable only — keeps the map readable
    const m = L.marker([lat, lon], { keyboard: false, icon: L.divIcon({ className: "site-icon " + p.type, html: icon[p.type] || "●", iconSize: [16, 16] }) })
      .bindTooltip(esc(p.name), { direction: "right", offset: [8, 0], className: p.type === "city" ? "site-label" : "" ,
                                  permanent: p.type === "city" });
    m.on("click", () => checkPlace(f));
    m.addTo(siteLayer);
  }
}

// ------------------------------------------------------------------ update per hour
function update() {
  const h = S.hours[S.idx];
  $("timelabel").textContent = `${fmtLT(h)} LT · ${fmt(h).slice(11)} UTC`;
  $("slider").setAttribute("aria-valuetext", `${fmtLT(h)} Lithuanian time`);
  $("now-time").textContent = liveCellsOn(h)
    ? `LIVE · last 60 min, updated ${fmt(Date.parse(TR.live.newest_poll_utc)).slice(11)} UTC`
    : `${fmtLT(h)}–${fmtLT(h + HOUR).slice(-5)} LT  (${fmt(h).slice(11)} UTC)`;
  if (liveCellsOn(h)) $("timelabel").textContent = `LIVE · ${fmt(Date.parse(TR.live.newest_poll_utc)).slice(11)} UTC`;
  updateStatusStrip(h);

  // air
  let red = 0, withData = 0;
  const src = airSrcAt(h);
  const hasAir = !!src;
  if (hexLayer) {
    spoofLayer.clearLayers();
    hexLayer.eachLayer((layer) => {
      const id = layer.feature.properties.h3;
      const p = airPct(id, h);
      layer.setStyle(hexStyle(p));
      if (p.pct != null) { withData++; if (p.pct >= S.air.thresholds.red) red++; }
      if (p.spoof > 0) {
        const [lon, lat] = layer.feature.properties.center;
        L.marker([lat, lon], { icon: L.divIcon({ className: "spoof-marker", html: "!", iconSize: [26, 26] }), interactive: false }).addTo(spoofLayer);
      }
    });
  }
  $("kpi-red").textContent = hasAir ? String(red) : "—";
  // affected-airspace footprint (live hours only)
  if (fpLayer) { fpLayer.remove(); fpLayer = null; }
  const fp = S.fp && S.fp[new Date(h).toISOString().slice(0, 19) + "Z"];
  if (fp && map) {
    fpLayer = L.geoJSON(fp.geometry, { style: { color: "#7a1c1c", weight: 2.5, dashArray: "8 5", fill: false }, interactive: false }).addTo(map);
  }
  $("kpi-cov").textContent = hasAir ? String(withData) : "—";
  const note = $("air-note");
  if (!S.air) { note.className = "note warn"; note.textContent = "Air layer missing — see warning above."; }
  else if (!hasAir) {
    note.className = "note warn";
    note.textContent = `No air data for this hour. Live ADS-B collection started ${fmt(Date.parse(S.air.meta.first_poll))} UTC. Ground stations still show this hour.`;
  } else if (src === "gpsjam") {
    note.className = "note warn";
    note.textContent = "History: GPSJam daily map for this UTC day (24 h, dashed cells; gpsjam.org, ADS-B Exchange / airplanes.live data). " +
      `Our own hourly live layer starts ${fmt(Date.parse(S.air.meta.first_poll))} UTC.`;
  } else if (S.airIdx.get(h) === S.air.hours.length - 1) {
    note.className = "note"; note.textContent = `Hour in progress — last poll ${fmt(Date.parse(S.air.meta.last_poll)).slice(11)} UTC.`;
  } else { note.className = "note"; note.textContent = `Cells need ≥ 3 aircraft in the hour to be coloured.`; }
  const cov = S.air && S.air.meta.coverage && S.air.meta.coverage[new Date(h).toISOString().slice(0, 19) + "Z"];
  if (src === "live" && S.air.meta.coverage && S.airIdx.get(h) !== S.air.hours.length - 1 && (!cov || (cov.minutes ?? cov.polls) < 40)) {
    note.className = "note warn";
    note.textContent += ` ${T("cov_partial", { p: cov ? (cov.minutes ?? cov.polls) : 0 })}`;
  }
  if (fp && src === "live") {
    const fl = (x) => (x == null ? "?" : x < 1000 ? `${Math.max(0, Math.round(x / 100) * 100)} ft` : "FL" + String(Math.round(x / 100)).padStart(3, "0"));
    note.textContent += ` Affected airspace (dashed outline): ${n0(fp.area_km2)} km², degraded aircraft between ${fl(fp.alt_min_ft)} and ${fl(fp.alt_max_ft)}.`;
  }

  // ground
  let degraded = 0, known = 0;
  for (const [st, m] of Object.entries(stationMarkers)) {
    const s = stationStatus(st, h);
    if (m._gtlStatus !== s.status) { m.setIcon(stationIcon(s.status)); m._gtlStatus = s.status; }
    if (s.status !== "none") known++;
    if (s.status === "degraded" || s.status === "unreliable") degraded++;
  }
  $("kpi-st").textContent = known ? `${degraded} / ${known}` : "—";

  updateImpact(h, hasAir);
  updateAirGround(h);
  if (S.place) checkPlace(S.place, false);
  else if (S.station) renderStation();
  document.querySelectorAll(".ev").forEach((el) => {
    const on = Date.parse(el.dataset.start) < h + HOUR && Date.parse(el.dataset.end) > h;
    el.style.borderColor = on ? "var(--crit)" : "";
  });
}

/** Air vs ground for the selected hour: red air cells and the ground stations within 150 km of them. */
function updateAirGround(h) {
  const body = $("avg-body");
  if (!S.grid || !S.gst) return;
  const red = [];
  for (const f of S.grid.features) {
    const a = airPct(f.properties.h3, h);
    if (a.pct != null && a.pct >= S.air.thresholds.red) red.push(f.properties.center);
  }
  const near = new Map();
  for (const st of S.gst.features) {
    const [lon, lat] = st.geometry.coordinates;
    if (red.some(([x, y]) => kmBetween(lat, lon, y, x) <= 150)) near.set(st.properties.station_id, stationStatus(st.properties.station_id, h).status);
  }
  const known = [...near.values()].filter((s) => s !== "none");
  const ok = known.filter((s) => s === "usable").length;
  // last 24 h: air events and how their ground cross-check came out
  const since = h - 23 * HOUR;
  const air = S.events.filter((e) => e.source === "air" && e.type !== "spoofing" && Date.parse(e.start) >= since && Date.parse(e.start) <= h);
  const clean = air.filter((e) => e.ground_check && e.ground_check.status === "clean").length;
  const affected = air.filter((e) => e.ground_check && e.ground_check.status === "affected").length;
  const daily = airSrcAt(h) === "gpsjam" ? ` <span class="hint">(${T("st_daily")})</span>` : "";
  body.className = "";
  body.innerHTML = `<div class="kpis two"><div class="kpi"><div class="kpi-val">${red.length}</div><div class="kpi-lab">${esc(T("avg_air"))}${daily}</div></div>` +
    `<div class="kpi"><div class="kpi-val">${known.length ? `${ok} / ${known.length}` : "—"}</div><div class="kpi-lab">${esc(T("avg_gnd"))}</div></div></div>` +
    `<div class="note">${esc(air.length ? T("avg_24h", { n: air.length, c: clean, a: affected }) : T("avg_none"))}</div>`;
}

function updateImpact(h, hasAir) {
  const body = $("impact-body");
  if (!S.impact) { body.textContent = "Impact data not available."; return; }
  if (!hasAir) { body.className = "waiting"; body.textContent = "No air data for this hour."; return; }
  let crop = 0, built = 0, pop = 0, cells = 0, ltCells = 0, ltPop = 0;
  for (const [id, v] of Object.entries(S.impact.cells || {})) {
    const p = airPct(id, h);
    if (p.pct != null && p.pct >= S.air.thresholds.red) {
      cells++; crop += v.cropland_ha || 0; built += v.built_up_ha || 0; pop += v.population || 0;
      if (v.lt_focus) { ltCells++; ltPop += v.population || 0; }
    }
  }
  body.className = "";
  let ltCrop = 0;
  for (const [id, v] of Object.entries(S.impact.cells || {})) {
    const p = airPct(id, h);
    if (v.lt_focus && p.pct != null && p.pct >= S.air.thresholds.red) ltCrop += v.cropland_ha || 0;
  }
  const daily = airSrcAt(h) === "gpsjam" ? " (daily GPSJam map)" : "";
  body.className = "";
  body.innerHTML = `<div class="kpis"><div class="kpi"><div class="kpi-val">${nC(ltPop)}</div><div class="kpi-lab">people in Lithuania focus box</div></div>` +
      `<div class="kpi"><div class="kpi-val">${nC(ltCrop)}</div><div class="kpi-lab">ha cropland in focus box</div></div>` +
      `<div class="kpi"><div class="kpi-val">${ltCells}</div><div class="kpi-lab">affected cells in focus box</div></div></div>` +
      `<div class="note">Under air cells with interference this hour${daily}. The focus box includes border areas of neighbouring countries. Whole Baltic region: ${cells} cells, ${n0(pop)} people, ${n0(crop)} ha cropland.` +
      ` Sources: © ESA WorldCover project 2021 / contains modified Copernicus Sentinel data (2021) processed by ESA WorldCover consortium; GHSL population 2025.</div>`;
}

// ------------------------------------------------------------------ tabs + status strip
function showTab(name) {
  document.querySelectorAll(".tab").forEach((t) => t.setAttribute("aria-selected", String(t.dataset.tab === name)));
  document.querySelectorAll(".tabpanel").forEach((p) => { p.hidden = p.dataset.panel !== name; });
}
const LT_STATIONS = ["VLNS00LTU", "VAIN00LVA", "DLKS00LVA", "SWKI00POL"];  // in or right next to Lithuania
function ltCells() {
  if (!S._lt) S._lt = S.impact ? Object.keys(S.impact.cells).filter((c) => S.impact.cells[c].lt_focus)
    : (S.grid ? S.grid.features.filter((f) => { const [x, y] = f.properties.center; return x >= 20.5 && x <= 27 && y >= 53.7 && y <= 56.6; }).map((f) => f.properties.h3) : []);
  return S._lt;
}
function pill(cls, html) { return `<span class="pill ${cls}">${html}</span>`; }
function updateStatusStrip(h) {
  $("status-when").textContent = `${T("st_lt")} · ${fmtLT(h)} LT`;
  const out = [];
  // air over the Lithuania focus area
  let red = 0, amber = 0, data = 0, spoof = 0, src = airSrcAt(h);
  for (const c of ltCells()) {
    const a = airPct(c, h);
    if (a.pct != null) { data++; if (a.pct >= 10) red++; else if (a.pct >= 2) amber++; }
    for (let k = 0; k < 24; k++) { const b = airPct(c, h - k * HOUR); if ((b.src === "live" || b.src === "live60") && b.spoof) spoof += b.spoof; }
  }
  const daily = src === "gpsjam" ? ` <span>(${T("st_daily")})</span>` : "";
  if (!data) out.push(pill("na", T("st_air_none")));
  else if (red) out.push(pill("bad", T("st_air_bad", { n: red }) + daily));
  else if (amber) out.push(pill("warn", T("st_air_warn", { n: amber }) + daily));
  else out.push(pill("ok", T("st_air_ok", { n: data }) + daily));
  // ground stations in / next to Lithuania
  const st = LT_STATIONS.filter((x) => stationMarkers[x]).map((x) => stationStatus(x, h).status);
  const known = st.filter((x) => x !== "none");
  if (!known.length) out.push(pill("na", T("st_gnd_none")));
  else if (known.includes("unreliable")) out.push(pill("bad", T("st_gnd_bad")));
  else if (known.includes("degraded")) out.push(pill("warn", T("st_gnd_warn")));
  else out.push(pill("ok", T("st_gnd_ok", { n: known.length })));
  // spoofing signs in the last 24 h (live data)
  out.push(spoof ? pill("bad", T("st_spoof", { n: spoof })) : pill("ok", T("st_nospoof")));
  // advice
  if (red || known.includes("unreliable")) out.push(pill("na", T("st_advice")));
  $("lt-status").innerHTML = out.join("");
}

// ------------------------------------------------------------------ station panel + chart
function selectStation(st) {
  S.station = st;
  const sel = $("station-select");
  if (sel) sel.value = st;
  $("chartbox").hidden = false;
  renderStation();
}

const markerPlugin = {
  id: "markers",
  afterDraw(chart, _args, opts) {
    const { ctx, chartArea: a, scales: { x, y } } = chart;
    ctx.save();
    ctx.setLineDash([4, 4]); ctx.lineWidth = 1;
    for (const [v, col, lab] of [[-DROP_DEGRADED, "#b07d00", "−3 degraded"], [-DROP_UNRELIABLE, "#b02a2a", "−6 unreliable"]]) {
      const py = y.getPixelForValue(v);
      if (py < a.top || py > a.bottom) continue;
      ctx.strokeStyle = col; ctx.beginPath(); ctx.moveTo(a.left, py); ctx.lineTo(a.right, py); ctx.stroke();
      ctx.fillStyle = "#52514e"; ctx.font = "11px system-ui"; ctx.fillText(lab, a.left + 4, py - 3);
    }
    ctx.setLineDash([]);
    const x0 = x.getPixelForValue(opts.h), x1 = x.getPixelForValue(opts.h + (opts.w || HOUR));
    ctx.fillStyle = "rgba(42,120,214,0.10)";
    ctx.fillRect(Math.max(x0, a.left), a.top, Math.min(x1, a.right) - Math.max(x0, a.left), a.bottom - a.top);
    ctx.restore();
  },
};

function renderStation() {
  const st = S.station, h = S.hours[S.idx];
  const f = S.gst.features.find((x) => x.properties.station_id === st);
  const p = f.properties;
  $("station-title").textContent = `${T("lab_station")} · ${p.name} (${p.country}) · ${st}`;
  const s = groundIndex(st);
  const res = stationStatus(st, h);

  // zoom in on a detected event (±3 h) so a few-minute drop is visible; otherwise ±24 h context
  const zoomed = !!res.event;
  const lo = zoomed ? Math.floor((Date.parse(res.event.start) - 3 * HOUR) / HOUR) * HOUR : h - 24 * HOUR;
  const hi = zoomed ? Math.ceil((Date.parse(res.event.end) + 3 * HOUR) / HOUR) * HOUR : h + 24 * HOUR;
  const datasets = [];
  if (s) {
    const i0 = Math.max(0, Math.floor((lo - s._t0) / 300e3)), i1 = Math.min(s.t.length - 1, Math.ceil((hi - s._t0) / 300e3));
    for (const b of BAND_ORDER) {
      if (!s.cn0[b]) continue;
      const pts = [];
      for (let i = i0; i <= i1; i++) {
        const c = s.cn0[b][i], base = s.baseline[b] && s.baseline[b][i];
        pts.push({ x: s._t0 + i * 300e3, y: c != null && base != null ? Math.round((c - base) * 10) / 10 : null });
      }
      datasets.push({ label: BAND_LABEL[b], data: pts, borderColor: BAND_STYLE[b].color, backgroundColor: BAND_STYLE[b].color,
        borderWidth: 2, pointRadius: 0, pointHoverRadius: 4, spanGaps: false, hidden: !BAND_STYLE[b].show, tension: 0 });
    }
  }
  $("station-body").innerHTML = `<div class="hint">Change in signal strength vs. this station's normal (dB-Hz), 5-min means, ` +
    (zoomed ? `zoomed to the event ${fmt(Date.parse(res.event.start)).slice(5)}–${fmt(Date.parse(res.event.end)).slice(11)} UTC ±3 h. ` : "±24 h around the selected hour (shaded). ") +
    `Receiver: ${esc(p.receiver || "?")}. ${p.signals.length < 4 ? "This receiver tracks GPS only — no Galileo comparison here." : ""}</div>`;

  const cfg = {
    type: "line",
    data: { datasets },
    options: {
      animation: false, responsive: true, maintainAspectRatio: false, parsing: false, normalized: true,
      interaction: { mode: "index", intersect: false },
      scales: {
        x: { type: "linear", min: lo, max: hi, grid: { color: "#eeede9" },
          ticks: { stepSize: zoomed ? HOUR : 12 * HOUR, callback: (v) => (zoomed ? fmt(v).slice(11) : fmtDay(v)),
            color: "#52514e", font: { size: 11 } } },
        y: { suggestedMin: -8, suggestedMax: 3, grid: { color: "#eeede9" },
          title: { display: true, text: "Δ C/N0 (dB-Hz)", color: "#52514e" }, ticks: { color: "#52514e" } },
      },
      plugins: {
        legend: { position: "bottom", labels: { boxWidth: 12, boxHeight: 2, color: "#0b0b0b", font: { size: 11 } } },
        tooltip: { callbacks: { title: (it) => (it.length ? fmt(it[0].parsed.x) + " UTC" : ""),
          label: (it) => `${it.dataset.label}: ${it.parsed.y == null ? "no data" : (it.parsed.y > 0 ? "+" : "") + it.parsed.y + " dB-Hz"}` } },
        markers: { h: zoomed ? Date.parse(res.event.start) : h, w: zoomed ? Date.parse(res.event.end) - Date.parse(res.event.start) : HOUR },
      },
    },
    plugins: [markerPlugin],
  };
  if (S.chart) S.chart.destroy();
  S.chart = new Chart($("chart"), cfg);

  const cls = { usable: "good", degraded: "warn", unreliable: "crit", none: "none" }[res.status];
  const icon = markHtml(cls);
  const head = res.event
    ? `Event ${fmt(Date.parse(res.event.start)).slice(11)}–${fmt(Date.parse(res.event.end)).slice(11)} UTC (detected on 1-min data)`
    : (res.status === "none" ? "" : "Hourly mean vs normal");
  const rows = BAND_ORDER.filter((b) => res.bands[b]).map((b) =>
    `<li><span>${BAND_LABEL[b]} — ${res.bands[b]}</span><span>${res.drops[b] == null ? "n/a" : (res.drops[b] > 0 ? "+" : "") + res.drops[b] + " dB-Hz"}</span></li>`).join("");
  $("station-verdict").innerHTML = `<div class="verdict ${cls}">${icon}<span>${esc(res.verdict)}</span></div>` +
    (head ? `<div class="note">${esc(head)}</div>` : "") + (rows ? `<ul class="bands">${rows}</ul>` : "") + devicesHtml(res.bands) + positionHtml(st, h);
}

// ------------------------------------------------------------------ events list
function renderEvents() {
  const body = $("events-body");
  if (!S.events.length) {
    body.className = "hint";
    body.textContent = S.eventsSource ? "No interference events in the loaded data." : "Events data not available.";
    return;
  }
  body.className = "";
  const name = (id) => (S.gst.features.find((f) => f.properties.station_id === id) || { properties: { name: id } }).properties.name;
  const kind = (e) => e.type === "spoofing" ? T("kind_spoof") : e.source === "both" ? T("kind_both") :
    e.source === "ground" ? T("kind_ground") + " · " + name(e.station_id) : T("kind_air");
  const order = { high: 0, medium: 1, low: 2 };
  // strongest evidence first: measured on the ground > air with ground cross-check > air only > spoofing flags
  const rank = (e) => (e.source !== "air" ? 0 : e.type === "spoofing" ? 3 : e.ground_check && e.ground_check.status === "clean" ? 1 : 2);
  const list = S.events.slice().sort((a, b) => rank(a) - rank(b) || order[a.severity] - order[b.severity] || Date.parse(b.start) - Date.parse(a.start));
  const nAir = S.events.filter((e) => e.source === "air" && e.type !== "spoofing").length;
  const nSp = S.events.filter((e) => e.type === "spoofing").length;
  const nG = S.events.filter((e) => e.source !== "air").length;
  body.innerHTML = `<div class="note" style="margin:0 0 8px">${esc(T("ev_summary", { n: S.events.length, a: nAir, s: nSp, g: nG }))}</div>` +
    list.map((e, i) =>
      `<div class="ev" role="button" tabindex="0" data-i="${S.events.indexOf(e)}" data-start="${esc(e.start)}" data-end="${esc(e.end)}" data-st="${esc(e.station_id || "")}">
        <div class="ev-head"><span>${esc(e.event_id || "")} · ${fmt(Date.parse(e.start))} UTC · ${e.duration_min ?? ""} min</span><span class="sev ${esc(e.severity)}">${esc(T("sev_" + e.severity))}</span></div>
        <div class="ev-title">${esc(kind(e))}</div>
        <div class="ev-verdict">${esc(e.verdict)}</div></div>`).join("");
  const tabEv = document.querySelector('.tab[data-tab="events"]');
  if (tabEv) tabEv.innerHTML = `${esc(T("tab_events"))}<span class="badge">${S.events.length}</span>`;
  body.className = "";
  body.querySelectorAll(".ev").forEach((el) => {
    const go = () => jumpTo(Date.parse(el.dataset.start), el.dataset.st, S.events[+el.dataset.i]);
    el.addEventListener("click", go);
    el.addEventListener("keydown", (k) => { if (k.key === "Enter" || k.key === " ") { k.preventDefault(); go(); } });
  });
}

function jumpTo(ms, st, ev) {
  S.place = null;  // an event/station jump replaces any place check (otherwise update() re-selects its nearest station)
  showTab(st ? "station" : "overview");
  const h = Math.floor(ms / HOUR) * HOUR;
  const i = S.hours.indexOf(h);
  if (i >= 0) { S.idx = i; $("slider").value = i; }
  if (ev && ev.source !== "ground" && ev.h3 && ev.h3.length && hexLayer) {
    const ids = new Set(ev.h3), b = L.latLngBounds([]);
    hexLayer.eachLayer((l) => { if (ids.has(l.feature.properties.h3)) b.extend(l.getBounds()); });
    if (st && stationMarkers[st]) b.extend(stationMarkers[st].getLatLng());
    if (b.isValid()) map.flyToBounds(b.pad(0.4), { duration: 0.8, maxZoom: 8 });
    if (st && stationMarkers[st]) selectStation(st);
  } else if (st && stationMarkers[st]) { map.flyTo(stationMarkers[st].getLatLng(), 7, { duration: 0.8 }); selectStation(st); }
  update();
}

// ------------------------------------------------------------------ place check (search)
const norm = (s) => String(s).normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
function cellCenters() {
  if (!S._centers) S._centers = S.grid ? S.grid.features.map((f) => [f.properties.h3, f.properties.center]) : [];
  return S._centers;
}
function kmBetween(lat1, lon1, lat2, lon2) {
  const r = Math.PI / 180, a = Math.sin((lat2 - lat1) * r / 2) ** 2 +
    Math.cos(lat1 * r) * Math.cos(lat2 * r) * Math.sin((lon2 - lon1) * r / 2) ** 2;
  return 2 * 6371 * Math.asin(Math.sqrt(a));
}
const PLACE_KM = 40;

/** Verdict for a place at hour h (used by the search card and by the offline pack). */
function placeVerdict(f, h) {
  const [lon, lat] = f.geometry.coordinates, p = f.properties;
  const near = cellCenters().filter(([, c]) => kmBetween(lat, lon, c[1], c[0]) <= PLACE_KM).map(([id]) => id);
  // air: last 24 h up to and including the selected hour
  let redHours = 0, dataHours = 0, redNow = false, spoof24 = 0, seen = 0, badSeen = 0;
  for (let k = 0; k < 24; k++) {
    const hh = h - k * HOUR;
    if (!S.airIdx.has(hh)) continue;
    let anyData = false, anyRed = false;
    for (const id of near) {
      const a = airPct(id, hh);
      if (a.pct != null) { anyData = true; if (a.pct >= S.air.thresholds.red) anyRed = true; }
      if (a.spoof) spoof24 += a.spoof;
      seen += a.n || 0; badSeen += a.bad || 0;  // aircraft-hours, also in sparse cells
    }
    if (anyData) dataHours++;
    if (anyRed) { redHours++; if (k === 0) redNow = true; }
  }
  // GPSJam daily (history) for the selected UTC day, cells within PLACE_KM
  const gjNear = { day: new Date(h).toISOString().slice(0, 10), red: 0, data: 0 };
  if (S.gj && S.gjIdx.has(gjNear.day) && !S.airIdx.has(h)) {
    const di = S.gjIdx.get(gjNear.day);
    for (const id of near) {
      const g = S.gj.cells[id];
      if (g && g.n[di] >= 3 && g.pct[di] != null) { gjNear.data++; if (g.pct[di] >= S.gj.thresholds.red) gjNear.red++; }
    }
  }
  // ground: nearest station
  let best = null;
  for (const g of S.gst ? S.gst.features : []) {
    const [glon, glat] = g.geometry.coordinates, d = kmBetween(lat, lon, glat, glon);
    if (!best || d < best.d) best = { id: g.properties.station_id, name: g.properties.name, d };
  }
  // latest hour with ground data (EUREF hourly files arrive with ~1-2 h latency)
  let gs = null, gsHour = h;
  if (best) for (let k = 0; k < 4; k++) {
    gs = stationStatus(best.id, h - k * HOUR); gsHour = h - k * HOUR;
    if (gs.status !== "none") break;
  }
  const gsAsOf = gs && gs.status !== "none" && gsHour !== h ? ` (as of ${fmt(gsHour).slice(11)} UTC — newer data not published yet)` : "";

  let cls, head;
  if (spoof24) { cls = "crit"; head = T("h_spoof"); }
  else if (redNow) { cls = "crit"; head = T("h_now"); }
  else if (redHours) { cls = "warn"; head = T("h_hours", { n: redHours }); }
  else if (!dataHours && badSeen) { cls = "warn"; head = T("h_sparse", { b: badSeen, s: seen }); }
  else if (dataHours >= 3) { cls = "good"; head = T("h_clean"); }
  else if (gjNear.data) {
    // no live data for this place/time: GPSJam daily map of that UTC day (24 h, independent network)
    if (gjNear.red) { cls = "warn"; head = T("h_gj_red", { day: gjNear.day, red: gjNear.red, n: gjNear.data }); }
    else { cls = "good"; head = T("h_gj_clean", { day: gjNear.day, n: gjNear.data }); }
  }
  else if (gs && gs.status === "usable") {
    // only a distant ground station and few aircraft: do not show a confident green
    cls = "none";
    head = T("h_thin", { name: best.name, d: Math.round(best.d), s: seen });
  }
  else { cls = "none"; head = T("h_unknown", { r: PLACE_KM }); }
  if (gs && (gs.status === "unreliable" || gs.status === "degraded") && cls !== "crit") cls = "crit";
  const icon = markHtml(cls);

  const facts = [
    `Air (aircraft within ${PLACE_KM} km, last 24 h to ${fmt(h + HOUR).slice(11)} UTC): ` +
      (dataHours ? `${redHours} hour(s) with interference out of ${dataHours} with data` : "no hour with ≥ 3 aircraft") +
      (seen ? `; ${badSeen} of ${seen} aircraft-hours with degraded GNSS` : "") +
      (spoof24 ? `; ${spoof24} impossible position jump(s)` : ""),
    best ? `Ground: ${best.name} station (${Math.round(best.d)} km) — ${gs.verdict}${gsAsOf}` : "Ground: no station",
  ];
  const chr = near.map((id) => chronic(id)).filter(Boolean);
  if (chr.length) {
    const mx = chr.reduce((a, b) => (b.red > a.red ? b : a));
    facts.push(`History: interference within ${PLACE_KM} km of this place on ${mx.red} of the last ${mx.data} days (GPSJam daily maps)` +
      (mx.red >= Math.ceil(mx.data / 2) ? ", a recurring problem here" : ""));
  }
  if (S.impact) {
    const own = S.impact.cells[p.h3];
    if (own) facts.push(`Under this place's cell: ${n0(own.population)} people, ${n0(own.cropland_ha)} ha cropland (Copernicus)`);
  }
  const floors = near.map((id) => airPct(id, h)).filter((a) => a.pct != null && a.pct >= S.air.thresholds.red && a.floor != null);
  if (floors.length) {
    const lowest = floors.reduce((a, b) => (b.floor < a.floor ? b : a));
    facts.push(`Altitude: ${floorText(lowest, "").replace(/^ /, "")}`);
  }
  return { cls, icon, head, facts, best, redHours, dataHours, spoof24, gs };
}

function checkPlace(f, fly = true) {
  const [lon, lat] = f.geometry.coordinates, p = f.properties, h = S.hours[S.idx];
  const { cls, icon, head, facts, best, gs: gsv } = placeVerdict(f, h);
  $("search-card").hidden = false;
  $("search-title").textContent = `${T("lab_place")} · ${p.name}`;
  $("search-body").className = "";
  const pv = personaVerdict(f, h, cls);
  $("search-body").innerHTML = (pv ? `<div class="persona-verdict ${pv.cls}">${markHtml(pv.cls)}<span><b>${esc(pv.who)}:</b> ${esc(pv.text)}</span></div>` : "") +
    `<div class="big-verdict ${cls}">${icon}<span>${esc(head)}</span></div>` +
    `<ul class="facts">${facts.map((x) => `<li>${esc(x)}</li>`).join("")}</ul>` +
    (gsv && gsv.status !== "none" ? devicesHtml(gsv.bands).replace(esc(T("dev_title")), `${esc(T("dev_title"))} (${esc(best.name)})`) : "") +
    (p.type === "airport" || ($("persona") && $("persona").value === "airline") ? egnosHtml(lat, lon, h, cls) : "");
  S.place = f;
  if (fly) showTab("place");
  if (map && fly) map.flyTo([lat, lon], 8, { duration: 0.8 });
  if (best) selectStation(best.id);
}

// ------------------------------------------------------------------ EGNOS for aviation
// EGNOS (the EU's SBAS) is broadcast on L1 from geostationary satellites; PRN 123 (31.5° E) and PRN 136 (5° E) are
// the operational signals we measure (ground/process.py EGNOS_L1 = S23/S36).
const EGNOS_GEO = [{ prn: 123, lon: 31.5 }, { prn: 136, lon: 5.0 }];
function geoLook(lat, lon, satLon) {   // elevation / azimuth of a geostationary satellite (spherical Earth)
  const r = Math.PI / 180, g = (satLon - lon) * r, L = lat * r, c = Math.cos(g) * Math.cos(L);
  const el = Math.atan((c - 0.1512) / Math.sqrt(1 - c * c)) / r;
  const az = 180 - Math.atan2(Math.tan(g), Math.sin(L)) / r;   // satellite east of the site -> azimuth < 180
  return { el: Math.round(el), az: Math.round((az + 360) % 360) };
}
function egnosHtml(lat, lon, h, placeCls) {
  const dir = (az) => ["N", "NE", "E", "SE", "S", "SW", "W", "NW"][Math.round(az / 45) % 8];
  const look = EGNOS_GEO.map((g) => ({ ...g, ...geoLook(lat, lon, g.lon) }));
  // EGNOS L1 signal strength where it is measured (stations whose RINEX contains the EGNOS satellites)
  const meas = (S.gst ? S.gst.features : []).map((f) => {
    const id = f.properties.station_id, st = stationStatus(id, h);
    return { name: f.properties.name, st: st.bands && st.bands.EGNOS_L1, drop: st.drops && st.drops.EGNOS_L1,
      d: kmBetween(lat, lon, f.geometry.coordinates[1], f.geometry.coordinates[0]) };
  }).filter((x) => x.st && x.st !== "none").sort((a, b) => a.d - b.d);
  const sig = meas.length ? meas.map((m) => `${esc(m.name)} ${m.st}${m.drop != null ? ` (${m.drop > 0 ? "+" : ""}${m.drop} dB)` : ""}, ${Math.round(m.d)} km`).join("; ")
    : "no station measured EGNOS in this hour";
  const risk = placeCls === "crit" ? ["crit", "EGNOS-based guidance at risk here: aircraft near this place report degraded GNSS, and EGNOS uses the same L1 band. Plan for non-GNSS approaches (ILS/VOR) and expect loss of SBAS."]
    : placeCls === "warn" ? ["warn", "Some L1 interference nearby: EGNOS-based guidance may drop out; keep a conventional approach available."]
    : ["good", "No L1 interference seen near this place in this hour: no sign that EGNOS-based guidance is affected."];
  return `<div class="card-label" style="margin-top:12px">EGNOS (SBAS) for aviation</div>` +
    `<div class="persona-verdict ${risk[0]}">${markHtml(risk[0])}<span>${risk[1]}</span></div>` +
    `<ul class="facts"><li>EGNOS signal strength vs normal: ${sig}.</li>` +
    `<li>Seen from here, the EGNOS satellites are low in the sky: ${look.map((g) => `PRN ${g.prn} at ${g.el}° elevation (${dir(g.az)})`).join(", ")}. ` +
    `Low-elevation signals arrive close to the horizon, where a ground-based jammer is, so EGNOS is among the first signals an L1 jammer overpowers.</li></ul>`;
}

// ------------------------------------------------------------------ user type (persona)
const PERSONA = {
  farmer: { dev: "RTK / survey / precision farming (multi-band)", air: false },
  drone: { dev: "Phone / basic drone (single-frequency L1/E1)", air: true },
  port: { dev: "Phone / basic drone (single-frequency L1/E1)", air: false },
  airline: { dev: "Aviation (GPS L1 C/A + EGNOS)", air: true },
};
function personaVerdict(place, h, placeCls) {
  const key = $("persona") ? $("persona").value : "";
  const P = PERSONA[key];
  if (!P || !S.gst || typeof deviceVerdicts !== "function") return null;
  const who = T("p_" + key);
  // nearest station that can judge this receiver type (e.g. RTK needs a multi-band station; Vilnius is GPS-only)
  const [plon, plat] = place.geometry.coordinates;
  const ranked = S.gst.features.map((s) => ({ s, d: kmBetween(plat, plon, s.geometry.coordinates[1], s.geometry.coordinates[0]) }))
    .sort((a, b) => a.d - b.d);
  let dev = null, used = null;
  for (const { s, d } of ranked) {
    let gs = null;
    for (let k = 0; k < 4 && !(gs && gs.status !== "none"); k++) gs = stationStatus(s.properties.station_id, h - k * HOUR);
    if (!gs || gs.status === "none") continue;
    const v = deviceVerdicts(gs.bands).find((x) => x.device === P.dev);
    if (v) { dev = v; used = { name: s.properties.name, d: Math.round(d) }; break; }
  }
  let st = dev ? dev.status : null;
  let why = dev ? T("pv_ground", { name: used.name, d: used.d }) : T("pv_noground");
  // airborne users: interference seen by aircraft nearby is directly relevant
  if (P.air && (placeCls === "crit" || placeCls === "warn")) {
    if (!st || st === "usable") st = "degraded";
    why = T("pv_air");
  }
  if (!st) return { who, cls: "none", text: why };
  const cls = { usable: "good", degraded: "warn", unreliable: "crit" }[st];
  return { who, cls, text: `${T("pv_" + st)} ${why}` };
}

function initSearch() {
  const ps = $("persona");
  if (ps) {
    try { ps.value = localStorage.getItem("gtl-persona") || ""; } catch (_) { /* storage blocked */ }
    ps.addEventListener("change", () => { try { localStorage.setItem("gtl-persona", ps.value); } catch (_) { /* */ } if (S.place) checkPlace(S.place, false); });
  }
  const feats = S.sites ? S.sites.features : [];
  $("sites").innerHTML = feats.map((f) => `<option value="${esc(f.properties.name)}">`).join("");
  $("search").addEventListener("submit", (ev) => {
    ev.preventDefault();
    const q = norm($("q").value.trim());
    if (!q) return;
    const f = feats.find((x) => norm(x.properties.name) === q) ||
      feats.find((x) => norm(x.properties.name).includes(q) || norm(x.properties.name_en || "").includes(q));
    if (!f) {
      S.place = null;  // a miss must not bring back the previous place on the next update
      $("search-card").hidden = false; $("search-title").textContent = T("lab_place");
      $("search-body").innerHTML = `<div class="hint">“${esc($("q").value)}” is not in the place list (${feats.length} Lithuanian cities, towns, airports and the Klaipėda seaport).</div>`;
      return;
    }
    checkPlace(f);
  });
}

// ------------------------------------------------------------------ timeline
function buildTimeline() {
  let lo = Infinity, hi = -Infinity;
  if (S.air) for (const t of S.air.hours) { const v = Date.parse(t); lo = Math.min(lo, v); hi = Math.max(hi, v); }
  if (S.gj && S.gj.days.length) lo = Math.min(lo, Date.parse(S.gj.days[0] + "T00:00:00Z"));
  if (S.gts) for (const s of Object.values(S.gts.stations)) {
    if (!s.t.length) continue;
    lo = Math.min(lo, Date.parse(s.t[0])); hi = Math.max(hi, Math.floor(Date.parse(s.t[s.t.length - 1]) / HOUR) * HOUR);
  }
  if (!isFinite(lo)) return false;
  for (let h = Math.floor(lo / HOUR) * HOUR; h <= hi; h += HOUR) S.hours.push(h);
  if (S.air) S.air.hours.forEach((t, i) => S.airIdx.set(Date.parse(t), i));
  // availability strip: blue = air + ground, grey = ground only
  const strip = $("avail");
  const gEnd = S.gts ? Math.max(...Object.values(S.gts.stations).map((s) => Date.parse(s.t[s.t.length - 1]))) : -Infinity;
  strip.innerHTML = S.hours.map((h) => {
    const a = S.airIdx.has(h), j = !a && S.gj && S.gjIdx.has(new Date(h).toISOString().slice(0, 10)), g = h <= gEnd;
    const cv = a && S.air.meta.coverage ? S.air.meta.coverage[new Date(h).toISOString().slice(0, 19) + "Z"] : null;
    const thin = a && S.air.meta.coverage && (!cv || (cv.minutes ?? cv.polls) < 40) && S.airIdx.get(h) !== S.air.hours.length - 1;
    return `<span title="${a ? (thin ? "partial hour" : "live air data") : j ? "daily GPSJam" : g ? "ground only" : ""}" style="background:${a ? (thin ? "#8e8e93" : "#1d1d1f") : j ? "#aeaeb2" : g ? "#e5e5ea" : "transparent"}"></span>`;
  }).join("");
  const sl = $("slider");
  sl.max = S.hours.length - 1;
  // default: latest hour that is complete in the air data AND covered by ground data
  const gEndHour = Math.floor(gEnd / HOUR) * HOUR - HOUR;
  const covOk = (h) => { const cv = S.air.meta.coverage && S.air.meta.coverage[new Date(h).toISOString().slice(0, 19) + "Z"];
    return !S.air.meta.coverage || (cv && (cv.minutes ?? cv.polls) >= 20); };   // skip hours when our collector was offline
  const lastCv = S.air && S.air.meta.coverage && S.air.meta.coverage[S.air.hours[S.air.hours.length - 1]];
  const lastFull = lastCv && (lastCv.minutes ?? 0) >= 40;   // in-progress hour already well covered
  const airDone = S.air ? S.air.hours.slice(0, lastFull ? undefined : -1).map(Date.parse).filter(covOk) : [];
  const both = airDone.filter((h) => h <= gEndHour);
  const pick = both.length && airDone.length && airDone[airDone.length - 1] - both[both.length - 1] <= 2 * HOUR ? both[both.length - 1]
    : airDone.length ? airDone[airDone.length - 1] : S.hours[S.hours.length - 1];
  S.idx = Math.max(0, S.hours.indexOf(pick));
  S.nowIdx = S.idx;   // "now": the traffic layer shows live aircraft from here on
  sl.value = S.idx;
  sl.addEventListener("input", () => { S.idx = +sl.value; update(); });
  const goLive = $("go-live");
  if (goLive) {
    goLive.addEventListener("click", () => { if (S.timer) togglePlay(); S.idx = S.nowIdx; sl.value = S.idx; update(); });
    const mark = () => goLive.setAttribute("aria-pressed", String(S.idx >= S.nowIdx));
    sl.addEventListener("input", mark); setInterval(mark, 1000); mark();
  }
  $("play").addEventListener("click", togglePlay);
  return true;
}

function togglePlay() {
  const btn = $("play");
  if (S.timer) { clearInterval(S.timer); S.timer = null; btn.textContent = "▶"; btn.setAttribute("aria-label", "Play"); return; }
  // play the 24 hours ending at the selected hour (or starting there when looking back in history)
  const end = S.idx;  // play the 24 hours up to the selected hour (matches the button tooltip)
  S.idx = Math.max(0, end - 23); $("slider").value = S.idx; update();
  btn.textContent = "⏸"; btn.setAttribute("aria-label", "Pause");
  S.timer = setInterval(() => {
    if (S.idx >= end) { togglePlay(); return; }
    S.idx++; $("slider").value = S.idx; update();
  }, 300);
}

// ------------------------------------------------------------------ freshness chips
function chip(text, cls) { const c = document.createElement("span"); c.className = "chip " + (cls || ""); c.textContent = text; $("freshness").appendChild(c); }
function freshness() {
  const now = Date.now();
  if (S.air) {
    const last = Date.parse(S.air.meta.last_poll), age = (now - last) / 60e3;
    chip(`${T("chip_air")} ${fmtLT(last).slice(-5)}${age > AIR_STALE_MIN ? ` · ${T("old_h", { h: Math.round(age / 60) })}` : ""}`, age > AIR_STALE_MIN ? "stale" : "");
  } else chip("Air data missing", "missing");
  if (S.gts) {
    const last = Math.max(...Object.values(S.gts.stations).map((s) => Date.parse(s.t[s.t.length - 1]))), age = (now - last) / 60e3;
    chip(`${T("chip_gnd")} ${fmtLT(last).slice(-5)}${age > GROUND_STALE_MIN ? ` · ${T("old_h", { h: Math.round(age / 60) })}` : ""}`, age > GROUND_STALE_MIN ? "stale" : "");
  } else chip("Ground data missing", "missing");
  if (!S.impact) chip("Impact data missing", "missing");
}

// ------------------------------------------------------------------ offline (RRT rule 2)
function offlineBanner() {
  const b = $("offline");
  const cached = S.fromCache;
  if (!navigator.onLine || cached) {
    b.hidden = false;
    b.textContent = (navigator.onLine ? "Showing cached data" : "Offline") +
      (cached ? ` — data saved on this device at ${fmt(Date.parse(cached))} UTC` : " — no cached data yet") +
      ". The map background may be incomplete; verdicts below still work.";
  } else b.hidden = true;
}

/** Offline pack: one GeoJSON file for field crews — last 24 h risk per cell, place verdicts, events. */
function downloadPack() {
  const h = S.hours[S.idx], from = h - 23 * HOUR;
  const feats = [];
  if (S.grid && S.air) for (const f of S.grid.features) {
    const id = f.properties.h3;
    let red = 0, data = 0, spoof = 0, last = null;
    for (let hh = from; hh <= h; hh += HOUR) {
      if (airSrcAt(hh) !== "live") continue;  // GPSJam daily values are not hourly — do not count them 24 times
      const a = airPct(id, hh);
      if (a.pct != null) { data++; last = a.pct; if (a.pct >= S.air.thresholds.red) red++; }
      if (a.spoof) spoof += a.spoof;
    }
    if (!data && !spoof) continue;
    const imp = S.impact && S.impact.cells[id];
    feats.push({ type: "Feature", geometry: f.geometry, properties: {
      kind: "air_cell", h3: id, hours_with_interference_24h: red, hours_with_data_24h: data,
      spoof_jumps_24h: spoof, last_pct_degraded: last,
      risk: spoof ? "possible spoofing" : red ? "interference" : "ok",
      population: imp ? imp.population : null, cropland_ha: imp ? imp.cropland_ha : null } });
  }
  for (const f of S.sites ? S.sites.features : []) {
    const v = placeVerdict(f, h);
    feats.push({ type: "Feature", geometry: f.geometry, properties: {
      kind: "key_site", name: f.properties.name, type: f.properties.type, verdict: v.head, details: v.facts } });
  }
  for (const f of S.gst ? S.gst.features : []) {
    const s = stationStatus(f.properties.station_id, h);
    feats.push({ type: "Feature", geometry: f.geometry, properties: {
      kind: "ground_station", station_id: f.properties.station_id, name: f.properties.name, status: s.status, verdict: s.verdict } });
  }
  const events = S.events.filter((e) => Date.parse(e.end) > from && Date.parse(e.start) <= h + HOUR);
  const pack = { type: "FeatureCollection",
    name: "GNSS Trust LT offline pack",
    generated_utc: new Date().toISOString(), window_utc: [fmt(from), fmt(h + HOUR)],
    how_to_read: "risk per H3 cell from aircraft GNSS integrity (NACp) over the last 24 h; key_site verdicts; " +
      "ground station signal status (GPS vs Galileo). Open in any GIS / map app that reads GeoJSON.",
    sources: ["EUREF EPN RINEX", "adsb.lol (ODbL)", "adsb.fi open data (non-commercial)", "GPSJAM daily maps (gpsjam.org)", "ESA WorldCover 2021 (Copernicus Sentinel-1/2)",
      "GHSL GHS-POP 2025 (JRC / Copernicus EMS)", "OpenStreetMap (ODbL)"],
    events, features: feats };
  const blob = new Blob([JSON.stringify(pack)], { type: "application/geo+json" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = `gnss-trust-lt-offline-pack-${new Date(h + HOUR).toISOString().slice(0, 13).replace(/[-T]/g, "")}Z.geojson`;
  document.body.appendChild(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(a.href), 2000);
}

// ------------------------------------------------------------------ guided demo (90-second jury story)
function latestRedHour() {
  // latest completed live hour with the most interference cells
  if (!S.air) return null;
  let best = null;
  for (let i = S.air.hours.length - 2; i >= Math.max(0, S.air.hours.length - 8); i--) {
    const h = Date.parse(S.air.hours[i]);
    const red = Object.values(S.air.cells).filter((c) => c.pct[i] != null && c.pct[i] >= 10).length;
    if (!best || red > best.red) best = { h, red };
  }
  return best && best.h;
}
const TOUR = [
  { t: "<b>The problem.</b> Aircraft over the Baltic report degraded satellite positioning. Each hexagon is about 40 km; red means at least 10 % of aircraft (and at least two of them) lost GNSS accuracy in that hour. Live ADS-B data, refreshed every 30 minutes.",
    go: () => { const h = latestRedHour(); if (h) jumpTo(h); showTab("overview"); map.flyTo([56.0, 21.5], 6, { duration: 0.8 }); } },
  { t: "<b>Positioning can lie.</b> An airliner at cruise altitude suddenly reports itself parked at a fixed point at near-zero speed, then jumps back to its route: a pattern consistent with spoofing. We flag it where the aircraft really was.",
    go: () => {
      applyHashString("event=spoofing");
      setTimeout(() => {
        // open the flagged position's details and show the event in the list
        const e = S.events.filter((x) => x.type === "spoofing").sort((a, b) => Date.parse(b.start) - Date.parse(a.start))[0];
        if (e && hexLayer) hexLayer.eachLayer((l) => { if (l.feature.properties.h3 === e.h3[0]) l.openTooltip(l.getBounds().getCenter()); });
        showTab("events");
        const card = e && document.querySelector(`.ev[data-i="${S.events.indexOf(e)}"]`);
        if (card) { card.classList.add("active"); card.scrollIntoView({ block: "center" }); }
      }, 900);
    } },
  { t: "<b>Which signal still works?</b> Redzikowo reference station, 23 Nov: GPS L1/L2 and Galileo E1 dropped 10–13 dB, while the L5/E5 band lost only about 3 dB: GPS L5 stayed usable, Galileo E5a/E5b degraded but still tracked. It is the frequency band that matters. The panel translates this for phones, drones, RTK tractors and aircraft.",
    go: () => applyHashString("event=ground") },
  { t: "<b>Ground check.</b> At every station we compute GPS-only and Galileo-only positions. So far there is no sign of spoofing in the station positions on the days checked.",
    go: () => { applyHashString("event=ground"); setTimeout(() => { const el = [...document.querySelectorAll("#station-verdict .card-label")].find((x) => x.textContent.startsWith("Position")); if (el) el.scrollIntoView({ behavior: "smooth", block: "start" }); }, 600); } },
  { t: "<b>A user's question.</b> A port operator checks Klaipėda (23 Nov): the daily air map shows interference nearby, and it recurs on most days of the last two weeks. The card adds the nearest ground station's signals, what that means for each receiver type, and Copernicus exposure figures.",
    go: () => applyHashString("h=2026-11-23T11&place=Klaipeda") },
  { t: "<b>When the network is down.</b> The dashboard keeps working offline from its cache, and crews can download an offline pack. Every layer shows how fresh its data is, and nothing is invented: grey means unknown.",
    go: () => {
      const h = latestRedHour(); if (h) jumpTo(h); showTab("overview");
      ["pack", "freshness"].forEach((id) => { const el = $(id); el.classList.add("tour-highlight"); setTimeout(() => el.classList.remove("tour-highlight"), 6000); });
    } },
];
let tourIdx = -1;
function applyHashString(hs) { history.replaceState(null, "", "#" + hs); applyHash(); }
function tourShow(i) {
  tourIdx = Math.max(0, Math.min(TOUR.length - 1, i));
  $("tour").hidden = false;
  $("tour-step").textContent = `Guided demo · ${tourIdx + 1} / ${TOUR.length}`;
  $("tour-text").innerHTML = TOUR[tourIdx].t;
  $("tour-prev").disabled = tourIdx === 0;
  $("tour-next").textContent = tourIdx === TOUR.length - 1 ? T("finish") : T("next");
  $("tour-prev").textContent = T("back"); $("tour-close").textContent = T("close");
  TOUR[tourIdx].go();
}
function tourEnd() { $("tour").hidden = true; tourIdx = -1; }

// ------------------------------------------------------------------ deep links (demo bookmarks)
// #event=spoofing|ground|air-worst|EV-xxx · #place=Klaipeda · #station=REDZ00POL · #h=2026-11-28T10
function applyHash() {
  const q = new URLSearchParams(location.hash.slice(1));
  if (q.get("h")) {
    const ms = Date.parse(q.get("h").length <= 13 ? q.get("h") + ":00:00Z" : q.get("h"));
    const i = S.hours.indexOf(Math.floor(ms / HOUR) * HOUR);
    if (i >= 0) { S.idx = i; $("slider").value = i; }
  }
  const ev = q.get("event");
  if (ev) {
    const byTime = (a, b) => Date.parse(b.start) - Date.parse(a.start);
    let e = null;
    if (ev === "spoofing") e = S.events.filter((x) => x.type === "spoofing").sort(byTime)[0];
    else if (ev === "ground") e = S.events.filter((x) => x.source !== "air").sort(byTime)[0];
    else if (ev === "air-worst") e = S.events.filter((x) => x.source === "air" && x.type !== "spoofing")
      .sort((a, b) => (b.air?.cell_hours || 0) - (a.air?.cell_hours || 0) || byTime(a, b))[0];
    else e = S.events.find((x) => x.event_id === ev);
    if (e) { jumpTo(Date.parse(e.start), e.station_id, e); return; }
    alertMsg(`Deep link: no event matching "${ev}" in the current data.`);
  }
  if (q.get("station") && stationMarkers[q.get("station")]) {
    S.place = null;
    map.flyTo(stationMarkers[q.get("station")].getLatLng(), 7, { duration: 0.8 }); selectStation(q.get("station"));
  }
  update();
  if (q.get("place") && S.sites) {
    const n = norm(q.get("place"));
    const f = S.sites.features.find((x) => norm(x.properties.name).includes(n));
    if (f) checkPlace(f);
    else alertMsg(`Deep link: no key site matching "${q.get("place")}".`);
  }
}

// ------------------------------------------------------------------ boot
(async function main() {
  if (typeof L === "undefined") { alertMsg("Map library could not load (offline?). Data panels still work."); }
  const [grid, air, gst, gts, gev, fev, imp, sites, gj, fpr] = await Promise.all([
    load("hex_grid.geojson"), load("air_timeseries.json"), load("ground_stations.geojson"),
    load("ground_timeseries.json"), load("ground_events.json"), load("events.json"),
    load("impact.json"), load("key_sites.geojson"), load("gpsjam_daily.json"), load("footprints.json"),
  ]);
  S.fp = fpr.data ? fpr.data.hours : null;
  load("position_check.json").then((r) => { S.pos = r.data || null; if (S.station) renderStation(); });
  S.gj = gj.data || null;
  S.gjIdx = new Map(S.gj ? S.gj.days.map((d, i) => [d, i]) : []);
  const need = { "hex_grid.geojson": grid, "air_timeseries.json": air, "ground_stations.geojson": gst, "ground_timeseries.json": gts };
  for (const [n, r] of Object.entries(need)) if (r.missing) alertMsg(`Missing data file data/${n} — that layer is not shown.`);
  S.grid = grid.data || null; S.air = air.data || null; S.gst = gst.data || null; S.gts = gts.data || null;
  S.impact = imp.data || null; S.sites = sites.data || null;
  if (fev.data) { S.events = fev.data; S.eventsSource = "fused air + ground (events.json)"; }
  else if (gev.data) { S.events = gev.data; S.eventsSource = "ground stations (ground_events.json)"; }

  freshness();
  offlineBanner();
  window.addEventListener("online", offlineBanner);
  window.addEventListener("offline", offlineBanner);
  $("pack").addEventListener("click", downloadPack);
  $("about-btn").addEventListener("click", () => $("about").showModal());
  document.querySelectorAll(".tab").forEach((t) => t.addEventListener("click", () => showTab(t.dataset.tab)));
  $("tour-btn").addEventListener("click", () => tourShow(0));
  $("tour-next").addEventListener("click", () => (tourIdx >= TOUR.length - 1 ? tourEnd() : tourShow(tourIdx + 1)));
  $("tour-prev").addEventListener("click", () => tourShow(tourIdx - 1));
  $("tour-close").addEventListener("click", tourEnd);
  document.addEventListener("keydown", (k) => { if (tourIdx < 0) return; if (k.key === "ArrowRight") $("tour-next").click(); if (k.key === "ArrowLeft") $("tour-prev").click(); if (k.key === "Escape") tourEnd(); });
  if (window.innerWidth < 900) { const lg = document.querySelector(".legend"); if (lg) lg.open = false; }
  applyStaticI18n();
  $("lang-btn").textContent = T("lang_btn");
  $("tour-btn").textContent = T("tour_btn");
  $("lang-btn").addEventListener("click", () => {
    setLang(LANG === "lt" ? "en" : "lt");
    $("lang-btn").textContent = T("lang_btn");
    $("freshness").innerHTML = ""; freshness(); $("tour-btn").textContent = T("tour_btn");
    if (S.hours.length) { renderEvents(); if (S.place) checkPlace(S.place, false); else update(); if (S.station && !S.place) renderStation(); }
  });
  if ("serviceWorker" in navigator) navigator.serviceWorker.register("sw.js").catch((e) => console.warn("SW not registered:", e));
  if (typeof L !== "undefined") {
    initMap(); drawHexes(); drawStations(); drawSites();
  }
  if (!buildTimeline()) { alertMsg("No time series data at all — nothing to show."); return; }
  renderEvents();
  initSearch();
  if (!S.sites) { $("q").placeholder = "Search unavailable — key sites missing"; $("q").disabled = true; }
  update();
  // show the Vilnius station by default (fallback: first station)
  const hNow = S.hours[S.idx];
  const withData = (id) => stationStatus(id, hNow).status !== "none";
  const prefer = ["VLNS00LTU", "VAIN00LVA", "DLKS00LVA", "SWKI00POL"].concat(S.gst ? S.gst.features.map((f) => f.properties.station_id) : []);
  const firstId = prefer.find((id) => stationMarkers[id] && withData(id)) || prefer.find((id) => stationMarkers[id]);
  const first = firstId && S.gst.features.find((f) => f.properties.station_id === firstId);
  if (first) selectStation(first.properties.station_id);
  applyHash();
  window.addEventListener("hashchange", applyHash);
})();
