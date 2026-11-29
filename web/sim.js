/* What-if jammer simulator — clearly labelled SIMULATION, never mixed with observed data.
   The jammer is hypothetical; everything it is evaluated against is real: the H3 grid, the Copernicus exposure
   per cell (impact.json), the EUREF station positions and the OSM key sites.
   Model (stated in the panel): free-space path loss, 4/3-Earth radio horizon, J/S against the minimum
   received signal power from the GPS / Galileo interface specs. Thresholds are typical literature values. */
"use strict";

const SIM = { on: false, at: null, layer: null, marker: null };
// minimum received power at Earth surface, dBm (GPS IS-200/705, Galileo OS SIS ICD)
const SIG = {
  L1: { f: 1575.42, s: -128.5, label: "GPS L1 / Galileo E1 / EGNOS" },
  L2: { f: 1227.6, s: -130.0, label: "GPS L2" },
  L5: { f: 1176.45, s: -127.9, label: "GPS L5 / Galileo E5a" },
};
const JAMMER = {
  ppd: { bands: ["L1"], en: "Cheap L1-only jammer (\"privacy device\")", lt: "Pigus tik L1 slopintuvas" },
  multi: { bands: ["L1", "L2", "L5"], en: "Multi-band jammer (L1 + L2 + L5)", lt: "Daugiajuostis slopintuvas (L1 + L2 + L5)" },
};
const JS_DEG = 25, JS_LOST = 35;      // J/S dB: degraded tracking / loss of lock (typical C/A-code receiver)
const AC_GAIN = -10;                  // aircraft top-mounted antenna toward a jammer below the horizon (assumption)
const st = (en, lt) => (typeof LANG !== "undefined" && LANG === "lt" ? lt : en);

function horizonKm(h1, h2) { return 4.12 * (Math.sqrt(Math.max(h1, 0)) + Math.sqrt(Math.max(h2, 0))); }
// distance (km) at which J/S falls to thr, capped by the radio horizon
// returned as ground (horizontal) distance: the slant range to a receiver at height hr is sqrt(d² + Δh²)
function radiusKm(eirpDbm, gain, band, thr, hj, hr) {
  const s = SIG[band];
  const fsplMax = eirpDbm + gain - s.s - thr;                   // allowed path loss
  const slant = Math.pow(10, (fsplMax - 20 * Math.log10(s.f) - 32.44) / 20);
  const dh = Math.abs(hr - hj) / 1000;
  const d = slant > dh ? Math.sqrt(slant * slant - dh * dh) : 0;
  return Math.min(d, horizonKm(hj, hr));
}

function simParams() {
  const w = Math.pow(10, Number(document.getElementById("sim-pow").value));   // watts
  return { type: document.getElementById("sim-type").value, w, eirp: 10 * Math.log10(w * 1000),
    hj: Number(document.getElementById("sim-h").value), fl: Number(document.getElementById("sim-fl").value) };
}

