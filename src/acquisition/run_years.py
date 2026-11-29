"""Driver: build composite + NDVI p90 for one or more years.

Usage: python src/acquisition/run_years.py 2023 2019 ...
Processes one year at a time to bound memory and network.
"""
from __future__ import annotations

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, ROOT)

from src.acquisition.composite import build_composite, build_ndvi_p90
from src.acquisition.fetch import get_catalog, load_aoi_bbox, search_year


def main(years):
    bbox, _ = load_aoi_bbox()
    cat = get_catalog()
    outdir = os.path.join(ROOT, "data", "processed")
    mapsdir = os.path.join(ROOT, "maps")
    os.makedirs(outdir, exist_ok=True)
    os.makedirs(mapsdir, exist_ok=True)
    for y in years:
        print(f"=== YEAR {y} ===", flush=True)
        items = search_year(cat, bbox, int(y))
        try:
            build_composite(items, bbox, int(y), outdir, mapsdir)
        except Exception as e:  # noqa: BLE001
            print(f"{y}: COMPOSITE FAILED: {e}", flush=True)
        try:
            build_ndvi_p90(items, bbox, int(y), outdir)
        except Exception as e:  # noqa: BLE001
            print(f"{y}: NDVI FAILED: {e}", flush=True)


if __name__ == "__main__":
    yrs = sys.argv[1:] or ["2023"]
    main(yrs)
