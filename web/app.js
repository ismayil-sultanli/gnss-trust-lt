/* GNSS Trust LT dashboard — reads only real files from ../data/ (no build step).
   Missing or stale data is shown loudly (RRT rule 4), never hidden or invented. */
"use strict";

const DATA = "../data/";
const HOUR = 3600e3;
const DROP_UNRELIABLE = 6, DROP_DEGRADED = 3;     // same thresholds as ground/process.py
const AIR_STALE_MIN = 90, GROUND_STALE_MIN = 180;

const BAND_LABEL = { GPS_L1: "GPS L1", GPS_L2: "GPS L2", GPS_L5: "GPS L5", GAL_E1: "Galileo E1",
  GAL_E5a: "Galileo E5a", GAL_E5b: "Galileo E5b", GAL_E6: "Galileo E6" };
const BAND_ORDER = ["GPS_L1", "GPS_L2", "GPS_L5", "GAL_E1", "GAL_E5a", "GAL_E5b", "GAL_E6"];
// Fixed colour per band (entity), validated categorical order; hidden-by-default bands toggle via legend.
const BAND_STYLE = {
  GPS_L1: { color: "#2a78d6", show: true }, GAL_E1: { color: "#eb6834", show: true },
  GAL_E5a: { color: "#1baf7a", show: true }, GPS_L5: { color: "#eda100", show: true },
  GPS_L2: { color: "#e87ba4", show: false }, GAL_E5b: { color: "#008300", show: false },
  GAL_E6: { color: "#6250d6", show: false },
};
const STATUS_COLOR = { usable: "#0ca30c", degraded: "#fab219", unreliable: "#d03b3b", none: "#b9b8b2" };
const STATUS_RANK = { none: -1, usable: 0, degraded: 1, unreliable: 2 };

const S = { hours: [], idx: 0, air: null, airIdx: new Map(), grid: null, gst: null, gts: null,
  events: [], eventsSource: null, impact: null, sites: null, station: null, chart: null, timer: null };

const $ = (id) => document.getElementById(id);
const fmt = (ms) => new Date(ms).toISOString().slice(0, 16).replace("T", " ");
const fmtDay = (ms) => new Date(ms).toISOString().slice(5, 16).replace("T", " ");
const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const n0 = (x) => Math.round(x).toLocaleString("en-US");

function alertMsg(text) {
  const d = document.createElement("div");
  d.textContent = "⚠ " + text;
  $("alerts").appendChild(d);
}

async function load(name) {
  try {
    const r = await fetch(DATA + name, { cache: "no-cache" });
    if (!r.ok) return { missing: true, status: r.status };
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
  return ["unreliable", "degraded", "usable"].filter((k) => groups[k].length)
    .map((k) => `${groups[k].join(", ")} ${k}`).join("; ");
}

function eventsAt(st, h) {
  return S.events.filter((e) => e.station_id === st && Date.parse(e.start) < h + HOUR && Date.parse(e.end) > h);
}

/** Status of a station for hour h: a detected event wins (1-min detection); otherwise hourly mean drop. */
function stationStatus(st, h) {
  const ev = eventsAt(st, h);
  if (ev.length) {
    const e = ev.reduce((a, b) => (Object.values(b.status || {}).filter((x) => x === "unreliable").length >
      Object.values(a.status || {}).filter((x) => x === "unreliable").length ? b : a));
    const worst = Object.values(e.status || {}).reduce((a, b) => (STATUS_RANK[b] > STATUS_RANK[a] ? b : a), "usable");
    return { status: worst, bands: e.status, drops: e.drop_db, verdict: e.verdict, event: e };
  }
  const s = groundIndex(st);
  if (!s || h < s._t0 || h > s._tN) return { status: "none", bands: {}, drops: {}, verdict: "No ground data for this hour" };
  const i0 = Math.round((h - s._t0) / (5 * 60e3));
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
  if (!any) return { status: "none", bands: {}, drops: {}, verdict: "No ground data for this hour" };
  const worst = Object.values(bands).reduce((a, b) => (STATUS_RANK[b] > STATUS_RANK[a] ? b : a), "usable");
  return { status: worst, bands, drops, verdict: verdictText(bands) };
}

// ------------------------------------------------------------------ map
let map, hexLayer, spoofLayer, stationLayer, siteLayer;
const stationMarkers = {};

function airCell(h3) { return S.air ? S.air.cells[h3] : null; }
function airPct(h3, h) {
  const i = S.airIdx.get(h);
  const c = airCell(h3);
  return i == null || !c ? { pct: null, n: 0, spoof: null, has: false } :
    { pct: c.pct[i], n: c.n[i], spoof: c.spoof ? c.spoof[i] : null, has: true };
}
function hexStyle(p) {
  if (p.pct == null) return { color: "#a8a7a1", weight: 0.3, fillColor: "#b9b8b2", fillOpacity: p.has ? 0.10 : 0.02 };
  const t = S.air.thresholds;
  const col = p.pct >= t.red ? STATUS_COLOR.unreliable : p.pct >= t.yellow ? STATUS_COLOR.degraded : STATUS_COLOR.usable;
  return { color: "#ffffff", weight: 1, fillColor: col, fillOpacity: p.pct >= t.yellow ? 0.6 : 0.35 };
}

function initMap() {
  map = L.map("map", { zoomControl: true, preferCanvas: false }).setView([55.6, 22.8], 6);
  L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
    maxZoom: 12,
    attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
  }).addTo(map);
  // Lithuania focus box (AOI used for impact)
  L.rectangle([[53.7, 20.5], [56.6, 27.0]], { color: "#2a78d6", weight: 1.5, dashArray: "6 4", fill: false, interactive: false })
    .addTo(map).bindTooltip("Lithuania focus area");
}