function simRun() {
  const p = simParams();
  document.getElementById("sim-pow-val").textContent = p.w >= 1 ? `${p.w.toFixed(p.w < 10 ? 1 : 0)} W` : `${Math.round(p.w * 1000)} mW`;
  if (!SIM.at) { document.getElementById("sim-out").innerHTML = `<p class="muted">${st("Click the map to place the hypothetical jammer.", "Spustelėkite žemėlapį, kad padėtumėte hipotetinį slopintuvą.")}</p>`; return; }
  const J = JAMMER[p.type], ha = p.fl * 100 * 0.3048;
  const R = {};
  for (const b of ["L1", "L2", "L5"]) {
    const hit = J.bands.includes(b);
    R[b] = hit ? {
      g_lost: radiusKm(p.eirp, 0, b, JS_LOST, p.hj, 2), g_deg: radiusKm(p.eirp, 0, b, JS_DEG, p.hj, 2),
      a_lost: radiusKm(p.eirp, AC_GAIN, b, JS_LOST, p.hj, ha), a_deg: radiusKm(p.eirp, AC_GAIN, b, JS_DEG, p.hj, ha),
    } : null;
  }
  // draw: hex cells coloured by what an airliner at the chosen level would report (L1 C/A = ADS-B source)
  if (SIM.layer) SIM.layer.clearLayers(); else SIM.layer = L.layerGroup().addTo(map);
  const [lat, lon] = SIM.at;
  const exp = { pop: 0, crop: 0, built: 0, cells: 0 };
  let red = 0, yel = 0;
  for (const f of S.grid.features) {
    const [clo, cla] = f.properties.center, d = trKm(lat, lon, cla, clo);
    const cls = d <= R.L1.a_lost ? "crit" : d <= R.L1.a_deg ? "warn" : null;
    if (cls) {
      L.geoJSON(f, { interactive: false, style: { color: "#3a3a3c", weight: 0.8, dashArray: "2 3",
        fillColor: cls === "crit" ? "#c53030" : "#f2b233", fillOpacity: 0.45 } }).addTo(SIM.layer);
      cls === "crit" ? red++ : yel++;
    }
  }
  // ground exposure inside the L1 loss-of-lock disc: sample the disc, give each sample to the nearest cell centre
  // (≈ H3 membership) and take that share of the cell's real Copernicus/GHSL totals (H3 res-4 cell here ≈ 1,500 km², measured by scripts/verify_map_accuracy.py)
  const gr = R.L1.g_lost;
  if (gr > 0 && S.impact) {
    const N = 600, near = S.grid.features.filter((f) => trKm(lat, lon, f.properties.center[1], f.properties.center[0]) <= gr + 40);
    const cnt = new Map();
    for (let i = 0; i < N; i++) {
      const r = gr * Math.sqrt((i + 0.5) / N), a = i * 2.399963;          // Fermat spiral = uniform disc
      const pl = lat + (r * Math.cos(a)) / 111.2, po = lon + (r * Math.sin(a)) / (111.2 * Math.cos(lat * Math.PI / 180));
      let best = null, bd = 1e9;
      for (const f of near) { const d = trKm(pl, po, f.properties.center[1], f.properties.center[0]); if (d < bd) { bd = d; best = f.properties.h3; } }
      if (best) cnt.set(best, (cnt.get(best) || 0) + 1);
    }
    const area = Math.PI * gr * gr;
    for (const [h, k] of cnt) {
      const c = S.impact.cells[h]; if (!c) continue;
      const share = Math.min(1, (area * k / N) / 1500);
      exp.pop += c.population * share; exp.crop += c.cropland_ha * share; exp.built += c.built_up_ha * share; exp.cells++;
    }
  }
  const ring = (r, col, dash) => r > 0 && L.circle(SIM.at, { radius: r * 1000, color: col, weight: 2, dashArray: dash, fill: false, interactive: false }).addTo(SIM.layer);
  ring(R.L1.g_lost, "#c53030", null); ring(R.L1.g_deg, "#b7791f", "6 5");
  const sites = (S.sites ? S.sites.features : []).filter((f) => ["airport", "port", "city"].includes(f.properties.type))
    .map((f) => ({ n: f.properties.name, t: f.properties.type, d: trKm(lat, lon, f.geometry.coordinates[1], f.geometry.coordinates[0]) }))
    .filter((x) => x.d <= Math.max(R.L1.a_deg, R.L1.g_deg)).sort((a, b) => a.d - b.d);
  const stations = (S.gst ? S.gst.features : []).map((f) => ({ n: f.properties.name, d: trKm(lat, lon, f.geometry.coordinates[1], f.geometry.coordinates[0]) }))
    .filter((x) => x.d <= R.L1.g_deg).sort((a, b) => a.d - b.d);
  const km = (x) => (x < 1 ? `${Math.round(x * 1000)} m` : `${x < 10 ? x.toFixed(1) : Math.round(x)} km`);
  const row = (b) => {
    const r = R[b];
    if (!r) return `<tr><td>${SIG[b].label}</td><td colspan="2"><b style="color:#128a3f">${st("usable — not jammed", "naudojamas — neslopinamas")}</b></td></tr>`;
    return `<tr><td>${SIG[b].label}</td><td>${st("lost", "prarandamas")} ≤ ${km(r.g_lost)}<br><span class="muted">${st("degraded", "pablogėjęs")} ≤ ${km(r.g_deg)}</span></td>` +
      `<td>${st("lost", "prarandamas")} ≤ ${km(r.a_lost)}<br><span class="muted">${st("degraded", "pablogėjęs")} ≤ ${km(r.a_deg)}</span></td></tr>`;
  };
  const e5 = !J.bands.includes("L5");
  document.getElementById("sim-out").innerHTML = `
    <div class="sim-verdict">${e5
      ? st(`<b>Switch to Galileo E5a / GPS L5.</b> This jammer only covers L1: single-frequency phones and drones lose positioning within ${km(R.L1.g_lost)}; dual-frequency receivers keep working.`,
           `<b>Naudokite Galileo E5a / GPS L5.</b> Šis slopintuvas veikia tik L1: vieno dažnio telefonai ir dronai praranda padėtį ${km(R.L1.g_lost)} spinduliu; dviejų dažnių imtuvai veikia.`)
      : st(`<b>No GNSS signal is safe near this jammer.</b> Within ${km(R.L5.g_lost)} every band is lost — use non-GNSS backup (inertial, eLoran, terrestrial).`,
           `<b>Šalia šio slopintuvo saugaus GNSS signalo nėra.</b> ${km(R.L5.g_lost)} spinduliu prarandamos visos juostos — naudokite ne GNSS atsargines priemones.`)}</div>
    <table class="sim-t"><thead><tr><th>${st("Signal", "Signalas")}</th><th>${st("Ground user (2 m)", "Antžeminis (2 m)")}</th><th>${st(`Aircraft FL${p.fl}`, `Orlaivis FL${p.fl}`)}</th></tr></thead>
    <tbody>${row("L1")}${row("L2")}${row("L5")}</tbody></table>
    <p><b>${red}</b> ${st("map cells would turn red and", "langelių taptų raudoni ir")} <b>${yel}</b> ${st("yellow in our air layer.", "geltoni mūsų oro sluoksnyje.")}
      ${st("Ground exposure inside the L1 loss radius (Copernicus/GHSL, real):", "Antžeminė ekspozicija L1 praradimo spinduliu (Copernicus/GHSL, tikri duomenys):")}
      <b>${nC(exp.pop)}</b> ${st("people", "gyv.")}, <b>${nC(exp.crop)}</b> ha ${st("cropland", "dirbamos žemės")}, <b>${nC(exp.built)}</b> ha ${st("built-up", "užstatyta")}.</p>
    ${sites.length ? `<p>${st("Key sites that would be affected (air or ground):", "Svarbūs objektai, kurie būtų paveikti:")} ${sites.slice(0, 6).map((x) => `${esc(x.n)} (${Math.round(x.d)} km)`).join(", ")}</p>` : ""}
    <p>${stations.length ? st(`Our ground stations that would detect it: ${stations.map((x) => `${esc(x.n)} (${Math.round(x.d)} km)`).join(", ")}.`,
      `Mūsų stotys, kurios tai aptiktų: ${stations.map((x) => `${esc(x.n)} (${Math.round(x.d)} km)`).join(", ")}.`)
      : red + yel > 0 ? `<b>${st("No ground station would see this jammer</b> — only aircraft would. This is why we fuse air and ground.", "Nė viena stotis jo nepamatytų</b> — tik orlaiviai. Todėl jungiame oro ir žemės duomenis.")}`
      : `<b>${st("Too local for today's network</b> — neither our stations nor aircraft would see it, only people nearby. Crowd-sourced phone sensors (roadmap) close this gap.", "Per daug lokalu dabartiniam tinklui</b> — nei stotys, nei orlaiviai jo nepamatytų, tik žmonės šalia. Šią spragą uždarytų telefonų jutikliai (planas).")}`}</p>`;
}

