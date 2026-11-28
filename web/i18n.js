/* UI language: English / Lithuanian. Event texts from the data stay in English. */
"use strict";
const I18N = {
  en: {
    tag: "Satellite positioning status for Lithuania",
    search_ph: "Check a place, e.g. Klaipėda", check: "Check", about: "Methods", pack: "Offline pack",
    leg_air: "Aircraft with degraded GNSS, per hour", leg_ok: "Normal (< 2 %)", leg_some: "Some interference (2–10 %)",
    leg_int: "Interference (≥ 10 %)", leg_nodata: "Too few aircraft", leg_spoof: "Possible spoofing",
    leg_dash: "Daily history (GPSJam)", leg_ground: "Ground reference stations", leg_g_ok: "All signals usable",
    leg_g_deg: "Degraded", leg_g_unr: "Unreliable", leg_g_none: "No data this hour",
    lab_hour: "Selected hour", kpi_red: "air cells with interference", kpi_cov: "air cells with data",
    kpi_st: "ground stations degraded", lab_impact: "Exposure under interference (Copernicus)", lab_station: "Ground station",
    hint_station: "Click a station on the map to compare GPS and Galileo signals.", lab_events: "Interference events",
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
    legend: "Legend",
    tab_overview: "Overview",
    tab_place: "Place",
    tab_station: "Station",
    tab_events: "Events",
    hint_place: "Search a city, town, airport or the Klaipėda seaport above, or click a place on the map.",
    st_lt: "Lithuania",
    st_daily: "daily map",
    st_air_none: "Air: no data this hour",
    st_air_bad: "Air: interference in <b>{n}</b> areas",
    st_air_warn: "Air: some interference in <b>{n}</b> areas",
    st_air_ok: "Air: normal ({n} areas with data)",
    st_gnd_none: "Ground: data not published yet",
    st_gnd_bad: "Ground: signals unreliable",
    st_gnd_warn: "Ground: signals degraded",
    st_gnd_ok: "Ground: all signals usable ({n} stations)",
    st_spoof: "Possible spoofing: <b>{n}</b> in 24 h",
    st_nospoof: "No spoofing signs (24 h)",
    st_advice: "Advice: prefer multi-band receivers (Galileo E5a/E5b, GPS L5)",
    lang_btn: "LT",
  },
  lt: {
    tag: "Palydovinės padėties nustatymo būklė Lietuvoje",
    search_ph: "Patikrinti vietą, pvz. Klaipėda", check: "Tikrinti", about: "Metodai", pack: "Duomenys darbui be ryšio",
    leg_air: "Orlaiviai su pablogėjusiu GNSS, per valandą", leg_ok: "Normalu (< 2 %)", leg_some: "Nedideli trikdžiai (2–10 %)",
    leg_int: "Trikdžiai (≥ 10 %)", leg_nodata: "Per mažai orlaivių", leg_spoof: "Galimas klastojimas",
    leg_dash: "Dienos istorija (GPSJam)", leg_ground: "Antžeminės referencinės stotys", leg_g_ok: "Visi signalai veikia",
    leg_g_deg: "Su trikdžiais", leg_g_unr: "Nepatikima", leg_g_none: "Šią valandą duomenų nėra",
    lab_hour: "Pasirinkta valanda", kpi_red: "oro langeliai su trikdžiais", kpi_cov: "oro langeliai su duomenimis",
    kpi_st: "antžeminės stotys su trikdžiais", lab_impact: "Poveikis trikdžių zonoje (Copernicus)", lab_station: "Antžeminė stotis",
    hint_station: "Spustelėkite stotį žemėlapyje, kad palygintumėte GPS ir Galileo signalus.", lab_events: "Trikdžių įvykiai",
    lab_place: "Vietos patikra", dev_title: "Ką tai reiškia jūsų imtuvui",
    usable: "veikia", degraded: "su trikdžiais", unreliable: "nepatikima",
    grp_unreliable: "nepatikimi", grp_degraded: "su trikdžiais", grp_usable: "veikia",
    dev_l1: "Telefonas / paprastas dronas (vieno dažnio L1/E1)", dev_dual: "Dviejų dažnių telefonas / dronas (L1 + L5/E5a)",
    dev_rtk: "RTK / geodezija / tikslusis ūkininkavimas (kelių dažnių)", dev_avi: "Aviacija (GPS L1 C/A + EGNOS)",
    h_spoof: "Per pastarąsias 24 h netoliese galimas GNSS klastojimas — nepasikliaukite vien palydovine padėtimi",
    h_now: "Šiuo metu netoliese GNSS trikdžiai — nepasikliaukite vien GPS L1",
    h_hours: "Netoliese trikdžiai: {n} val. iš pastarųjų 24 val.",
    h_sparse: "{b} iš {s} netoliese skridusių orlaivių pranešė apie pablogėjusį GNSS (retas eismas)",
    h_clean: "Per pastarąsias 24 h netoliese skridę orlaiviai trikdžių neužfiksavo",
    h_ground_ok: "Antžeminė stotis {name} ({d} km): visi signalai veikia",
    h_seen_ok: " · netoliese skridusių orlaivių: {s}, trikdžių nėra", h_no_air: " — {r} km spinduliu orlaivių duomenų nėra",
    h_unknown: "Per pastarąsias 24 h {r} km spinduliu orlaivių duomenų nėra — būklė nežinoma",
    h_gj_red: "Dienos oro žemėlapis {day} (GPSJam): trikdžiai {red} iš {n} netoliese esančių langelių",
    h_gj_clean: "Dienos oro žemėlapis {day} (GPSJam): netoliese esančiuose langeliuose trikdžių nėra (langelių: {n})",
    h_thin: "Tikriausiai gerai, bet duomenų mažai: stotis {name} ({d} km), visi signalai veikia; netoliese praskridusių orlaivių: {s}",
    legend: "Legenda",
    tab_overview: "Apžvalga",
    tab_place: "Vieta",
    tab_station: "Stotis",
    tab_events: "Įvykiai",
    hint_place: "Ieškokite miesto, miestelio, oro uosto ar Klaipėdos jūrų uosto arba spustelėkite vietą žemėlapyje.",
    st_lt: "Lietuva",
    st_daily: "dienos žemėlapis",
    st_air_none: "Ore: šią valandą duomenų nėra",
    st_air_bad: "Ore: trikdžiai (zonų: <b>{n}</b>)",
    st_air_warn: "Ore: nedideli trikdžiai (zonų: <b>{n}</b>)",
    st_air_ok: "Ore: normalu (zonų su duomenimis: {n})",
    st_gnd_none: "Žemėje: duomenys dar nepaskelbti",
    st_gnd_bad: "Žemėje: signalai nepatikimi",
    st_gnd_warn: "Žemėje: signalai su trikdžiais",
    st_gnd_ok: "Žemėje: visi signalai veikia (stočių: {n})",
    st_spoof: "Galimas klastojimas per 24 val.: <b>{n}</b>",
    st_nospoof: "Klastojimo požymių nėra (24 h)",
    st_advice: "Patarimas: naudokite kelių dažnių imtuvus (Galileo E5a/E5b, GPS L5)",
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
