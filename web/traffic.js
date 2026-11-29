/* Live traffic layer.
   LIVE: our collector's newest positions, pushed every 60 s to branch `live` (air/live_push.py) and read from
   raw.githubusercontent.com every 20 s. Between updates each aircraft is moved along its OWN reported ground
   speed and track (max 4 min), like any flight tracker; the fix age is shown in the tooltip.
   REPLAY (fallback when the live feed is missing or > 15 min old): data/aircraft_tracks.json, last 2 h.
   Colour = GNSS state the aircraft broadcasts; icon shape = aircraft kind (ADS-B emitter category). */
"use strict";

const LIVE_URL = "https://raw.githubusercontent.com/ismayil-sultanli/gnss-trust-lt/live/live.json";
const TR = { mode: null, live: null, data: null, layer: null, marks: new Map(), on: false, clock: 0, raf: null, last: 0,
  speed: 10, spoofLayer: null, spoofOn: false };
// colours chosen to read on the grey base map: filled green / red / purple, unknown = white with dark outline
const TR_COL = { ok: "#0b8a3a", bad: "#e0201b", spoof: "#8e24aa", na: "#ffffff" };
const CARGO = /^(FDX|UPS|DHK|DHX|BCS|DHL|GTI|CLX|CKS|ABW|BOX|MPH|NCA|CAO|TAY|SWN|AHK|ICV|MSX|RCH|CTJ|LCO|AJT|ABR|BCY|NPT|SRR|FPO)\d/;
const tt = (en, lt) => (typeof LANG !== "undefined" && LANG === "lt" ? lt : en);

function trKm(a, b, c, d) {
  const r = Math.PI / 180, p1 = a * r, p2 = c * r;
  const h = Math.sin((p2 - p1) / 2) ** 2 + Math.cos(p1) * Math.cos(p2) * Math.sin((d - b) * r / 2) ** 2;
  return 2 * 6371.0088 * Math.asin(Math.sqrt(h));
}

// ---------------------------------------------------------------- icons
const KIND = {
  jet: { en: "Airliner", lt: "Keleivinis lėktuvas", s: 22,
    d: "M12 1.5c.9 0 1.4 1 1.4 2.2v5.4l8.1 4.8v2.2l-8.1-2.5v4.7l2.3 1.8v1.4L12 20.6l-3.7.9v-1.4l2.3-1.8v-4.7l-8.1 2.5v-2.2l8.1-4.8V3.7c0-1.2.5-2.2 1.4-2.2z" },
  cargo: { en: "Cargo (by operator callsign)", lt: "Krovininis (pagal šaukinį)", s: 25,
    d: "M12 1c1.2 0 1.8 1.1 1.8 2.4v5.3l8.7 4.9v2.6l-8.7-2.6v4.6l2.6 2v1.6L12 20.9l-4.4.9v-1.6l2.6-2v-4.6l-8.7 2.6v-2.6l8.7-4.9V3.4C10.2 2.1 10.8 1 12 1z M9.6 9.5h4.8v4H9.6z" },
  light: { en: "Light / small aircraft", lt: "Lengvasis orlaivis", s: 17,
    d: "M11 2h2v5h9v2.5l-9 1V17l3 1.6V20h-8v-1.4l3-1.6v-6.5l-9-1V7h9z" },
  heli: { en: "Helicopter", lt: "Sraigtasparnis", s: 19,
    d: "M12 6.5a3.5 4.5 0 1 1 0 9 3.5 4.5 0 0 1 0-9zM11.2 15h1.6v6h2v1.5H9.2V21h2zM2 3.2 3.2 2 12 10.8 20.8 2 22 3.2 13.2 12 22 20.8 20.8 22 12 13.2 3.2 22 2 20.8 10.8 12z" },
  glider: { en: "Glider", lt: "Sklandytuvas", s: 19, d: "M11.3 3h1.4v7.2L23 11v1.6l-10.3.6V19l2.3 1v1.2H9V20l2.3-1v-5.8L1 12.6V11l10.3-.8z" },
  balloon: { en: "Balloon / airship", lt: "Aerostatas", s: 17, d: "M12 2a7 7 0 0 1 7 7c0 4-4 7.5-5.3 9h-3.4C9 16.5 5 13 5 9a7 7 0 0 1 7-7zM10 19.5h4V22h-4z" },
  drone: { en: "Drone (UAV)", lt: "Dronas (BPO)", s: 19,
    d: "M5 2.5a2.5 2.5 0 1 1 0 5 2.5 2.5 0 0 1 0-5zm14 0a2.5 2.5 0 1 1 0 5 2.5 2.5 0 0 1 0-5zM5 16.5a2.5 2.5 0 1 1 0 5 2.5 2.5 0 0 1 0-5zm14 0a2.5 2.5 0 1 1 0 5 2.5 2.5 0 0 1 0-5zM6.5 6.5 10 10h4l3.5-3.5 1 1L15 11v2l3.5 3.5-1 1L14 14h-4l-3.5 3.5-1-1L9 13v-2L5.5 7.5z" },
};
const STATE_LABEL = {
  ok: ["GNSS normal (NACp ≥ 8)", "GNSS normalus (NACp ≥ 8)"],
  bad: ["Degraded GNSS (NACp < 8)", "Pablogėjęs GNSS (NACp < 8)"],
  spoof: ["Flagged for an impossible position jump", "Pažymėtas dėl neįmanomo padėties šuolio"],
  na: ["No own GNSS position broadcast — located by ground receivers (MLAT); for an airliner this can mean GNSS was lost",
       "Savo GNSS padėties nesiunčia — nustatyta antžeminiais imtuvais (MLAT); lėktuvui tai gali reikšti GNSS praradimą"],
};

