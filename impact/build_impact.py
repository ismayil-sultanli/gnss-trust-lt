"""Copernicus impact layer: what lies under each H3 cell of the air grid.

Land cover: ESA WorldCover 2021 v200 (10 m, built from Copernicus Sentinel-1 and Sentinel-2).
  Read straight from the public COGs on AWS via HTTP range requests, using the 1:8 internal
  overview (~80 m pixels). Checked on tile N54E024: built-up share 0.73 % at 1:32, 0.84 % at 1:16,
  0.93 % at 1:8 — coarser overviews under-count small settlements, so 1:8 is used.
  Classes: 10 tree cover -> forest_ha, 40 cropland -> cropland_ha, 50 built-up -> built_up_ha.
Population: GHSL GHS-POP R2023A, epoch 2025, WGS84 30 arc-sec (JRC / Copernicus EMS).
  Tiles downloaded once to raw/impact/ghsl/ (about 7 MB each).

Zonal sums: hex polygons are rasterised onto each raster's grid (exact cell membership),
pixel areas are computed per row from latitude.

Output: data/impact.json (contract in docs/GNSS_Trust_LT_TEAM_HANDOFF.md §7), plus `lt_focus`
per cell (cell centre inside the Lithuania focus box).

Usage:  python3 impact/build_impact.py
"""
import io
import json
import math
import sys
import zipfile
from pathlib import Path

import numpy as np
import rasterio
import requests
from rasterio.enums import Resampling
from rasterio.features import rasterize
from rasterio.transform import from_bounds

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
GHSL_DIR = ROOT / "raw" / "impact" / "ghsl"
LT = {"lon_min": 20.5, "lon_max": 27.0, "lat_min": 53.7, "lat_max": 56.6}
WC_URL = "https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/map/ESA_WorldCover_10m_2021_v200_{tile}_Map.tif"
WC_OVERVIEW = 8
GHSL_URL = ("https://jeodpp.jrc.ec.europa.eu/ftp/jrc-opendata/GHSL/GHS_POP_GLOBE_R2023A/"
            "GHS_POP_E2025_GLOBE_R2023A_4326_30ss/V1-0/tiles/GHS_POP_E2025_GLOBE_R2023A_4326_30ss_V1_0_{t}.zip")
CLASSES = {10: "forest_ha", 40: "cropland_ha", 50: "built_up_ha"}
EARTH_KM_PER_DEG = 111.32


def pixel_area_ha(transform, height):
    """Area (ha) of one pixel for each row of a north-up WGS84 grid."""
    dlon, dlat = transform.a, -transform.e
    lat = transform.f - (np.arange(height) + 0.5) * dlat
    km2 = (dlat * EARTH_KM_PER_DEG) * (dlon * EARTH_KM_PER_DEG * np.cos(np.radians(lat)))
    return km2 * 100.0


def cell_raster(features, transform, shape):
    """Raster of cell index (1..N, 0 = none) for the hex polygons."""
    shapes = ((f["geometry"], i + 1) for i, f in enumerate(features))
    return rasterize(shapes, out_shape=shape, transform=transform, fill=0, dtype="int32")


def wc_tiles(bounds):
    lon0, lat0, lon1, lat1 = bounds
    out = []
    for la in range(int(math.floor(lat0 / 3) * 3), int(math.ceil(lat1 / 3) * 3), 3):
        for lo in range(int(math.floor(lon0 / 3) * 3), int(math.ceil(lon1 / 3) * 3), 3):
            out.append(f"{'N' if la >= 0 else 'S'}{abs(la):02d}{'E' if lo >= 0 else 'W'}{abs(lo):03d}")
    return out


def landcover(features, bounds, sums):
    env = rasterio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", CPL_VSIL_CURL_ALLOWED_EXTENSIONS=".tif",
                       GDAL_HTTP_MAX_RETRY="3", GDAL_HTTP_RETRY_DELAY="2")
    ok, missing = [], []
    with env:
        for tile in wc_tiles(bounds):
            url = "/vsicurl/" + WC_URL.format(tile=tile)
            try:
                with rasterio.open(url) as r:
                    h, w = r.height // WC_OVERVIEW, r.width // WC_OVERVIEW
                    a = r.read(1, out_shape=(h, w), resampling=Resampling.nearest)
                    tr = from_bounds(*r.bounds, w, h)
            except Exception as e:  # noqa: BLE001
                # tiles that are entirely open sea do not exist in the bucket
                missing.append(tile)
                print(f"  - WorldCover {tile}: not available ({str(e)[:60]})")
                continue
            cells = cell_raster(features, tr, (h, w))
            area = np.broadcast_to(pixel_area_ha(tr, h)[:, None], (h, w))
            for cls, key in CLASSES.items():
                m = (a == cls) & (cells > 0)
                tot = np.bincount(cells[m], weights=area[m], minlength=len(features) + 1)
                for i in np.nonzero(tot)[0]:
                    sums[i - 1][key] += tot[i]
            ok.append(tile)
            print(f"  ✓ WorldCover {tile} ({w}x{h} px at 1:{WC_OVERVIEW})")
    return ok, missing


