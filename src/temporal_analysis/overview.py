"""Headline figures: maps/study_area.png and figures/overview.png.

study_area.png: AOI box on Saudi Arabia and neighbours (Natural Earth 110m
countries, public domain, cached in data/cache/) with a lat/lon grid.
overview.png: left = NDVI of one scene with candidate outlines (UNVALIDATED);
right = annual candidate count and area with within-season min-max bands.
"""
from __future__ import annotations

import json
import os
import sys
import warnings

import numpy as np

warnings.filterwarnings("ignore")
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, ROOT)
OUTLINE_YEAR = 2023


def study_area():
    import geopandas as gpd
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Rectangle
    aoi = gpd.read_file(os.path.join(ROOT, "configs", "aoi.geojson"))
    minx, miny, maxx, maxy = aoi.total_bounds
    world = gpd.read_file(os.path.join(ROOT, "data", "cache", "ne_110m_admin_0_countries.geojson"))
    fig, (a, b) = plt.subplots(1, 2, figsize=(11, 5), gridspec_kw={"width_ratios": [1.3, 1]})
    world.plot(ax=a, color="#f0ead6", edgecolor="#777", linewidth=0.6)
    sa = world[world["ADMIN"] == "Saudi Arabia"]
    sa.plot(ax=a, color="#e0d5a8", edgecolor="k", linewidth=1.0)
    a.add_patch(Rectangle((minx, miny), maxx - minx, maxy - miny, fill=False, ec="red", lw=1.5))
    a.annotate("AOI", (maxx, maxy), xytext=(maxx + 2, maxy + 3), color="red",
               arrowprops=dict(arrowstyle="-", color="red"))
    a.set_xlim(32, 60); a.set_ylim(14, 36)
    a.grid(True, ls=":", lw=0.6); a.set_xlabel("longitude (deg E)"); a.set_ylabel("latitude (deg N)")
    a.set_title("Saudi Arabia (Natural Earth 110m)")
    aoi.boundary.plot(ax=b, color="red")
    b.set_xlim(minx - 0.05, maxx + 0.05); b.set_ylim(miny - 0.05, maxy + 0.05)
    b.grid(True, ls=":", lw=0.6); b.set_xlabel("longitude (deg E)"); b.set_ylabel("latitude (deg N)")
    b.set_title(f"AOI box: {minx:.3f}-{maxx:.3f} E, {miny:.3f}-{maxy:.3f} N\nSentinel-2 tile 37RDP, EPSG:32637")
    fig.tight_layout()
    os.makedirs(os.path.join(ROOT, "maps"), exist_ok=True)
    fig.savefig(os.path.join(ROOT, "maps", "study_area.png"), dpi=110, bbox_inches="tight")
    plt.close(fig)


def overview():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import pandas as pd
    from src.annotation.proposals import CandidateConfig, detect
    ps = pd.DataFrame(json.load(open(os.path.join(ROOT, "results", "multiscene_per_scene.json"))))
    r0 = ps[(ps.year == OUTLINE_YEAR) & (ps.rank_in_year == 0)].iloc[0]
    z = np.load(os.path.join(ROOT, "data", "cache", f"{OUTLINE_YEAR}_{r0['date']}_ndvi.npz"))
    ndvi = z["ndvi"]
    labels, cands = detect(ndvi, CandidateConfig())
    fig, (a, b, c) = plt.subplots(1, 3, figsize=(15, 4.8), gridspec_kw={"width_ratios": [1.2, 1, 1]})
    a.imshow(ndvi, cmap="Greens", vmin=0, vmax=0.8)
    a.contour(labels > 0, levels=[0.5], colors="red", linewidths=0.6)
    a.set_title(f"{r0['date']}: NDVI with {len(cands)} candidate outlines\n(UNREVIEWED detector output)")
    a.axis("off")
    st = ps.groupby("year").agg(cm=("n_candidates", "median"), cmin=("n_candidates", "min"),
                                cmax=("n_candidates", "max"), am=("area_ha", "median"),
                                amin=("area_ha", "min"), amax=("area_ha", "max")).reset_index()
    for ax, m, lo, hi, lab, col in [(b, "cm", "cmin", "cmax", "candidate count", "#08519c"),
                                   (c, "am", "amin", "amax", "candidate area (ha)", "#238b45")]:
        ax.fill_between(st.year, st[lo], st[hi], alpha=0.35, color=col, label="min-max of scenes in Feb-Apr")
        ax.plot(st.year, st[m], "o-", color=col, label="median")
        for y, g in ps.groupby("year"):
            ax.scatter([y] * len(g), g["n_candidates" if m == "cm" else "area_ha"], s=12, c="k", zorder=3)
        ax.set_xlabel("year"); ax.set_ylabel(lab); ax.legend(fontsize=7)
        ax.set_title(f"{lab} per year (black dots = single scenes)")
    fig.tight_layout()
    fig.savefig(os.path.join(ROOT, "figures", "overview.png"), dpi=115, bbox_inches="tight")
    plt.close(fig)


if __name__ == "__main__":
    study_area()
    if os.path.exists(os.path.join(ROOT, "results", "multiscene_per_scene.json")):
        overview()