const LEG = { ok: ["GNSS normal", "GNSS normalus"], bad: ["Degraded GNSS", "Pablogėjęs GNSS"],
  spoof: ["Position jump flagged", "Pažymėtas šuolis"], na: ["No GNSS position (MLAT)", "Be GNSS padėties (MLAT)"] };

function kindOf(cat, cs) {
  if (cat === "B6") return "drone";
  if (cat === "A7") return "heli";
  if (cat === "B1") return "glider";
  if (cat === "B2") return "balloon";
  if (cat === "A1" || cat === "A2" || cat === "B4") return "light";
  if (cs && CARGO.test(cs)) return "cargo";
  return "jet";
}

function iconSvg(kind, col, deg) {
  const K = KIND[kind], stroke = col === TR_COL.na ? "#1d1d1f" : "#ffffff";
  return `<svg viewBox="0 0 24 24" width="${K.s}" height="${K.s}" style="transform:rotate(${deg}deg)"><path fill="${col}" stroke="${stroke}" stroke-width="1.3" stroke-linejoin="round" d="${K.d}"/></svg>`;
}
function planeIcon(kind, col, deg) {
  const s = KIND[kind].s;
  return L.divIcon({ className: "plane", iconSize: [s, s], iconAnchor: [s / 2, s / 2], html: iconSvg(kind, col, deg) });
}

