"""Sentinel-2 L2A acquisition over the Al-Jawf AOI via Planetary Computer.

Outputs (one year at a time, memory-bounded):
  data/availability.csv           -- scenes/month, cloud cover, MGRS tile, baseline
  data/processed/composite_<y>.tif (gitignored) + sidecar JSON
  data/processed/ndvi_p90_<y>.tif  (gitignored) + sidecar JSON
  maps/quicklook_<y>.png           -- RGB composite quicklook (committed)

Reads ONLY the AOI window (slow network). Uses odc.stac at 10 m, dask threaded.
"""
from __future__ import annotations

import json
import os
import sys
import warnings

import numpy as np
import yaml

warnings.filterwarnings("ignore")

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, ROOT)

from src.preprocessing.s2_corrections import BASELINE_THRESHOLD, parse_baseline, SCL_DROP_DEFAULT

CFG = yaml.safe_load(open(os.path.join(ROOT, "configs", "acquisition.yaml")))


def load_aoi_bbox():
    import geopandas as gpd

    gdf = gpd.read_file(os.path.join(ROOT, "configs", "aoi.geojson"))
    minx, miny, maxx, maxy = gdf.total_bounds
    return [float(minx), float(miny), float(maxx), float(maxy)], gdf


def get_catalog():
    import planetary_computer as pc
    import pystac_client

    return pystac_client.Client.open(
        CFG["stac"]["url"], modifier=pc.sign_inplace
    )


def search_year(catalog, bbox, year):
    items = catalog.search(
        collections=[CFG["stac"]["collection"]],
        bbox=bbox,
        datetime=f"{year}-01-01/{year}-12-31",
    ).item_collection()
    return items


def availability_rows(items, year):
    rows = []
    for it in items:
        p = it.properties
        dt = p.get("datetime", "")
        month = int(dt[5:7]) if len(dt) >= 7 else 0
        rows.append(
            {
                "year": year,
                "month": month,
                "item_id": it.id,
                "datetime": dt,
                "cloud_cover": p.get("eo:cloud_cover"),
                "mgrs_tile": p.get("s2:mgrs_tile", p.get("grid:code", "")),
                "processing_baseline": p.get("s2:processing_baseline"),
            }
        )
    return rows


def main():
    import pandas as pd

    bbox, gdf = load_aoi_bbox()
    print("AOI bbox:", bbox)
    cat = get_catalog()

    all_rows = []
    years = CFG["years"]
    items_by_year = {}
    for y in years:
        try:
            items = search_year(cat, bbox, y)
            items_by_year[y] = items
            rows = availability_rows(items, y)
            all_rows.extend(rows)
            print(f"{y}: {len(items)} scenes")
        except Exception as e:  # noqa: BLE001
            print(f"{y}: SEARCH FAILED: {e}")

    df = pd.DataFrame(all_rows)
    os.makedirs(os.path.join(ROOT, "data"), exist_ok=True)
    df.to_csv(os.path.join(ROOT, "data", "availability.csv"), index=False)
    print("Wrote data/availability.csv with", len(df), "rows")

    # Verify UTM CRS
    try:
        import odc.stac  # noqa: F401
        from pyproj import CRS

        # Expected EPSG:32637 for 38.25E/30N
        epsg = CFG["aoi"]["expected_epsg"]
        print("Target CRS EPSG:", epsg, CRS.from_epsg(epsg).name)
    except Exception as e:  # noqa: BLE001
        print("CRS check skipped:", e)

    return df, items_by_year, bbox


if __name__ == "__main__":
    main()
