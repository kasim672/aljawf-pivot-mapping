"""Threshold sensitivity on the cached scenes.

Reruns the detector on the already-downloaded cached NDVI scenes
(data/cache/*.npz from multiscene_detect.py) with the NDVI threshold varied by
-0.05 / +0.05 and circularity by -0.1 / +0.1 around the chosen defaults
(0.30, 0.55). No network. Reports how much of the year-to-year trend could be
explained by method choice rather than real land-use change.

Outputs:
  results/sensitivity.csv
  figures/sensitivity.png
"""
from __future__ import annotations

import glob
import os
import sys
import warnings

import numpy as np

warnings.filterwarnings("ignore")
os.environ.setdefault("OMP_NUM_THREADS", "2")

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, ROOT)

from src.annotation.proposals import CandidateConfig, detect

CACHE = os.path.join(ROOT, "data", "cache")

# Variations around the chosen defaults (ndvi=0.30, circularity=0.55).
NDVI_VALUES = [0.25, 0.30, 0.35]            # -0.05 / chosen / +0.05
CIRC_VALUES = [0.45, 0.55, 0.65]            # -0.10 / chosen / +0.10


def _load_cache():
    """Return {year: {date: ndvi}} from cached npz, least-cloudy scene per year."""
    files = sorted(glob.glob(os.path.join(CACHE, "*_ndvi.npz")))
    by_year = {}
    for f in files:
        base = os.path.basename(f).replace("_ndvi.npz", "")
        year, date = base.split("_", 1)
        by_year.setdefault(int(year), {})[date] = f
    return by_year


def run():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import pandas as pd

    by_year = _load_cache()
    if not by_year:
        print("No cached scenes found in data/cache/. Run multiscene_detect.py first.")
        return

    rows = []
    # Use the per-year MEDIAN scene set is overkill here; to keep it bounded and
    # comparable, use the least-cloudy (rank 0) scene per year = first date key
    # after sorting by date is not cloud order, so load per_scene json for order.
    import json
    ps_path = os.path.join(ROOT, "results", "multiscene_per_scene.json")
    rank0 = {}
    if os.path.exists(ps_path):
        for r in json.load(open(ps_path)):
            if r["rank_in_year"] == 0:
                rank0[r["year"]] = r["date"]

    for year in sorted(by_year):
        date = rank0.get(year) or sorted(by_year[year])[0]
        npz_path = by_year[year].get(date) or next(iter(by_year[year].values()))
        ndvi = np.load(npz_path)["ndvi"]
        for nd in NDVI_VALUES:
            for cc in CIRC_VALUES:
                cfg = CandidateConfig(ndvi_threshold=nd, min_circularity=cc)
                _, cands = detect(ndvi, cfg)
                area = float(sum(c["area_ha"] for c in cands))
                rows.append({
                    "year": year, "scene_date": date,
                    "ndvi_threshold": nd, "min_circularity": cc,
                    "n_candidates": len(cands), "area_ha": round(area, 1),
                    "is_default": (nd == 0.30 and cc == 0.55),
                })
                print(f"{year} {date} ndvi={nd} circ={cc} -> {len(cands)} cand, {area:.1f} ha",
                      flush=True)
        del ndvi

    df = pd.DataFrame(rows)
    out_csv = os.path.join(ROOT, "results", "sensitivity.csv")
    df.to_csv(out_csv, index=False)
    print("wrote", out_csv)

    # How much of the trend could be method choice?
    # Range of candidate count per year across all 9 settings vs the
    # year-to-year change at the default setting.
    default = df[df["is_default"]].set_index("year")
    span = df.groupby("year").agg(
        count_lo=("n_candidates", "min"), count_hi=("n_candidates", "max"),
        area_lo=("area_ha", "min"), area_hi=("area_ha", "max"),
    )
    years = sorted(default.index)
    if len(years) >= 2:
        def_change = default.loc[years[-1], "n_candidates"] - default.loc[years[0], "n_candidates"]
        max_within_span = int((span["count_hi"] - span["count_lo"]).max())
        with open(os.path.join(ROOT, "results", "sensitivity_note.txt"), "w") as fh:
            fh.write(
                f"Default-setting candidate-count change {years[0]}->{years[-1]}: "
                f"{def_change:+d}.\n"
                f"Largest within-year spread from threshold choice (count_hi-count_lo "
                f"over the 3x3 grid): {max_within_span}.\n"
                "Interpretation: if the within-year spread from threshold choice is a "
                "large fraction of the year-to-year change, the trend is not separable "
                "from method choice at a single NDVI/circularity setting. UNVALIDATED.\n"
            )
        print(f"default change {def_change:+d}; max within-year threshold spread {max_within_span}")

    # figure: candidate count vs year, one line per (ndvi,circ) setting
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11, 4))
    for (nd, cc), g in df.groupby(["ndvi_threshold", "min_circularity"]):
        g = g.sort_values("year")
        style = "-" if (nd == 0.30 and cc == 0.55) else "--"
        lw = 2.5 if (nd == 0.30 and cc == 0.55) else 1.0
        lbl = f"ndvi{nd}/circ{cc}" + (" (default)" if style == "-" else "")
        ax1.plot(g["year"], g["n_candidates"], style, lw=lw, label=lbl, alpha=0.8)
        ax2.plot(g["year"], g["area_ha"], style, lw=lw, alpha=0.8)
    ax1.set_title("Candidate count vs year\n(each line = one threshold setting)")
    ax1.set_xlabel("year"); ax1.set_ylabel("candidate pivots (UNVALIDATED)")
    ax2.set_title("Candidate area vs year")
    ax2.set_xlabel("year"); ax2.set_ylabel("candidate area (ha, UNVALIDATED)")
    ax1.legend(fontsize=6, ncol=2)
    fig.tight_layout()
    fig.savefig(os.path.join(ROOT, "figures", "sensitivity.png"), dpi=110, bbox_inches="tight")
    plt.close(fig)
    print("wrote figures/sensitivity.png")
    return df


if __name__ == "__main__":
    run()