// ---------------------------------------------------------------- data
// raw.githubusercontent.com caches a path for 5 min (query strings ignored): air/live_push.py writes one file per
// 30-s slot (s/<unix>.json); we request only slots >= 35 s old (already pushed), newest first
const SLOT_URL = LIVE_URL.replace(/live\.json$/, "s/");
async function fetchLatestSlot() {
  const base = Math.floor((Date.now() / 1000 - 35) / 30) * 30;
  for (let k = 0; k < 6; k++) {
    const r = await fetch(SLOT_URL + (base - 30 * k) + ".json", { cache: "no-store" });
    if (r.ok) return r;
  }
  return fetch(LIVE_URL, { cache: "no-store" });   // fallback (may be up to 5 min old)
}
async function liveLoad() {
  try {
    const r = await fetchLatestSlot();
    if (!r.ok) throw new Error("HTTP " + r.status);
    const d = await r.json();
    if (TR.live && Date.parse(d.newest_poll_utc) < Date.parse(TR.live.newest_poll_utc)) return true;   // never go back
    const age = (Date.now() - Date.parse(d.newest_poll_utc)) / 60e3;
    if (age > 15) throw new Error(`feed is ${Math.round(age)} min old`);
    const fresh = !TR.live || TR.live.newest_poll_utc !== d.newest_poll_utc;
    TR.live = d;
    TR.liveAt = Date.now();
    if (fresh && typeof update === "function" && S.nowIdx != null && S.idx >= S.nowIdx) update();   // live cells
    return true;
  } catch (e) {
    TR.liveErr = e.message;
    return false;
  }
}

function setReplay(d, t0, w0, w1) {
  TR.data = d; TR.t0 = t0; TR.w0 = w0; TR.w1 = w1;
  const firsts = d.aircraft.map((a) => a.fx[0][0] * 1000 + t0);
  TR.start = firsts.length ? Math.max(w0, Math.min(...firsts)) : w0;
  if (!TR.clock || TR.clock < TR.start || TR.clock > TR.w1) TR.clock = TR.start;
}

async function replayLoad() {   // last 2 h of recordings (fallback when the live feed is down)
  try {
    const r = await fetch(DATA + "aircraft_tracks.json", { cache: "no-cache" });
    if (!r.ok) throw new Error("HTTP " + r.status);
    const d = await r.json();
    TR.rec2h = d;
    setReplay(d, Date.parse(d.t0), Date.parse(d.window_utc[0]), Date.parse(d.window_utc[1]));
    TR.hourKey = null;
    return true;
  } catch (e) {
    alertMsg(tt("Traffic: neither the live feed nor data/aircraft_tracks.json could be loaded (" + e.message + ") — no aircraft shown.",
      "Eismas: nepavyko įkelti nei tiesioginio srauto, nei įrašų (" + e.message + ") — orlaiviai nerodomi."));
    return false;
  }
}

// aircraft recorded in one UTC hour (data/tracks/<YYYY-MM-DDTHH>.json), for the time slider
TR.hours = new Map();
async function hourLoad(ms) {
  const key = new Date(ms).toISOString().slice(0, 13);
  if (TR.hourKey === key) return;
  TR.hourKey = key;
  if (!TR.hourIndex) {
    try { TR.hourIndex = new Set(await (await fetch(DATA + "tracks/index.json", { cache: "no-cache" })).json()); }
    catch (e) { TR.hourIndex = new Set(); }
  }
  if (!TR.hourIndex.has(key)) { TR.data = null; TR.noHour = key; TR.marks.forEach((m) => TR.layer.removeLayer(m)); TR.marks.clear(); return; }
  TR.noHour = null;
  let d = TR.hours.get(key);
  if (!d) {
    try { d = await (await fetch(DATA + "tracks/" + key + ".json")).json(); TR.hours.set(key, d); }
    catch (e) { TR.data = null; TR.noHour = key; return; }
  }
  if (TR.hourKey !== key) return;   // slider moved on meanwhile
  TR.clock = 0;
  setReplay(d, ms, ms, ms + HOUR);
}

// ---------------------------------------------------------------- positions
function liveState(a, now) {
  const age = (now - Date.parse(a.t)) / 1000;
  if (age > 300 || ((a.gs == null || a.trk == null) && age > 60)) return null;   // no frozen icons
  let lat = a.lat, lon = a.lon;
  if (a.gs != null && a.trk != null && age > 0) {
    const km = a.gs * 1.852 * Math.min(age, 240) / 3600, br = a.trk * Math.PI / 180;
    lat += (km * Math.cos(br)) / 111.2;
    lon += (km * Math.sin(br)) / (111.2 * Math.cos(a.lat * Math.PI / 180));
  }
  return { lat, lon, alt: a.alt, nacp: a.nacp ?? -1, trk: a.trk ?? 0, gs: a.gs, age, fixT: Date.parse(a.t) };
}