function drawHexes() {
  if (!S.grid || !S.air) return;
  hexLayer = L.geoJSON(S.grid, {
    style: (f) => hexStyle(airPct(f.properties.h3, S.hours[S.idx])),
    onEachFeature: (f, layer) => {
      layer.bindTooltip(() => {
        const p = airPct(f.properties.h3, S.hours[S.idx]);
        if (!p.has) return "No air data for this hour";
        if (p.pct == null) return `Not enough aircraft (${p.n} &lt; 3)`;
        return `<b>${p.pct}%</b> of ${p.n} aircraft with degraded GNSS` + (p.spoof ? `<br>⚠ ${p.spoof} aircraft with impossible position jump` : "");
      }, { sticky: true });
    },
  }).addTo(map);
  spoofLayer = L.layerGroup().addTo(map);
}

function drawStations() {
  if (!S.gst) return;
  stationLayer = L.layerGroup().addTo(map);
  for (const f of S.gst.features) {
    const p = f.properties, [lon, lat] = f.geometry.coordinates;
    const m = L.circleMarker([lat, lon], { radius: 9, weight: 3, color: "#ffffff", fillColor: STATUS_COLOR.none, fillOpacity: 1 });
    m.bindTooltip(() => {
      const s = stationStatus(p.station_id, S.hours[S.idx]);
      return `<b>${esc(p.name)}</b> (${esc(p.country)}) — ${esc(s.verdict)}`;
    });
    m.on("click", () => selectStation(p.station_id));
    m.addTo(stationLayer);
    stationMarkers[p.station_id] = m;
  }
}

function drawSites() {
  if (!S.sites) return;
  siteLayer = L.layerGroup().addTo(map);
  const icon = { airport: "✈", port: "⚓", hospital: "✚", city: "●" };
  for (const f of S.sites.features) {
    const p = f.properties, [lon, lat] = f.geometry.coordinates;
    L.marker([lat, lon], { icon: L.divIcon({ className: "site-icon", html: icon[p.type] || "●", iconSize: [16, 16] }) })
      .bindTooltip(esc(p.name)).addTo(siteLayer);
  }
}

