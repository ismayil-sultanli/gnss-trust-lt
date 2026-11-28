/* UI language: English / Lithuanian. Event texts from the data stay in English. */
"use strict";
const I18N = {
  en: {
    tag: "Where GNSS can't be trusted — in the air and on the ground — and which signal still works",
    search_ph: "Search a place, e.g. Klaipėda", check: "Check", about: "ⓘ About & methods", pack: "⬇ Offline pack",
    leg_air: "Aircraft with degraded GNSS (NACp < 8), per hour", leg_ok: "OK < 2 %", leg_some: "Some interference 2–10 %",
    leg_int: "Interference ≥ 10 %", leg_nodata: "No data (< 3 aircraft)", leg_spoof: "Possible spoofing (impossible jump)",
    leg_dash: "Dashed = GPSJam daily history", leg_ground: "Ground reference stations (EUREF)", leg_g_ok: "All signals usable",
    leg_g_deg: "Degraded (3–6 dB-Hz down)", leg_g_unr: "Unreliable (> 6 dB-Hz down)", leg_g_none: "No data for this hour",
    lab_hour: "Selected hour (UTC)", kpi_red: "air cells with interference", kpi_cov: "air cells with data",
    kpi_st: "ground stations degraded", lab_impact: "Impact under interference (Copernicus)", lab_station: "Ground station",
    hint_station: "Click a station on the map to see GPS vs Galileo signal strength.", lab_events: "Interference events",
    lab_place: "Place check", dev_title: "What it means for your receiver",
    usable: "usable", degraded: "degraded", unreliable: "unreliable",
    grp_unreliable: "unreliable", grp_degraded: "degraded", grp_usable: "usable",
    dev_l1: "Phone / basic drone (single-frequency L1/E1)", dev_dual: "Dual-frequency phone / drone (L1 + L5/E5a)",
    dev_rtk: "RTK / survey / precision farming (multi-band)", dev_avi: "Aviation (GPS L1 C/A + EGNOS)",
    h_spoof: "Possible GNSS spoofing nearby in the last 24 h — don't trust satellite position alone",
    h_now: "GNSS interference nearby now — don't rely on GPS L1 alone",
    h_hours: "Interference nearby in {n} of the last 24 h",
    h_sparse: "{b} of {s} aircraft passing nearby reported degraded GNSS (sparse traffic)",
    h_clean: "No interference seen by aircraft nearby in the last 24 h",
    h_ground_ok: "Ground reference {name} ({d} km): all signals usable",
    h_seen_ok: " · {s} aircraft passing nearby, none degraded", h_no_air: " — no aircraft data within {r} km",
    h_unknown: "No aircraft data within {r} km for the last 24 h — status unknown",
    h_gj_red: "Daily air map {day} (GPSJam): interference in {red} of {n} cells nearby",
    h_gj_clean: "Daily air map {day} (GPSJam): no interference in {n} cells nearby",
    h_thin: "Probably OK — thin evidence: ground station {name} ({d} km) all signals usable; only {s} aircraft passed nearby",
    lang_btn: "LT",
  },
  lt: {
    tag: "Kur negalima pasitikėti GNSS — ore ir ant žemės — ir kuris signalas vis dar veikia",
    search_ph: "Ieškoti vietos, pvz. Klaipėda", check: "Tikrinti", about: "ⓘ Apie ir metodai", pack: "⬇ Paketas be ryšio",
    leg_air: "Orlaiviai su pablogėjusiu GNSS (NACp < 8), per valandą", leg_ok: "Gerai < 2 %", leg_some: "Nedideli trikdžiai 2–10 %",
    leg_int: "Trikdžiai ≥ 10 %", leg_nodata: "Nėra duomenų (< 3 orlaiviai)", leg_spoof: "Galimas klastojimas (neįmanomas šuolis)",
    leg_dash: "Brūkšninė linija = GPSJam dienos istorija", leg_ground: "Antžeminės referencinės stotys (EUREF)", leg_g_ok: "Visi signalai veikia",
    leg_g_deg: "Su trikdžiais (3–6 dB-Hz mažiau)", leg_g_unr: "Nepatikima (> 6 dB-Hz mažiau)", leg_g_none: "Šią valandą duomenų nėra",
    lab_hour: "Pasirinkta valanda (UTC)", kpi_red: "oro langeliai su trikdžiais", kpi_cov: "oro langeliai su duomenimis",
    kpi_st: "antžeminės stotys su trikdžiais", lab_impact: "Poveikis trikdžių zonoje (Copernicus)", lab_station: "Antžeminė stotis",
    hint_station: "Spustelėkite stotį žemėlapyje, kad pamatytumėte GPS ir Galileo signalų stiprumą.", lab_events: "Trikdžių įvykiai",
    lab_place: "Vietos patikra", dev_title: "Ką tai reiškia jūsų imtuvui",
    usable: "veikia", degraded: "su trikdžiais", unreliable: "nepatikima",
    grp_unreliable: "nepatikimi", grp_degraded: "su trikdžiais", grp_usable: "veikia",
    dev_l1: "Telefonas / paprastas dronas (vieno dažnio L1/E1)", dev_dual: "Dviejų dažnių telefonas / dronas (L1 + L5/E5a)",
    dev_rtk: "RTK / geodezija / tikslusis ūkininkavimas (kelių dažnių)", dev_avi: "Aviacija (GPS L1 C/A + EGNOS)",
    h_spoof: "Per pastarąsias 24 h netoliese galimas GNSS klastojimas — nepasikliaukite vien palydovine padėtimi",
    h_now: "Šiuo metu netoliese GNSS trikdžiai — nepasikliaukite vien GPS L1",
    h_hours: "Netoliese trikdžiai {n} iš pastarųjų 24 h",
    h_sparse: "{b} iš {s} netoliese skridusių orlaivių pranešė apie pablogėjusį GNSS (retas eismas)",
    h_clean: "Per pastarąsias 24 h netoliese skridę orlaiviai trikdžių neužfiksavo",
    h_ground_ok: "Antžeminė stotis {name} ({d} km): visi signalai veikia",
    h_seen_ok: " · {s} netoliese skridę orlaiviai, trikdžių nėra", h_no_air: " — {r} km spinduliu orlaivių duomenų nėra",
    h_unknown: "Per pastarąsias 24 h {r} km spinduliu orlaivių duomenų nėra — būklė nežinoma",
    h_gj_red: "Dienos oro žemėlapis {day} (GPSJam): trikdžiai {red} iš {n} netoliese esančių langelių",
    h_gj_clean: "Dienos oro žemėlapis {day} (GPSJam): {n} netoliese esančiuose langeliuose trikdžių nėra",
    h_thin: "Tikriausiai gerai, bet duomenų mažai: stotis {name} ({d} km) — visi signalai veikia; netoliese praskrido tik {s} orlaiviai",
    lang_btn: "EN",
  },
};
let LANG = "en";
try { LANG = localStorage.getItem("gtl-lang") === "lt" ? "lt" : "en"; } catch (_) { /* storage blocked */ }
function T(key, vars) {
  let s = (I18N[LANG] && I18N[LANG][key]) || I18N.en[key] || key;
  if (vars) for (const [k, v] of Object.entries(vars)) s = s.split("{" + k + "}").join(v);
  return s;
}
function applyStaticI18n() {
  document.documentElement.lang = LANG;
  document.querySelectorAll("[data-i18n]").forEach((el) => { el.textContent = T(el.dataset.i18n); });
  document.querySelectorAll("[data-i18n-ph]").forEach((el) => { el.placeholder = T(el.dataset.i18nPh); });
}
function setLang(l) {
  LANG = l;
  try { localStorage.setItem("gtl-lang", l); } catch (_) { /* storage blocked */ }
  applyStaticI18n();
}
if (typeof module !== "undefined") module.exports = { I18N };
