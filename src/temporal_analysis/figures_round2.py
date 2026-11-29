"""Figures + indicative water-use estimate.

(1) figures/annual_multiscene.png: candidate count and area per year with the
    within-season min-max band (3 Feb-Apr scenes) and the median line; the
    single-scene values overplotted as points labelled "first run".
(2) results/water_use_indicative.csv + a short note: turn the AOI candidate-area
    trend into an ORDER-OF-MAGNITUDE water-volume trend using the implied mean
    depth from Lopez Valencia et al. (2020): 5.56 BCM over 2494 km2 in 2015.
    This is INDICATIVE ONLY; every assumption is listed.
"""
from __future__ import annotations

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, ROOT)

# Lopez Valencia et al. 2020 (HESS), Al Jawf 2015 (VERIFIED in docs/literature_review.md)
LOPEZ_BCM_2015 = 5.56          # billion cubic metres groundwater abstraction
LOPEZ_AREA_KM2_2015 = 2494.0   # km2 of delineated center-pivot fields


def main():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np
    import pandas as pd

    # read per-scene json (robust vs the two-block CSV)
    import json
    ps = pd.DataFrame(json.load(open(os.path.join(ROOT, "results", "multiscene_per_scene.json"))))
    stats = ps.groupby("year").agg(
        count_median=("n_candidates", "median"),
        count_min=("n_candidates", "min"), count_max=("n_candidates", "max"),
        area_median=("area_ha", "median"),
        area_min=("area_ha", "min"), area_max=("area_ha", "max"),
    ).reset_index().sort_values("year")
    years = stats["year"].values

    # single-scene values (from results/annual_summary.csv)
    r1 = pd.read_csv(os.path.join(ROOT, "results", "annual_summary.csv"))
    r1 = r1[["year", "n_candidates_UNREVIEWED", "total_area_ha_UNREVIEWED"]]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11, 4.2))
    # count
    ax1.fill_between(years, stats["count_min"], stats["count_max"],
                     color="#9ecae1", alpha=0.6, label="within-season min-max (3 scenes)")
    ax1.plot(years, stats["count_median"], "o-", color="#08519c", label="median of 3 scenes")
    ax1.scatter(r1["year"], r1["n_candidates_UNREVIEWED"], marker="x", s=60,
                color="#d94801", zorder=5, label="single scene (first run)")
    ax1.set_title("Candidate pivot count per year\n(UNVALIDATED detector output)")
    ax1.set_xlabel("year"); ax1.set_ylabel("candidate pivots")
    ax1.legend(fontsize=7)
    # area
    ax2.fill_between(years, stats["area_min"], stats["area_max"],
                     color="#a1d99b", alpha=0.6, label="within-season min-max (3 scenes)")
    ax2.plot(years, stats["area_median"], "o-", color="#238b45", label="median of 3 scenes")
    ax2.scatter(r1["year"], r1["total_area_ha_UNREVIEWED"], marker="x", s=60,
                color="#d94801", zorder=5, label="single scene (first run)")
    ax2.set_title("Candidate pivot area per year\n(UNVALIDATED detector output)")
    ax2.set_xlabel("year"); ax2.set_ylabel("candidate area (ha)")
    ax2.legend(fontsize=7)
    fig.tight_layout()
    fig.savefig(os.path.join(ROOT, "figures", "annual_multiscene.png"), dpi=120, bbox_inches="tight")
    plt.close(fig)
    print("wrote figures/annual_multiscene.png")

    # ---- indicative water use ----
    # implied 2015 mean applied depth = volume / area
    # 5.56 BCM = 5.56e9 m3 ; 2494 km2 = 2.494e9 m2 -> depth in metres
    implied_depth_m = (LOPEZ_BCM_2015 * 1e9) / (LOPEZ_AREA_KM2_2015 * 1e6)
    rows = []
    for _, r in stats.iterrows():
        for which, area_ha in [("median", r["area_median"]),
                               ("min", r["area_min"]), ("max", r["area_max"])]:
            area_m2 = area_ha * 1e4
            vol_m3 = area_m2 * implied_depth_m
            rows.append({
                "year": int(r["year"]), "area_basis": which,
                "candidate_area_ha": round(area_ha, 1),
                "implied_mean_depth_m_2015coef": round(implied_depth_m, 3),
                "indicative_volume_Mm3": round(vol_m3 / 1e6, 1),
                "indicative_volume_BCM": round(vol_m3 / 1e9, 4),
            })
    wu = pd.DataFrame(rows)
    wu.to_csv(os.path.join(ROOT, "results", "water_use_indicative.csv"), index=False)
    print("implied 2015 mean applied depth (m):", round(implied_depth_m, 3))
    print("wrote results/water_use_indicative.csv")
    print(wu[wu["area_basis"] == "median"].to_string(index=False))


if __name__ == "__main__":
    main()
