/* Device-class verdicts: translate per-band ground status into "will MY receiver work?".
   Input: { GPS_L1: "usable"|"degraded"|"unreliable", GAL_E1: ..., ... } (bands a station measured).
   Pure function (no DOM) so it can be unit-tested with node. */
"use strict";
(function (root) {
  const RANK = { usable: 0, degraded: 1, unreliable: 2 };
  const best = (st, bands) => {
    const v = bands.map((b) => st[b]).filter((x) => x in RANK);
    return v.length ? v.reduce((a, b) => (RANK[b] < RANK[a] ? b : a)) : null;
  };
  // frequency groups (signals on the same carrier are jammed together)
  const FREQ = { "L1/E1": ["GPS_L1", "GAL_E1"], "L2": ["GPS_L2"], "L5/E5a": ["GPS_L5", "GAL_E5a"], "E5b": ["GAL_E5b"], "E6": ["GAL_E6"] };

  function deviceVerdicts(st) {
    const out = [];
    const l1 = best(st, FREQ["L1/E1"]);
    if (l1) out.push({ device: "Phone / basic drone (single-frequency L1/E1)", status: l1,
      why: "uses only the L1/E1 band" });
    const l5 = best(st, FREQ["L5/E5a"]);
    if (l1 && l5) {
      const s = RANK[l5] < RANK[l1] ? l5 : l1;
      out.push({ device: "Dual-frequency phone / drone (L1 + L5/E5a)", status: s,
        why: RANK[l5] < RANK[l1] ? "can fall back on L5/E5a — only if the receiver tracks L5 on its own" : "both bands equally affected" });
    }
    const groups = Object.entries(FREQ).map(([g, b]) => [g, best(st, b)]).filter(([, s]) => s);
    if (groups.length >= 3) {
      const ok = groups.filter(([, s]) => s === "usable").length;
      const okish = groups.filter(([, s]) => s !== "unreliable").length;
      out.push({ device: "RTK / survey / precision farming (multi-band)", status: ok >= 2 ? "usable" : okish >= 2 ? "degraded" : "unreliable",
        why: `${ok} of ${groups.length} frequency bands fully usable (RTK needs ≥ 2)` });
    }
    if (st.GPS_L1) {
      const eg = st.EGNOS_L1;
      const s = eg && RANK[eg] > RANK[st.GPS_L1] ? eg : st.GPS_L1;  // SBAS approach needs both GPS L1 and EGNOS
      out.push({ device: "Aviation (GPS L1 C/A + EGNOS)", status: s,
        why: eg ? `GPS L1 ${st.GPS_L1}, EGNOS signal ${eg}` : "certified avionics use GPS L1 (EGNOS not measured at this station)" });
    }
    return out;
  }
  root.deviceVerdicts = deviceVerdicts;
  if (typeof module !== "undefined") module.exports = { deviceVerdicts };
})(typeof window !== "undefined" ? window : globalThis);
