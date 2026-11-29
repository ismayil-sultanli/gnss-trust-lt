"""Records a 60–90 s demo video of the live dashboard (full-screen 1920x1080, captions) -> MP4.

Usage:  python3 pitch/record_video.py [base_url] [out.mp4]
Needs: playwright (chromium) and imageio-ffmpeg.
"""
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import imageio_ffmpeg
from playwright.sync_api import sync_playwright

BASE = sys.argv[1] if len(sys.argv) > 1 else "https://ismayil-sultanli.github.io/gnss-trust-lt/web/"
OUT = Path(sys.argv[2] if len(sys.argv) > 2 else "GNSS_Trust_LT_demo.mp4").resolve()
W, H = 1920, 1080

OVERLAY = r"""
(() => {
  const css = `
  #gtl-cap{position:fixed;left:50%;bottom:118px;transform:translateX(-50%);z-index:99999;max-width:1300px;
    background:rgba(20,20,22,.86);color:#fff;font:600 27px/1.35 -apple-system,"SF Pro Display","Helvetica Neue",Arial,sans-serif;
    padding:16px 28px;border-radius:16px;box-shadow:0 8px 30px rgba(0,0,0,.25);text-align:center;opacity:0;transition:opacity .45s}
  #gtl-cap small{display:block;font-weight:500;font-size:20px;color:#d1d1d6;margin-top:4px}
  #gtl-card{position:fixed;inset:0;z-index:100000;display:flex;flex-direction:column;align-items:center;justify-content:center;
    background:#111113;color:#fff;font-family:-apple-system,"SF Pro Display","Helvetica Neue",Arial,sans-serif;transition:opacity .7s}
  #gtl-card h1{font-size:84px;margin:0 0 18px;letter-spacing:-.02em}
  #gtl-card p{font-size:32px;color:#d1d1d6;margin:6px 0;text-align:center;max-width:1400px}
  #gtl-card .tags{margin-top:34px;font-size:24px;color:#a1a1a6;letter-spacing:.08em}
  #gtl-cap .dot,#gtl-card .dot{display:inline-block;width:12px;height:12px;border-radius:50%;background:#e0201b;margin-right:10px;vertical-align:4px}`;
  const add = () => {
    if (document.getElementById("gtl-style")) return;
    const s = document.createElement("style"); s.id = "gtl-style"; s.textContent = css; document.head.appendChild(s);
    const c = document.createElement("div"); c.id = "gtl-cap"; document.body.appendChild(c);
    const k = document.createElement("div"); k.id = "gtl-card";
    k.innerHTML = `<h1>GNSS Trust LT</h1><p>Where satellite positioning can't be trusted in Lithuania —</p><p>and which signal still works.</p>
      <div class="tags">GALILEO · EGNOS · COPERNICUS · LIVE OPEN DATA</div>`;
    document.body.appendChild(k);
  };
  if (document.body) add(); else document.addEventListener("DOMContentLoaded", add);
  window.__cap = (t, sub) => { const c = document.getElementById("gtl-cap"); c.style.opacity = 0;
    setTimeout(() => { c.innerHTML = t + (sub ? `<small>${sub}</small>` : ""); c.style.opacity = 1; }, 250); };
  window.__capOff = () => { document.getElementById("gtl-cap").style.opacity = 0; };
  window.__card = (html) => { const k = document.getElementById("gtl-card"); if (html) k.innerHTML = html; k.style.opacity = 1; k.style.pointerEvents = "auto"; };
  window.__cardOff = () => { const k = document.getElementById("gtl-card"); k.style.opacity = 0; k.style.pointerEvents = "none"; };
})();
"""


