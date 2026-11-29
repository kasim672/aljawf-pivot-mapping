"""Fast single-scene quicklook + candidate detection for ONE year.

Bounded alternative to the full median composite (which did not finish within
the processing budget on this memory-starved machine -- see docs/reproducibility.md).
Reads ONE least-cloudy Jan-Mar scene over the AOI window, writes an RGB
quicklook and an NDVI-based candidate GeoJSON. This is a reduced experiment and
is documented as such; it is NOT the planned 6-scene median composite.
"""
from __future__ import annotations

import json
import os
import sys
import warnings

import numpy as np

warnings.filterwarnings("ignore")
os.environ.setdefault("OMP_NUM_THREADS", "2")

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, ROOT)

from src.acquisition.fetch import get_catalog, load_aoi_bbox, search_year
from src.annotation.proposals import CandidateConfig, detect
from src.preprocessing.s2_corrections import needs_offset


def run(year=2023):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import odc.stac
    import geopandas as gpd
    from shapely.geometry import shape
    from skimage import measure

    bbox, _ = load_aoi_bbox()
    cat = get_catalog()
    items = search_year(cat, bbox, year)
    jm = [it for it in items if it.properties.get("datetime", "")[5:7] in ("01", "02", "03")]
    jm.sort(key=lambda it: it.properties.get("eo:cloud_cover") or 999)
    best = jm[0]
    print("Scene:", best.id, "cloud%", best.properties.get("eo:cloud_cover"),
          "baseline", best.properties.get("s2:processing_baseline"))

    ds = odc.stac.load([best], bands=["B02", "B03", "B04", "B08", "SCL"],
                       bbox=bbox, resolution=10,
                       chunks={"x": 1024, "y": 1024}, groupby="solar_day")
    arr = ds.isel(time=0).compute()
    off = needs_offset(best.properties.get("s2:processing_baseline"))
    def band(n):
        b = arr[n].values.astype("float32")
        if off and n != "SCL":
            b = np.clip(b - 1000, 0, None)
        return b
    b2, b3, b4, b8, scl = band("B02"), band("B03"), band("B04"), band("B08"), arr["SCL"].values
    print("AOI shape:", b4.shape, "CRS:", ds.rio.crs if hasattr(ds, "rio") else ds.odc.crs)

    # RGB quicklook
    rgb = np.dstack([b4, b3, b2]) / 3000.0
    rgb = np.clip(rgb, 0, 1)
    os.makedirs(os.path.join(ROOT, "maps"), exist_ok=True)
    fig, ax = plt.subplots(figsize=(6, 6))
    ax.imshow(rgb); ax.set_title(f"Al-Jawf AOI {year} single scene (RGB)\n{best.id}")
    ax.axis("off")
    fig.savefig(os.path.join(ROOT, "maps", f"quicklook_{year}.png"), dpi=90, bbox_inches="tight")
    plt.close(fig)

    # NDVI + detect
    ndvi = (b8 - b4) / (b8 + b4 + 1e-6)
    valid = ~np.isin(scl, [3, 8, 9, 10])
    ndvi = np.where(valid, ndvi, 0.0)
    cfg = CandidateConfig()
    labels, cands = detect(ndvi, cfg)
    print(f"candidates (UNREVIEWED): {len(cands)}")

    # NDVI quicklook with candidate overlay
    fig, ax = plt.subplots(figsize=(6, 6))
    ax.imshow(ndvi, cmap="RdYlGn", vmin=-0.1, vmax=0.8)
    ax.contour(labels > 0, colors="blue", linewidths=0.4)
    ax.set_title(f"Al-Jawf AOI {year} NDVI + {len(cands)} UNREVIEWED candidates")
    ax.axis("off")
    fig.savefig(os.path.join(ROOT, "maps", f"ndvi_candidates_{year}.png"), dpi=100, bbox_inches="tight")
    plt.close(fig)

    # Polygonize candidates in pixel coords -> map to CRS using transform
    transform = ds.odc.geobox.affine
    crs = ds.odc.geobox.crs
    polys, rows = [], []
    for c in cands:
        mask = labels == c["label"]
        contours = measure.find_contours(mask.astype(float), 0.5)
        if not contours:
            continue
        cont = max(contours, key=len)
        coords = [transform * (x, y) for y, x in cont]  # (col,row)->(x,y)
        from shapely.geometry import Polygon
        poly = Polygon(coords)
        if not poly.is_valid or poly.area <= 0:
            continue
        polys.append(poly)
        rows.append({"candidate_id": c["label"], "area_ha": round(c["area_ha"], 2),
                     "circularity": c["circularity"], "year_ref": year,
                     "review_status": "proposed", "source": "ndvi_classical_detector_SINGLE_SCENE",
                     "note": "UNREVIEWED candidate, not ground truth"})
    gdf = gpd.GeoDataFrame(rows, geometry=polys, crs=crs)
    total_area = float(gdf["area_ha"].sum()) if len(gdf) else 0.0
    gdf_wgs = gdf.to_crs(4326)
    os.makedirs(os.path.join(ROOT, "results"), exist_ok=True)
    out = os.path.join(ROOT, "results", f"candidates_{year}.geojson")
    gdf_wgs.to_file(out, driver="GeoJSON")
    print(f"wrote {out}: {len(gdf)} candidates, {total_area:.1f} ha (UNREVIEWED)")

    summary = {
        "year": year, "scene_id": best.id,
        "cloud_cover": best.properties.get("eo:cloud_cover"),
        "processing_baseline": best.properties.get("s2:processing_baseline"),
        "offset_applied": bool(off),
        "n_candidates_UNREVIEWED": len(gdf),
        "total_candidate_area_ha_UNREVIEWED": round(total_area, 1),
        "crs": str(crs), "aoi_shape": list(b4.shape),
        "method": "SINGLE low-cloud scene (reduced from planned 6-scene median; see docs/reproducibility.md)",
    }
    json.dump(summary, open(os.path.join(ROOT, "results", f"detect_summary_{year}.json"), "w"), indent=2)
    print(json.dumps(summary, indent=2))
    return summary


if __name__ == "__main__":
    y = int(sys.argv[1]) if len(sys.argv) > 1 else 2023
    run(y)