// ------------------------------------------------------------------ update per hour
function update() {
  const h = S.hours[S.idx];
  $("timelabel").textContent = fmt(h) + " UTC";
  $("now-time").textContent = `${fmt(h)}–${fmt(h + HOUR).slice(11)}`;

  // air
  let red = 0, withData = 0;
  const hasAir = S.airIdx.has(h);
  if (hexLayer) {
    spoofLayer.clearLayers();
    hexLayer.eachLayer((layer) => {
      const id = layer.feature.properties.h3;
      const p = airPct(id, h);
      layer.setStyle(hexStyle(p));
      if (p.pct != null) { withData++; if (p.pct >= S.air.thresholds.red) red++; }
      if (p.spoof > 0) {
        const [lon, lat] = layer.feature.properties.center;
        L.marker([lat, lon], { icon: L.divIcon({ className: "spoof-marker", html: "⚠", iconSize: [16, 16] }), interactive: false }).addTo(spoofLayer);
      }
    });
  }
  $("kpi-red").textContent = hasAir ? String(red) : "—";
  $("kpi-cov").textContent = hasAir ? String(withData) : "—";
  const note = $("air-note");
  if (!S.air) { note.className = "note warn"; note.textContent = "Air layer missing — see warning above."; }
  else if (!hasAir) {
    note.className = "note warn";
    note.textContent = `No air data for this hour. Live ADS-B collection started ${fmt(Date.parse(S.air.meta.first_poll))} UTC; ` +
      "historical ADS-B archives were too large to download (≈3.5 GB/day). Ground stations still show this hour.";
  } else if (S.airIdx.get(h) === S.air.hours.length - 1) {
    note.className = "note"; note.textContent = `Hour in progress — last poll ${fmt(Date.parse(S.air.meta.last_poll)).slice(11)} UTC.`;
  } else { note.className = "note"; note.textContent = `Cells need ≥ 3 aircraft in the hour to be coloured.`; }

  // ground
  let degraded = 0, known = 0;
  for (const [st, m] of Object.entries(stationMarkers)) {
    const s = stationStatus(st, h);
    m.setStyle({ fillColor: STATUS_COLOR[s.status] });
    if (s.status !== "none") known++;
    if (s.status === "degraded" || s.status === "unreliable") degraded++;
  }
  $("kpi-st").textContent = known ? `${degraded} / ${known}` : "—";

  updateImpact(h, hasAir);
  if (S.station) renderStation();
  document.querySelectorAll(".ev").forEach((el) => {
    const on = Date.parse(el.dataset.start) < h + HOUR && Date.parse(el.dataset.end) > h;
    el.style.borderColor = on ? "var(--crit)" : "";
  });
}

function updateImpact(h, hasAir) {
  const body = $("impact-body");
  if (!S.impact) return;
  if (!hasAir) { body.className = "waiting"; body.textContent = "No air data for this hour."; return; }
  let crop = 0, built = 0, pop = 0, cells = 0;
  for (const [id, v] of Object.entries(S.impact.cells || {})) {
    const p = airPct(id, h);
    if (p.pct != null && p.pct >= S.air.thresholds.red) {
      cells++; crop += v.cropland_ha || 0; built += v.built_up_ha || 0; pop += v.population || 0;
    }
  }
  body.className = "";
  body.innerHTML = cells
    ? `<div class="kpis"><div class="kpi"><div class="kpi-val">${n0(crop)}</div><div class="kpi-lab">ha cropland</div></div>` +
      `<div class="kpi"><div class="kpi-val">${n0(built)}</div><div class="kpi-lab">ha built-up</div></div>` +
      `<div class="kpi"><div class="kpi-val">${n0(pop)}</div><div class="kpi-lab">people</div></div></div>` +
      `<div class="note">Under ${cells} interference cell(s) inside the Lithuania focus area.</div>`
    : `<div class="hint">No interference cell inside the Lithuania focus area this hour.</div>`;
}

// ------------------------------------------------------------------ station panel + chart
function selectStation(st) {
  S.station = st;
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
    const x0 = x.getPixelForValue(opts.h), x1 = x.getPixelForValue(opts.h + HOUR);
    ctx.fillStyle = "rgba(42,120,214,0.10)";
    ctx.fillRect(Math.max(x0, a.left), a.top, Math.min(x1, a.right) - Math.max(x0, a.left), a.bottom - a.top);
    ctx.restore();
  },
};