def main():
    tmp = Path(tempfile.mkdtemp())
    with sync_playwright() as p:
        b = p.chromium.launch()
        ctx = b.new_context(viewport={"width": W, "height": H}, record_video_dir=str(tmp),
                            record_video_size={"width": W, "height": H})
        ctx.add_init_script(OVERLAY)
        pg = ctx.new_page()
        w = pg.wait_for_timeout
        ev = pg.evaluate
        pg.goto(BASE, wait_until="load", timeout=90000)
        pg.wait_for_function("() => typeof S !== 'undefined' && S.hours.length > 0 && typeof map !== 'undefined' && typeof TR !== 'undefined' && TR.marks.size > 50", timeout=90000)
        ev("document.querySelector('.legend').open = false")
        ev("map.setView([55.25, 23.6], 7)")
        w(2500)
        # 1 — live map
        ev("__cardOff()")
        w(700)
        ev("__cap('<span class=dot></span>LIVE map of GNSS trust around Lithuania', 'Every aircraft coloured by the GPS accuracy it reports · cells = last 60 min · updated every 30 s')")
        w(8000)
        # 2 — region overview
        ev("map.flyTo([56.0, 22.3], 6, {duration: 2})")
        ev("__cap('Red cells: many aircraft report degraded GNSS', 'Air data from ADS-B · ground truth from 13 EUREF reference stations')")
        w(7000)
        # 3 — spoofing
        ev("location.hash = 'event=spoofing'")
        ev("__cap('Possible spoofing', 'Aircraft positions jumping faster than 1,200 km/h — purple dashed tracks')")
        w(9500)
        # 4 — ground event: which signal still works
        ev("spoofTracksToggle(false); trafficToggle(false); location.hash = 'event=ground'")
        ev("__cap('Ground truth: which signal still works?', 'Redzikowo, 23 Nov · GPS L1 −9.6 dB · Galileo E1 −11.3 dB · Galileo E5a only −3.3 dB → use dual-frequency')")
        w(11000)
        # 5 — place check, airline, EGNOS
        ev("location.hash = ''; trafficToggle(true); $('go-live').click(); $('persona').value = 'airline'; $('persona').dispatchEvent(new Event('change'))")
        ev("checkPlace(S.sites.features.find(f => f.properties.name.includes('Kaunas Int')))")
        ev("__cap('Check a place: Kaunas Airport', 'Verdict per user type · Copernicus exposure · EGNOS approach risk')")
        w(4500)
        ev("(() => { const el = document.querySelector('[data-panel=place]'); const sc = el.closest('.panel') || el.parentElement; const t = [...el.querySelectorAll('.card-label')].find(x => x.textContent.includes('EGNOS')); if (t) t.scrollIntoView({behavior: 'smooth', block: 'center'}); })()")
        w(6000)
        # 6 — what-if simulation with Copernicus DEM
        ev("document.querySelector('.tab[data-tab=sim]').click()")
        w(600)
        ev("$('sim-type').value = 'ppd'; $('sim-pow').value = '1'; $('sim-h').value = '30'; map.flyTo([55.0, 23.9], 8, {duration: 1.5})")
        ev("__cap('What-if (simulation): a jammer near Kaunas', 'Copernicus terrain decides where it really reaches · advice: switch to Galileo E5a / GPS L5')")
        w(1800)
        ev("map.fire('click', {latlng: L.latLng(55.0, 23.9)})")
        w(9500)
        # 7 — replay history
        ev("document.querySelector('.tab[data-tab=overview]').click()")
        ev("(() => { const i = S.hours.indexOf(Date.parse('2026-11-28T10:00:00Z')); S.idx = i; $('slider').value = i; update(); map.flyTo([55.6, 21.5], 6, {duration: 1.5}); })()")
        ev("__cap('Replay any hour', '28 Nov, 10:00 UTC · red aircraft fly inside red cells · works offline for field crews')")
        w(8000)
        # 8 — end card
        ev("__capOff()")
        ev("""__card(`<h1>GNSS Trust LT</h1><p>Live, open, verified · Galileo · EGNOS · Copernicus</p>
          <p style="margin-top:30px;color:#fff">ismayil-sultanli.github.io/gnss-trust-lt/web</p>
          <p>github.com/ismayil-sultanli/gnss-trust-lt</p>
          <div class="tags">CASSINI HACKATHON · KAUNAS · CHALLENGE #1</div>`)""")
        w(6000)
        video = pg.video.path()
        ctx.close()
        b.close()
    ff = imageio_ffmpeg.get_ffmpeg_exe()
    # trim the page-loading seconds before the first frame we control (the title card covers them anyway)
    subprocess.run([ff, "-y", "-loglevel", "error", "-i", str(video), "-c:v", "libx264", "-pix_fmt", "yuv420p",
                    "-crf", "20", "-preset", "medium", "-movflags", "+faststart", "-an", str(OUT)], check=True)
    shutil.rmtree(tmp, ignore_errors=True)
    dur = subprocess.run([ff, "-i", str(OUT)], capture_output=True, text=True).stderr
    print(OUT, [l.strip() for l in dur.splitlines() if "Duration" in l])


if __name__ == "__main__":
    main()