function dr(lat, lon, trk, gs, sec) {   // move along own reported track at own reported ground speed
  const km = gs * 1.852 * sec / 3600, br = trk * Math.PI / 180;
  return [lat + (km * Math.cos(br)) / 111.2, lon + (km * Math.sin(br)) / (111.2 * Math.cos(lat * Math.PI / 180))];
}

function replayState(a, ms) {
  const s = (ms - TR.t0) / 1000, fx = a.fx;
  if (s < fx[0][0]) return null;
  let i = 0;
  while (i < fx.length - 1 && fx[i + 1][0] <= s) i++;
  const f = fx[i], g = fx[i + 1];
  const out = (lat, lon) => ({ lat, lon, alt: f[3], nacp: f[4], trk: f[5] >= 0 ? f[5] : 0, gs: f[6] >= 0 ? f[6] : null, age: null, fixT: TR.t0 + f[0] * 1000 });
  if (g && g[0] - f[0] <= 300) {
    const dk = trKm(f[1], f[2], g[1], g[2]);
    if (!(dk > 20 && dk / (g[0] - f[0]) * 3600 > 1200)) {        // never glide across a spoof jump
      const k = (s - f[0]) / (g[0] - f[0]);
      return out(f[1] + (g[1] - f[1]) * k, f[2] + (g[2] - f[2]) * k);
    }
  }
  // after the last fix or before a long gap: continue on own speed/track for up to 90 s, then hide (no frozen icons)
  const ds = s - f[0];
  if (ds <= 90 && f[5] >= 0 && f[6] > 0) return out(...dr(f[1], f[2], f[5], f[6], ds));
  return ds <= 15 ? out(f[1], f[2]) : null;
}

function stateOf(gnss, spoof, nacp) {
  if (spoof) return "spoof";
  if (!gnss || nacp < 0) return "na";
  return nacp < 8 ? "bad" : "ok";
}

