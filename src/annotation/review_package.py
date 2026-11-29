"""Build the human-review package GeoPackage for the user to edit in QGIS.

Converts UNREVIEWED candidates for a reference year into a review layer with the
schema fields requested. review_status is ALWAYS 'proposed' -- never 'accepted'.
"""
from __future__ import annotations

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
RESULTS = os.path.join(ROOT, "results")


def build(year=2023):
    import geopandas as gpd

    src = os.path.join(RESULTS, f"candidates_{year}.geojson")
    if not os.path.exists(src):
        raise FileNotFoundError(src)
    gdf = gpd.read_file(src)
    gdf = gdf.reset_index(drop=True)
    out = gdf.copy()
    out["farm_id"] = [f"AJ{year}-{i:04d}" for i in range(len(out))]
    out["status"] = "unknown"       # to be set by reviewer: active/fallow/partial
    out["shape_type"] = "circle"    # candidate assumption; reviewer confirms
    out["year_ref"] = year
    out["source"] = "ndvi_classical_detector_SINGLE_SCENE"
    out["review_status"] = "proposed"  # never set to accepted by code; set by the reviewer
    out["reviewer"] = ""
    out["notes"] = ""
    keep = ["farm_id", "status", "shape_type", "year_ref", "source",
            "review_status", "reviewer", "notes", "area_ha", "circularity",
            "geometry"]
    out = out[[c for c in keep if c in out.columns]]
    dst = os.path.join(RESULTS, f"review_{year}.gpkg")
    out.to_file(dst, driver="GPKG", layer="candidate_farms")
    print(f"wrote {dst}: {len(out)} proposed farms (review_status=proposed)")
    return dst


if __name__ == "__main__":
    y = int(sys.argv[1]) if len(sys.argv) > 1 else 2023
    build(y)