function simMapClick(e) {
  if (!SIM.on) return;
  SIM.at = [e.latlng.lat, e.latlng.lng];
  if (SIM.marker) SIM.marker.setLatLng(SIM.at);
  else SIM.marker = L.marker(SIM.at, { draggable: true, icon: L.divIcon({ className: "", iconSize: [26, 26], iconAnchor: [13, 13],
    html: '<div class="sim-jammer" title="Hypothetical jammer">J</div>' }) })
    .on("drag", (ev) => { SIM.at = [ev.latlng.lat, ev.latlng.lng]; simRun(); }).addTo(map);
  simRun();
}

function simSet(on) {
  if (on === SIM.on || typeof map === "undefined" || !map) return;
  SIM.on = on;
  document.getElementById("sim-banner").hidden = !on;
  document.body.classList.toggle("sim-mode", on);
  if (on) {
    if (hexLayer) map.removeLayer(hexLayer);
    if (spoofLayer) map.removeLayer(spoofLayer);
    if (SIM.layer) SIM.layer.addTo(map);
    if (SIM.marker) SIM.marker.addTo(map);
    map.on("click", simMapClick);
    if (!SIM.at) { SIM.at = null; }
    simRun();
  } else {
    map.off("click", simMapClick);
    if (SIM.layer) map.removeLayer(SIM.layer);
    if (SIM.marker) map.removeLayer(SIM.marker);
    if (hexLayer) hexLayer.addTo(map);
    if (spoofLayer) spoofLayer.addTo(map);
  }
}

document.addEventListener("DOMContentLoaded", () => {
  for (const id of ["sim-type", "sim-pow", "sim-h", "sim-fl"]) document.getElementById(id).addEventListener("input", simRun);
  document.getElementById("sim-exit").addEventListener("click", () => document.querySelector('.tab[data-tab="overview"]').click());
  document.querySelectorAll(".tab").forEach((t) => t.addEventListener("click", () => setTimeout(() => simSet(t.dataset.tab === "sim"), 0)));
  const lt = () => {   // LT labels for the simulation chrome
    const tab = document.querySelector('.tab[data-tab="sim"]'), ban = document.getElementById("sim-banner");
    tab.textContent = st("What-if (simulation)", "Kas būtų, jei (simuliacija)");
    ban.firstChild.textContent = st("SIMULATION — hypothetical jammer on a physics model. Not observed data. ", "SIMULIACIJA — hipotetinis slopintuvas, fizikinis modelis. Ne stebėjimo duomenys. ");
  };
  lt();
  document.getElementById("lang-btn").addEventListener("click", () => setTimeout(() => { lt(); simRun(); }, 0));
  const hook = () => { if (/(^|[#&])sim(=|&|$)/.test(location.hash.slice(1)) || location.hash === "#sim") document.querySelector('.tab[data-tab="sim"]').click(); };
  window.addEventListener("hashchange", hook);
  window.addEventListener("load", () => setTimeout(hook, 1500));
});