def ghsl_tiles(bounds):
    lon0, lat0, lon1, lat1 = bounds
    # GHSL 4326 30ss tiles are 10° x 10°, numbered from the top-left; their edges are offset:
    # R4 spans lat 49.0996..59.0996, C21 spans lon 19.9921..29.9921 (read from the tile headers).
    top, left = 89.09958, -180.00792
    row = lambda lat: int(math.floor((top - lat) / 10)) + 1  # noqa: E731
    col = lambda lon: int(math.floor((lon - left) / 10)) + 1  # noqa: E731
    return [f"R{r}_C{c}" for r in range(row(lat1), row(lat0) + 1) for c in range(col(lon0), col(lon1) + 1)]


def population(features, bounds, sums):
    GHSL_DIR.mkdir(parents=True, exist_ok=True)
    used = []
    for t in ghsl_tiles(bounds):
        tif = GHSL_DIR / f"GHS_POP_E2025_GLOBE_R2023A_4326_30ss_V1_0_{t}.tif"
        if not tif.exists():
            r = requests.get(GHSL_URL.format(t=t), timeout=300)
            if r.status_code != 200:
                print(f"  - GHSL tile {t}: HTTP {r.status_code} (no land / not published)")
                continue
            with zipfile.ZipFile(io.BytesIO(r.content)) as z:
                z.extract(tif.name, GHSL_DIR)
            print(f"  ↓ GHSL tile {t} ({len(r.content) / 1e6:.1f} MB)")
        with rasterio.open(tif) as r:
            b = r.bounds
            if b.right <= bounds[0] or b.left >= bounds[2] or b.top <= bounds[1] or b.bottom >= bounds[3]:
                continue
            win = rasterio.windows.from_bounds(max(b.left, bounds[0]), max(b.bottom, bounds[1]),
                                               min(b.right, bounds[2]), min(b.top, bounds[3]), r.transform)
            win = win.round_offsets().round_lengths()
            a = r.read(1, window=win).astype("float64")
            tr = r.window_transform(win)
        a[~np.isfinite(a) | (a < 0)] = 0  # GHSL nodata is negative
        cells = cell_raster(features, tr, a.shape)
        tot = np.bincount(cells.ravel(), weights=a.ravel(), minlength=len(features) + 1)
        for i in np.nonzero(tot)[0]:
            if i:
                sums[i - 1]["population"] += tot[i]
        used.append(t)
        print(f"  ✓ GHSL {t} window {a.shape[1]}x{a.shape[0]} px")
    return used


def main():
    grid_path = DATA / "hex_grid.geojson"
    if not grid_path.exists():
        sys.exit("!!! data/hex_grid.geojson missing — run air/build_timeseries.py first !!!")
    grid = json.loads(grid_path.read_text())
    feats = grid["features"]
    lons = [x for f in feats for x, _ in f["geometry"]["coordinates"][0]]
    lats = [y for f in feats for _, y in f["geometry"]["coordinates"][0]]
    bounds = (min(lons), min(lats), max(lons), max(lats))
    print(f"{len(feats)} cells, bounds {tuple(round(v, 2) for v in bounds)}")

    sums = [{"cropland_ha": 0.0, "built_up_ha": 0.0, "forest_ha": 0.0, "population": 0.0} for _ in feats]
    print("Land cover (ESA WorldCover 2021):")
    wc_ok, wc_missing = landcover(feats, bounds, sums)
    print("Population (GHSL GHS-POP 2025):")
    pop_ok = population(feats, bounds, sums)
    if not wc_ok:
        sys.exit("!!! No WorldCover tile could be read — impact NOT written !!!")
    if not pop_ok:
        sys.exit("!!! No GHSL population tile could be read — impact NOT written !!!")

    cells = {}
    for f, s in zip(feats, sums):
        lon, lat = f["properties"]["center"]
        cells[f["properties"]["h3"]] = {
            "cropland_ha": int(round(s["cropland_ha"])), "built_up_ha": int(round(s["built_up_ha"])),
            "forest_ha": int(round(s["forest_ha"])), "population": int(round(s["population"])),
            "lt_focus": LT["lon_min"] <= lon <= LT["lon_max"] and LT["lat_min"] <= lat <= LT["lat_max"],
        }
    out = {
        "source": {
            "landcover": "ESA WorldCover 2021 v200 (Copernicus Sentinel-1/2), 1:8 overview (~80 m)",
            "population": "GHSL GHS-POP R2023A epoch 2025, 30 arc-sec (JRC / Copernicus EMS)",
            "worldcover_tiles": wc_ok, "worldcover_tiles_missing_sea": wc_missing, "ghsl_tiles": pop_ok,
        },
        "cells": cells,
    }
    (DATA / "impact.json").write_text(json.dumps(out, separators=(",", ":")))
    lt = [v for v in cells.values() if v["lt_focus"]]
    tot = lambda vs, k: sum(v[k] for v in vs)  # noqa: E731
    print(f"\nRegion: pop {tot(cells.values(), 'population'):,} · cropland {tot(cells.values(), 'cropland_ha'):,} ha")
    print(f"LT focus cells ({len(lt)}): pop {tot(lt, 'population'):,} · cropland {tot(lt, 'cropland_ha'):,} ha "
          f"· built-up {tot(lt, 'built_up_ha'):,} ha · forest {tot(lt, 'forest_ha'):,} ha")
    print("WROTE data/impact.json")


if __name__ == "__main__":
    main()