function trFrame(now) {
  if (!TR.on) return;
  const dtR = TR.last ? Math.min(now - TR.last, 250) : 0;
  TR.last = now;
  let list, clock;
  const latest = typeof S === "undefined" || !S.hours.length || S.idx >= (S.nowIdx ?? S.hours.length - 1);
  if (!latest) {
    if (TR.mode !== "hour") { TR.mode = "hour"; TR.hourKey = null; }
    hourLoad(S.hours[S.idx]);
  } else if (TR.mode === "hour") { TR.mode = TR.live ? "live" : "replay"; if (TR.mode === "replay" && TR.rec2h) setReplay(TR.rec2h, Date.parse(TR.rec2h.t0), Date.parse(TR.rec2h.window_utc[0]), Date.parse(TR.rec2h.window_utc[1])); TR.hourKey = null; }
  if (TR.mode === "hour" && !TR.data) {
    list = [];
    clock = S.hours[S.idx];
  } else if (TR.mode === "live") {
    clock = Date.now();
    list = TR.live.aircraft.filter((a) => !String(a.cat).startsWith("C"))
      .map((a) => ({ id: a.hex, cs: a.cs, cat: a.cat, gnss: a.gnss, spoof: a.spoof, src: a.src, st: liveState(a, clock) }));
  } else {
    TR.clock += dtR * TR.speed;
    if (TR.clock > TR.w1) TR.clock = TR.start;
    clock = TR.clock;
    const sp = new Set((TR.data.spoof || []).map((a) => a.hex));
    list = TR.data.aircraft.map((a) => ({ id: a.hex, cs: a.cs, cat: a.cat || "", gnss: a.q === "gnss", spoof: a.spoof || sp.has(a.hex), st: replayState(a, clock) }));
  }
  const seen = new Set(), cnt = { ok: 0, bad: 0, spoof: 0, na: 0 }, kinds = {};
  for (const a of list) {
    if (!a.st) continue;
    seen.add(a.id);
    const s = stateOf(a.gnss, a.spoof, a.st.nacp), kind = kindOf(a.cat, a.cs);
    cnt[s]++; kinds[kind] = (kinds[kind] || 0) + 1;
    const key = s + kind + Math.round(a.st.trk / 10);
    let m = TR.marks.get(a.id);
    if (!m) {
      m = L.marker([a.st.lat, a.st.lon], { icon: planeIcon(kind, TR_COL[s], a.st.trk), keyboard: false });
      m.bindTooltip(() => trTip(m._gtlA));
      TR.layer.addLayer(m); TR.marks.set(a.id, m);
    } else {
      if (m._gtlFixT !== a.st.fixT) {        // new fix: blend from the drawn position over 3 s (unless it is a real jump)
        const p = m.getLatLng(), dLat = p.lat - a.st.lat, dLon = p.lng - a.st.lon;
        m._gtlOff = Math.abs(dLat) + Math.abs(dLon) < 0.3 ? [dLat, dLon] : null;
        m._gtlOffT = now;
      }
      const w = m._gtlOff ? Math.max(0, 1 - (now - m._gtlOffT) / 3000) : 0;
      m.setLatLng([a.st.lat + (w ? m._gtlOff[0] * w : 0), a.st.lon + (w ? m._gtlOff[1] * w : 0)]);
      if (m._gtlK !== key) m.setIcon(planeIcon(kind, TR_COL[s], a.st.trk));
    }
    m._gtlK = key; m._gtlA = { ...a, s, kind }; m._gtlFixT = a.st.fixT;
  }
  for (const [id, m] of TR.marks) if (!seen.has(id)) { TR.layer.removeLayer(m); TR.marks.delete(id); }
  const el = document.getElementById("traffic-chip");
  if (el && (!TR._chipT || now - TR._chipT > 500)) {
    TR._chipT = now;
    const n = cnt.ok + cnt.bad + cnt.spoof + cnt.na;
    const head = TR.mode === "hour"
      ? (TR.data ? `<b>${tt("Aircraft recorded in this hour", "Šią valandą užfiksuoti orlaiviai")}</b> · ${fmt(clock)} UTC · ${tt("replay", "pakartojimas")} ${TR.speed}×`
        : `<b>${tt("No aircraft recorded for this hour", "Šiai valandai orlaivių įrašų nėra")}</b> <span class="muted">(${tt("our live collection started 28 Nov 09:00 UTC; gaps = collector offline", "rinkimas pradėtas lapkr. 28 d. 09:00 UTC; spragos = rinktuvas neveikė")})</span>`)
      : TR.mode === "live"
      ? `<span class="live-dot"></span><b>LIVE</b> · ${tt("updated", "atnaujinta")} ${Math.round((Date.now() - Date.parse(TR.live.newest_poll_utc)) / 1000)} s ${tt("ago", "prieš")}`
      : `<b>${tt("Replay of recorded traffic", "Įrašyto eismo pakartojimas")}</b> · ${fmt(clock)} UTC · ${TR.speed}× <span class="muted">(${tt("live feed unavailable", "tiesioginis srautas nepasiekiamas")}: ${esc(TR.liveErr || "")})</span>`;
    el.innerHTML = `${head}<br>${n} ${tt("aircraft", "orlaivių")} · <b style="color:${TR_COL.bad}">${cnt.bad} ${tt("degraded", "pablogėję")}</b>` +
      (cnt.spoof ? ` · <b style="color:${TR_COL.spoof}">${cnt.spoof} ${tt("jump-flagged", "su šuoliu")}</b>` : "") +
      ` · ${cnt.na} ${tt("no GNSS position (MLAT)", "be GNSS padėties")}` + (kinds.drone ? ` · ${kinds.drone} ${tt("drones", "dronai")}` : "");
  }
  TR.raf = requestAnimationFrame(trFrame);
}

