# GNSS Trust LT — 3-minute pitch & demo script

Live demo: https://ismayil-sultanli.github.io/gnss-trust-lt/
Numbers: always re-run `python3 pitch/pitch_numbers.py` and read them from `pitch/numbers.md` (the air
numbers grow every 30 min). Numbers marked **[numbers.md]** must be refreshed on Sunday morning.

Before you go on stage: open the demo once on the laptop that has internet (this fills the offline cache),
open the five demo links below in tabs, and set the screen zoom so the side panel is readable at the back of the room.

| Tab | Link (append to the demo URL `…/gnss-trust-lt/web/`) | Shows |
|---|---|---|
| 1 | `#h=2026-11-28T10` | Baltic air layer, 10:00 UTC |
| 2 | `#event=spoofing` | Possible spoofing (parked-aircraft pattern) |
| 3 | `#event=ground` | Redzikowo ground event: GPS L1 vs Galileo E5a |
| 4 | `#h=2026-11-28T10&place=Klaipeda` | Verdict card for Klaipėda |
| 5 | (any) + airplane mode | Offline banner + "Offline pack" |

---

## 0:00–0:30 · Problem
> "In just over two months this year, pilots filed **302 reports** of GNSS interference over Lithuania
> (RRT / Oro navigacija, LRT, 9 March 2026). Interference doesn't stop at the aircraft. Farmers' auto-steer,
> drones, the Klaipėda port and surveyors all depend on the same satellites.
> Popular public maps (gpsjam, Flightradar24) show only the sky and don't tell ground users **what to do**."

## 0:30–2:00 · Live demo (90 s)
1. **Tab 1, air layer (15 s).** "Each hexagon is about 40 km across. Colour = share of aircraft that report
   degraded GNSS, from live ADS-B we have collected every 30–60 s whenever our collector runs (gaps are shown). This is 10:00 UTC today:
   **[numbers.md: red cells / cells with data]** cells red across the Baltic. We filter out MLAT, light aircraft without
   certified GNSS and stale positions, so a red cell means at least two aircraft lost accuracy in that hour."
2. **Tab 2, spoofing (20 s). RRT rule 1: positioning can lie.** "This airliner at 27,000 ft is on its normal route.
   Within one minute its reported position jumps over 100 km to a fixed point, where it shows **8 knots at
   27,000 ft**, which is physically impossible. Then it jumps back, five times in twenty minutes. That pattern is
   consistent with spoofing. We flag it at the aircraft's real position and tell users not to trust satellite
   position alone there. On the ground we check this too: GPS-only and Galileo-only positions at every station
   are compared every day, and so far they show no sign of spoofing."
3. **Tab 3, which signal still works (25 s). RRT rule 3.** "Air data can't tell you which signal to use.
   Ground reference stations can. We process RINEX from **13 EUREF stations** around Lithuania. On 23 November
   the Redzikowo station on the Baltic coast saw **GPS L1 drop 9.6 dB and Galileo E1 11.3 dB**, while
   **Galileo E5a lost only about 3 dB** and stayed tracked. So the verdict is: L1/E1 unreliable; the E5/L5 band lost only about 3 dB and stayed tracked.
   Public per-signal monitoring exists elsewhere (e.g. GNSS-Finland); we combine it with air data and a verdict for Lithuania."
4. **Tab 4, a user's question (15 s).** "A port operator types 'Klaipėda' and gets one card: aircraft
   interference nearby in the last 24 hours, the nearest ground station's signal status, and how many people
   and how much cropland sit under that cell, from **Copernicus** (ESA WorldCover, Sentinel-1/2) and GHSL population."
5. **Airplane mode, RRT rule 2 (15 s).** "When the network is down the dashboard still opens from cache and
   says how old its data is. Crews can download an **offline pack** in advance: one small GeoJSON file with
   the risk map and verdicts."
   *(RRT rule 4, fail loudly: point at the freshness chips and the "no data" cells. We never show invented data.)*

## 2:00–2:30 · Business
> "B2G: national resilience dashboards for regulators like RRT. B2B: an API and alerts for airports,
> the Klaipėda port, ag-machinery and drone operators, and insurers. Plus a free public tier.
> We need no new hardware: we fuse open EU data (EUREF, Copernicus) with open ADS-B."

## 2:30–3:00 · Team & roadmap
> "Built this weekend on real data. Next steps: Galileo **OSNMA** authentication to confirm spoofing,
> Android phones as crowd sensors, a **LitPOS/RRT data partnership** for dense Lithuanian ground truth, a
> Baltic rollout, and integration with maritime trust tools such as TRUST-TRACK."

---

## Honest answers (Q&A)
- **"vs gpsjam?"** gpsjam covers air only, daily and globally. We add ground truth, a per-signal verdict and Copernicus impact for Lithuania, plus near-real-time data (ground data has 1–2 h latency, air is polled every 30 s, live aircraft on the map within about a minute).
- **"Did Galileo really hold up?"** In our only ground event (Redzikowo, 23 Nov) E5a lost about 3 dB against 9.6–11.3 dB for L1/E1. It was degraded, not untouched. One event is evidence, not a statistic.
- **"Ground stations in Lithuania?"** In 14 days the stations in and next to Lithuania (Vilnius, Vainode, Daugavpils, Suwałki) showed no event ≥ 6 dB. Vilnius tracks GPS only. That is why we want LitPOS.
- **"Ground events invisible in air data?"** Our one ground event (23 Nov) happened before live air collection began (28 Nov), so we can't compare them yet. Since this morning we cross-check every air event against the nearest station. Refresh this from numbers.md.
- **"Spoofing proof?"** It is a position-jump signature (> 1,200 km/h), not authentication. OSNMA is on the roadmap.
- **"Historical air data?"** The open archives are about 3.5 GB per day, which was too much for this weekend, so we collect live.
- **No politics:** say "interference in the region", never name a country.

## Backup video (60–90 s, record Saturday evening)
QuickTime → File → New Screen Recording. Walk through tabs 1→4, then turn on airplane mode and reload.
Upload unlisted and put the link on TAIKAI.
