"""Temporal analysis of UNREVIEWED candidate pivots across years.

Reads results/candidates_<year>.geojson and detect_summary_<year>.json, builds
annual counts/areas, new/disappeared counts via centroid matching, and figures.
ALL outputs are unvalidated classical-detector output, not ground truth.
"""
from __future__ import annotations

import glob
import json
import os
import re
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
RESULTS = os.path.join(ROOT, "results")
FIGS = os.path.join(ROOT, "figures")
os.makedirs(FIGS, exist_ok=True)

MATCH_DIST_M = 300.0  # ASSUMPTION: centroids within 300 m are the same pivot


def load_years():
    import geopandas as gpd

    data = {}
    for f in sorted(glob.glob(os.path.join(RESULTS, "candidates_*.geojson"))):
        m = re.search(r"candidates_(\d{4})", f)
        if not m:
            continue
        year = int(m.group(1))
        gdf = gpd.read_file(f).to_crs(32637)  # metric centroids
        gdf["cx"] = gdf.geometry.centroid.x
        gdf["cy"] = gdf.geometry.centroid.y
        data[year] = gdf
    return data


def match_counts(prev, cur):
    """New and disappeared counts via nearest-centroid matching within MATCH_DIST_M."""
    if prev is None or len(prev) == 0:
        return len(cur), 0
    from scipy.spatial import cKDTree

    tree = cKDTree(np.c_[prev["cx"], prev["cy"]])
    d, _ = tree.query(np.c_[cur["cx"], cur["cy"]], k=1)
    new = int(np.sum(d > MATCH_DIST_M))
    tree2 = cKDTree(np.c_[cur["cx"], cur["cy"]])
    d2, _ = tree2.query(np.c_[prev["cx"], prev["cy"]], k=1)
    disappeared = int(np.sum(d2 > MATCH_DIST_M))
    return new, disappeared


def main():
    data = load_years()
    years = sorted(data)
    rows = []
    prev = None
    for y in years:
        gdf = data[y]
        area = float(gdf["area_ha"].sum())
        new, gone = match_counts(prev, gdf)
        rows.append({
            "year": y,
            "n_candidates_UNREVIEWED": len(gdf),
            "total_area_ha_UNREVIEWED": round(area, 1),
            "mean_area_ha": round(float(gdf["area_ha"].mean()), 2),
            "mean_circularity": round(float(gdf["circularity"].mean()), 3),
            "new_vs_prev": new,
            "disappeared_vs_prev": gone,
        })
        prev = gdf

    import csv
    out = os.path.join(RESULTS, "annual_summary.csv")
    with open(out, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    print("wrote", out)
    for r in rows:
        print(r)

    yrs = [r["year"] for r in rows]
    counts = [r["n_candidates_UNREVIEWED"] for r in rows]
    areas = [r["total_area_ha_UNREVIEWED"] for r in rows]

    plt.figure(figsize=(5, 3.2))
    plt.bar([str(y) for y in yrs], counts, color="#2a7")
    plt.ylabel("candidate pivots (UNREVIEWED)")
    plt.title("Annual candidate center-pivot count\n(unvalidated detector output)")
    plt.tight_layout(); plt.savefig(os.path.join(FIGS, "annual_count.png"), dpi=100); plt.close()

    plt.figure(figsize=(5, 3.2))
    plt.bar([str(y) for y in yrs], areas, color="#38c")
    plt.ylabel("candidate irrigated area (ha, UNREVIEWED)")
    plt.title("Annual candidate irrigated area\n(unvalidated detector output)")
    plt.tight_layout(); plt.savefig(os.path.join(FIGS, "annual_area.png"), dpi=100); plt.close()

    plt.figure(figsize=(5.5, 3.4))
    ax1 = plt.gca()
    ax1.plot(yrs, counts, "o-", color="#2a7", label="count")
    ax1.set_ylabel("candidate count", color="#2a7")
    ax2 = ax1.twinx()
    ax2.plot(yrs, areas, "s--", color="#38c", label="area ha")
    ax2.set_ylabel("area (ha)", color="#38c")
    ax1.set_xticks(yrs)
    plt.title("Candidate pivots change (unvalidated)\nAl-Jawf AOI, available years")
    plt.tight_layout(); plt.savefig(os.path.join(FIGS, "change_2019_2025.png"), dpi=100); plt.close()
    print("figures written to", FIGS)
    return rows


if __name__ == "__main__":
    main()
