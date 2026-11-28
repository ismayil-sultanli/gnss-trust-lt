"""Screenshots of the real dashboard for the pitch deck -> pitch/screens/*.jpg

Needs the local server (python3 -m http.server 8000 from the repo root) or pass a base URL.
Usage:  python3 pitch/screenshots.py [http://127.0.0.1:8000/web/]
"""
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "pitch" / "screens"
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000/web/"
SCENES = {
    "01_overview_air_live": "#h=2026-11-28T12",
    "02_spoofing": "#event=spoofing",
    "03_ground_redzikowo_signals": "#event=ground",
    "04_place_klaipeda": "#h=2026-11-28T12&place=Klaipeda",
    "05_history_23nov": "#h=2026-11-23T11",
}


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        b = p.chromium.launch()
        for name, h in SCENES.items():
            pg = b.new_page(viewport={"width": 1600, "height": 960}, device_scale_factor=2)
            errors = []
            pg.on("pageerror", lambda e: errors.append(str(e)))
            pg.goto(BASE + h, wait_until="load", timeout=90000)
            pg.wait_for_function("() => typeof S !== \"undefined\" && S.hours.length > 0", timeout=60000)
            pg.wait_for_timeout(9000)  # map fly animation + tiles
            pg.screenshot(path=str(OUT / f"{name}.jpg"), type="jpeg", quality=88)
            print(f"{'✓' if not errors else '!'} {name}.jpg {errors[:1] if errors else ''}")
            pg.close()
        b.close()


if __name__ == "__main__":
    main()