function trTip(a) {
  if (!a || !a.st) return "";
  const f = a.st, K = KIND[a.kind];
  const fl = f.alt >= 1000 ? "FL" + String(Math.round(f.alt / 100)).padStart(3, "0") : f.alt + " ft";
  const q = a.s === "na" ? tt(STATE_LABEL.na[0], STATE_LABEL.na[1]) :
    `<b style="color:${TR_COL[a.s]}">${tt(STATE_LABEL[a.s][0], STATE_LABEL[a.s][1])}</b>` + (f.nacp >= 0 && a.s !== "ok" ? ` · NACp ${f.nacp}` : "");
  const age = f.age != null ? `${tt("fix", "padėtis")} ${Math.round(f.age)} s ${tt("ago, moved along its reported track", "prieš, perkelta pagal jo kursą")}` : `${tt("fix", "padėtis")} ${fmt(f.fixT)} UTC`;
  return `<b>${esc(a.cs || a.id.toUpperCase())}</b> · ${tt(K.en, K.lt)}<br>${fl}${f.gs != null ? ` · ${Math.round(f.gs)} kt` : ""}<br>${q}<br>` +
    `<span style="color:#6e6e73">${age} · ICAO ${esc(a.id)}</span>`;
}

function trLegend() {   // fill the aircraft swatches of the shared colour legend + a collapsible "aircraft kinds" list
  document.querySelectorAll(".leg-ac").forEach((el) => { el.innerHTML = `<span class="leg-plane">${iconSvg("jet", TR_COL[el.dataset.s], 0)}</span>`; });
  const lg = document.querySelector(".legend");
  if (!lg || document.getElementById("legend-kinds")) return;
  const d = document.createElement("details");
  d.id = "legend-kinds";
  d.innerHTML = `<summary>${tt("Aircraft kinds (icon shape)", "Orlaivių tipai (simbolio forma)")}</summary><div class="leg-kinds">` +
    Object.keys(KIND).map((k) => `<span class="leg-kind"><span class="leg-plane">${iconSvg(k, "#3a3a3c", 0)}</span>${tt(KIND[k].en, KIND[k].lt)}</span>`).join("") + "</div>";
  lg.appendChild(d);
}

async function trafficToggle(force) {
  const want = force === undefined ? !TR.on : force;
  const btn = document.getElementById("btn-traffic");
  if (want) {
    if (await liveLoad()) TR.mode = "live";
    else if (TR.data || (await replayLoad())) TR.mode = "replay";
    else return;
    if (!TR.layer) TR.layer = L.layerGroup();
    TR.layer.addTo(map);
    TR.on = true; TR.last = 0;
    document.getElementById("traffic-chip").hidden = false;
    TR.raf = requestAnimationFrame(trFrame);
    if (!TR.poll) TR.poll = setInterval(async () => {
      if (!TR.on) return;
      const ok = await liveLoad();
      if (TR.mode === "hour") return;
      if (ok) TR.mode = "live";
      else if (TR.mode === "live" && (TR.rec2h || (await replayLoad()))) TR.mode = "replay";
    }, 15e3);
  } else {
    TR.on = false;
    if (TR.raf) cancelAnimationFrame(TR.raf);
    if (TR.layer) { TR.layer.clearLayers(); map.removeLayer(TR.layer); }
    TR.marks.clear();
    document.getElementById("traffic-chip").hidden = true;
  }
  if (btn) btn.setAttribute("aria-pressed", String(TR.on));
}