function renderStation() {
  const st = S.station, h = S.hours[S.idx];
  const f = S.gst.features.find((x) => x.properties.station_id === st);
  const p = f.properties;
  $("station-title").textContent = `Ground station · ${p.name} (${p.country}) · ${st}`;
  const s = groundIndex(st);
  const res = stationStatus(st, h);

  const lo = h - 24 * HOUR, hi = h + 24 * HOUR;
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
  $("station-body").innerHTML = `<div class="hint">Change in signal strength vs. this station's normal (dB-Hz), 5-min means, ±24 h around the selected hour (shaded). ` +
    `Receiver: ${esc(p.receiver || "?")}. ${p.signals.length < 4 ? "This receiver tracks GPS only — no Galileo comparison here." : ""}</div>`;

  const cfg = {
    type: "line",
    data: { datasets },
    options: {
      animation: false, responsive: true, maintainAspectRatio: false, parsing: false, normalized: true,
      interaction: { mode: "index", intersect: false },
      scales: {
        x: { type: "linear", min: lo, max: hi, grid: { color: "#eeede9" },
          ticks: { stepSize: 12 * HOUR, callback: (v) => fmtDay(v), color: "#52514e", font: { size: 11 } } },
        y: { suggestedMin: -8, suggestedMax: 3, grid: { color: "#eeede9" },
          title: { display: true, text: "Δ C/N0 (dB-Hz)", color: "#52514e" }, ticks: { color: "#52514e" } },
      },
      plugins: {
        legend: { position: "bottom", labels: { boxWidth: 12, boxHeight: 2, color: "#0b0b0b", font: { size: 11 } } },
        tooltip: { callbacks: { title: (it) => (it.length ? fmt(it[0].parsed.x) + " UTC" : ""),
          label: (it) => `${it.dataset.label}: ${it.parsed.y == null ? "no data" : (it.parsed.y > 0 ? "+" : "") + it.parsed.y + " dB-Hz"}` } },
        markers: { h },
      },
    },
    plugins: [markerPlugin],
  };
  if (S.chart) S.chart.destroy();
  S.chart = new Chart($("chart"), cfg);

  const cls = { usable: "good", degraded: "warn", unreliable: "crit", none: "none" }[res.status];
  const icon = { usable: "✅", degraded: "⚠️", unreliable: "⛔", none: "…" }[res.status];
  const head = res.event
    ? `Event ${fmt(Date.parse(res.event.start)).slice(11)}–${fmt(Date.parse(res.event.end)).slice(11)} UTC (detected on 1-min data)`
    : (res.status === "none" ? "" : "Hourly mean vs normal");
  const rows = BAND_ORDER.filter((b) => res.bands[b]).map((b) =>
    `<li><span>${BAND_LABEL[b]} — ${res.bands[b]}</span><span>${res.drops[b] == null ? "n/a" : (res.drops[b] > 0 ? "+" : "") + res.drops[b] + " dB-Hz"}</span></li>`).join("");
  $("station-verdict").innerHTML = `<div class="verdict ${cls}"><span>${icon}</span><span>${esc(res.verdict)}</span></div>` +
    (head ? `<div class="note">${esc(head)}</div>` : "") + (rows ? `<ul class="bands">${rows}</ul>` : "");
}

// ------------------------------------------------------------------ events list
function renderEvents() {
  const body = $("events-body");
  if (!S.events.length) {
    body.className = "hint";
    body.textContent = S.eventsSource ? "No interference events detected in the loaded data." : "⏳ waiting for events data.";
    return;
  }
  body.className = "";
  const name = (id) => (S.gst.features.find((f) => f.properties.station_id === id) || { properties: { name: id } }).properties.name;
  body.innerHTML = `<div class="note" style="margin:0 0 8px">${S.events.length} event(s) · source: ${esc(S.eventsSource)}</div>` +
    S.events.slice().sort((a, b) => Date.parse(b.start) - Date.parse(a.start)).map((e, i) =>
      `<div class="ev" tabindex="0" data-i="${i}" data-start="${esc(e.start)}" data-end="${esc(e.end)}" data-st="${esc(e.station_id || "")}">
        <div class="ev-head"><span>${fmt(Date.parse(e.start))} UTC · ${e.duration_min ?? ""} min</span><span class="sev ${esc(e.severity)}">${esc(e.severity)}</span></div>
        <div class="ev-title">${e.station_id ? "Ground · " + esc(name(e.station_id)) : "Air"}${e.source ? " · " + esc(e.source) : ""}</div>
        <div class="ev-verdict">${esc(e.verdict)}</div></div>`).join("");
  body.querySelectorAll(".ev").forEach((el) => {
    const go = () => jumpTo(Date.parse(el.dataset.start), el.dataset.st);
    el.addEventListener("click", go);
    el.addEventListener("keydown", (k) => { if (k.key === "Enter") go(); });
  });
}

function jumpTo(ms, st) {
  const h = Math.floor(ms / HOUR) * HOUR;
  const i = S.hours.indexOf(h);
  if (i >= 0) { S.idx = i; $("slider").value = i; }
  if (st && stationMarkers[st]) { map.flyTo(stationMarkers[st].getLatLng(), 7, { duration: 0.8 }); selectStation(st); }
  update();
}

