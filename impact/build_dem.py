"""Copernicus DEM (GLO-90) terrain grid for the What-if line-of-sight model -> data/dem_lt.bin + data/dem_lt.json.

Source: Copernicus DEM GLO-90 (© DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018, provided under
COPERNICUS by the European Union and ESA), public COG tiles on AWS (copernicus-dem-90m). Each 1°x1° tile is read
at a decimated resolution (~0.01°, about 1 km) and written as one little-endian int16 grid (metres, north-up).
Usage:  python3 impact/build_dem.py
"""
import json
import sys
from pathlib import Path

import numpy as np
import rasterio
from rasterio.enums import Resampling

ROOT = Path(__file__).resolve().parents[1]
LAT0, LAT1, LON0, LON1 = 53, 57, 20, 28          # covers Lithuania + 1° margin for the jammer horizon
STEP = 100                                       # cells per degree (0.01°)
URL = ("https://copernicus-dem-90m.s3.amazonaws.com/Copernicus_DSM_COG_30_{ns}{lat:02d}_00_{ew}{lon:03d}_00_DEM/"
       "Copernicus_DSM_COG_30_{ns}{lat:02d}_00_{ew}{lon:03d}_00_DEM.tif")


def main():
    H, W = (LAT1 - LAT0) * STEP, (LON1 - LON0) * STEP
    grid = np.zeros((H, W), dtype=np.int16)      # sea / missing tile = 0 m
    ok, miss = 0, []
    for lat in range(LAT0, LAT1):
        for lon in range(LON0, LON1):
            url = URL.format(ns="N", lat=lat, ew="E", lon=lon)
            try:
                with rasterio.open(url) as src:
                    a = src.read(1, out_shape=(STEP, STEP), resampling=Resampling.average)
            except Exception as e:  # noqa: BLE001  (sea tiles do not exist)
                miss.append(f"N{lat}E{lon:03d}")
                continue
            r0 = (LAT1 - 1 - lat) * STEP
            c0 = (lon - LON0) * STEP
            grid[r0:r0 + STEP, c0:c0 + STEP] = np.clip(np.nan_to_num(a), -100, 3000).astype(np.int16)
            ok += 1
    if ok == 0:
        sys.exit("!!! no Copernicus DEM tile could be read — nothing written !!!")
    (ROOT / "data" / "dem_lt.bin").write_bytes(grid.astype("<i2").tobytes())
    (ROOT / "data" / "dem_lt.json").write_text(json.dumps({
        "lat_top": LAT1, "lon_left": LON0, "step_deg": 1 / STEP, "rows": H, "cols": W, "dtype": "int16 LE, metres",
        "source": "Copernicus DEM GLO-90 (© DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018, "
                  "provided under COPERNICUS by the European Union and ESA), averaged to 0.01°",
        "missing_tiles_as_0m": miss}))
    print(f"✓ {ok} tiles, {len(miss)} missing (sea): {miss}; max {grid.max()} m; WROTE data/dem_lt.bin ({grid.nbytes//1024} KB)")


if __name__ == "__main__":
    main()