// ---------------------------------------------------------------- recorded spoof tracks
async function spoofTracksToggle(force) {
  const want = force === undefined ? !TR.spoofOn : force;
  const btn = document.getElementById("btn-spooftracks");
  if (want) {
    if (!TR.rec2h) { const keep = [TR.data, TR.t0, TR.w0, TR.w1, TR.start, TR.clock]; if (!(await replayLoad())) return; if (keep[0]) [TR.data, TR.t0, TR.w0, TR.w1, TR.start, TR.clock] = keep; }
    const R = TR.rec2h, R0 = Date.parse(R.t0);
    if (!TR.spoofLayer) {
      TR.spoofLayer = L.layerGroup();
      for (const a of R.spoof) {
        const fx = a.fx;
        let seg = [[fx[0][1], fx[0][2]]];
        const flush = () => { if (seg.length > 1) L.polyline(seg, { color: "#3a3a3c", weight: 1.6, opacity: 0.8, interactive: false }).addTo(TR.spoofLayer); };
        for (let i = 1; i < fx.length; i++) {
          const f = fx[i - 1], g = fx[i], d = trKm(f[1], f[2], g[1], g[2]), ds = g[0] - f[0];
          if (ds > 0 && ds <= 300 && d > 20 && d / ds * 3600 > 1200) {   // same speed rule as air/build_timeseries.py
            flush(); seg = [[g[1], g[2]]];
            L.polyline([[f[1], f[2]], [g[1], g[2]]], { color: TR_COL.spoof, weight: 3, dashArray: "6 5" })
              .bindTooltip(`<b>${esc(a.cs || a.hex)}</b>: ${tt("reported position jumped", "pranešta padėtis peršoko")} <b>${Math.round(d)} km</b> ${tt("in", "per")} ${ds} s ` +
                `(${fmt(R0 + g[0] * 1000)} UTC) — ${tt("consistent with spoofing", "atitinka klastojimą")}`, { sticky: true })
              .addTo(TR.spoofLayer);
          } else if (ds > 300) { flush(); seg = [[g[1], g[2]]]; }
          else seg.push([g[1], g[2]]);
        }
        flush();
      }
    }
    TR.spoofLayer.addTo(map); TR.spoofOn = true;
    if (!R.spoof.length) alertMsg(tt("No aircraft flagged for spoofing in the recorded data.", "Įrašytuose duomenyse klastojimo atvejų nėra."));
  } else {
    TR.spoofOn = false;
    if (TR.spoofLayer) map.removeLayer(TR.spoofLayer);
  }
  if (btn) btn.setAttribute("aria-pressed", String(TR.spoofOn));
}

document.addEventListener("DOMContentLoaded", () => {
  trLegend();
  const b1 = document.getElementById("btn-traffic"), b2 = document.getElementById("btn-spooftracks");
  if (b1) b1.addEventListener("click", () => trafficToggle());
  if (b2) b2.addEventListener("click", () => spoofTracksToggle());
  const chip = document.getElementById("traffic-chip");
  if (chip) chip.addEventListener("click", () => { if (TR.mode !== "live") TR.speed = TR.speed === 10 ? 60 : TR.speed === 60 ? 1 : 10; });
  const hashHook = () => {
    const q = new URLSearchParams(location.hash.slice(1));
    if (typeof map === "undefined" || !map) return;
    if (q.get("event") === "spoofing") spoofTracksToggle(true);
    if (q.get("traffic") !== "0" && !TR.on) trafficToggle(true);   // traffic is on by default
  };
  window.addEventListener("hashchange", hashHook);
  // start once the map and the timeline exist (large data files can take several seconds on slow links)
  const boot = setInterval(() => {
    if (typeof map !== "undefined" && map && typeof S !== "undefined" && S.hours.length) {
      clearInterval(boot); hashHook();
      setInterval(() => { if (!TR.on) liveLoad(); }, 15e3);   // live cells keep updating even with aircraft hidden
    }
  }, 400);
});