// ------------------------------------------------------------------ timeline
function buildTimeline() {
  let lo = Infinity, hi = -Infinity;
  if (S.air) for (const t of S.air.hours) { const v = Date.parse(t); lo = Math.min(lo, v); hi = Math.max(hi, v); }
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
    const a = S.airIdx.has(h), g = h <= gEnd;
    return `<span style="background:${a ? "#2a78d6" : g ? "#cfcdc6" : "transparent"}"></span>`;
  }).join("");
  const sl = $("slider");
  sl.max = S.hours.length - 1;
  // default: latest hour that is complete in the air data AND covered by ground data
  const gEndHour = Math.floor(gEnd / HOUR) * HOUR - HOUR;
  const airDone = S.air ? S.air.hours.slice(0, -1).map(Date.parse) : [];  // last air hour is in progress
  const both = airDone.filter((h) => h <= gEndHour);
  const pick = both.length ? both[both.length - 1] : airDone.length ? airDone[airDone.length - 1] : S.hours[S.hours.length - 1];
  S.idx = Math.max(0, S.hours.indexOf(pick));
  sl.value = S.idx;
  sl.addEventListener("input", () => { S.idx = +sl.value; update(); });
  $("play").addEventListener("click", togglePlay);
  return true;
}

function togglePlay() {
  const btn = $("play");
  if (S.timer) { clearInterval(S.timer); S.timer = null; btn.textContent = "▶"; btn.setAttribute("aria-label", "Play"); return; }
  if (S.idx >= S.hours.length - 1) S.idx = 0;
  btn.textContent = "⏸"; btn.setAttribute("aria-label", "Pause");
  S.timer = setInterval(() => {
    if (S.idx >= S.hours.length - 1) { togglePlay(); return; }
    S.idx++; $("slider").value = S.idx; update();
  }, 500);
}

// ------------------------------------------------------------------ freshness chips
function chip(text, cls) { const c = document.createElement("span"); c.className = "chip " + (cls || ""); c.textContent = text; $("freshness").appendChild(c); }
function freshness() {
  const now = Date.now();
  if (S.air) {
    const last = Date.parse(S.air.meta.last_poll), age = (now - last) / 60e3;
    chip(`Air: last poll ${fmt(last).slice(5)} UTC${age > AIR_STALE_MIN ? ` (${Math.round(age / 60)} h old)` : ""}`, age > AIR_STALE_MIN ? "stale" : "");
  } else chip("Air: missing", "missing");
  if (S.gts) {
    const last = Math.max(...Object.values(S.gts.stations).map((s) => Date.parse(s.t[s.t.length - 1]))), age = (now - last) / 60e3;
    chip(`Ground: up to ${fmt(last).slice(5)} UTC${age > GROUND_STALE_MIN ? ` (${Math.round(age / 60)} h old)` : ""}`, age > GROUND_STALE_MIN ? "stale" : "");
  } else chip("Ground: missing", "missing");
  if (!S.impact) chip("Impact: waiting", "stale");
}

// ------------------------------------------------------------------ boot
(async function main() {
  if (typeof L === "undefined") { alertMsg("Map library could not load (offline?). Data panels still work."); }
  const [grid, air, gst, gts, gev, fev, imp, sites] = await Promise.all([
    load("hex_grid.geojson"), load("air_timeseries.json"), load("ground_stations.geojson"),
    load("ground_timeseries.json"), load("ground_events.json"), load("events.json"),
    load("impact.json"), load("key_sites.geojson"),
  ]);
  const need = { "hex_grid.geojson": grid, "air_timeseries.json": air, "ground_stations.geojson": gst, "ground_timeseries.json": gts };
  for (const [n, r] of Object.entries(need)) if (r.missing) alertMsg(`Missing data file data/${n} — that layer is not shown.`);
  S.grid = grid.data || null; S.air = air.data || null; S.gst = gst.data || null; S.gts = gts.data || null;
  S.impact = imp.data || null; S.sites = sites.data || null;
  if (fev.data) { S.events = fev.data; S.eventsSource = "fused air + ground (events.json)"; }
  else if (gev.data) { S.events = gev.data; S.eventsSource = "ground stations (ground_events.json)"; }

  freshness();
  if (typeof L !== "undefined") {
    initMap(); drawHexes(); drawStations(); drawSites();
  }
  if (!buildTimeline()) { alertMsg("No time series data at all — nothing to show."); return; }
  renderEvents();
  update();
  // show the Vilnius station by default (fallback: first station)
  const first = S.gst && (S.gst.features.find((f) => f.properties.station_id === "VLNS00LTU") || S.gst.features[0]);
  if (first) selectStation(first.properties.station_id);
})();
