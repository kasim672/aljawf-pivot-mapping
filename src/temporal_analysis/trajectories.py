"""Pivot trajectories 2019-2025 by centroid matching (UNVALIDATED).

Builds persistent pivot ids across years from the least-cloudy (rank-0) cached
scene of each year. Two candidate centroids in consecutive years are linked if
they lie within MATCH_DIST_M metres of each other (greedy nearest-neighbour).
Each persistent track is then classified:
  persistent  -- present in >= 70 % of years
  short_lived -- present in <= 2 years (cannot be classified; includes noise)
  new         -- first seen 2021 or later, >= 3 years seen, present in 2025
  abandoned   -- first seen 2019, >= 3 years seen, last seen 2023 or earlier
  intermittent-- everything else
End-year censoring: 2019 cannot show 'new', 2024-2025 cannot show confirmed
'abandoned'; requiring 2 years of absence/presence at the ends avoids that bias.

This is a trajectory of UNVALIDATED single-date candidates, not confirmed farm
gain/loss. Phenology and single-date scene choice dominate apparent change.

Outputs:
  results/trajectories.csv          -- per-track year presence + class
  results/trajectory_summary.csv    -- counts of each class per year
  figures/trajectories.png          -- stacked bars per year by class
  maps/trajectory_map.png           -- centroids coloured by class
"""
from __future__ import annotations

import glob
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

from src.annotation.proposals import CandidateConfig, detect
from skimage import measure

CACHE = os.path.join(ROOT, "data", "cache")
MATCH_DIST_M = 300.0   # same threshold used in the single-scene temporal analysis
YEARS = [2019, 2020, 2021, 2022, 2023, 2024, 2025]


def _rank0_paths():
    ps_path = os.path.join(ROOT, "results", "multiscene_per_scene.json")
    rank0 = {}
    if os.path.exists(ps_path):
        for r in json.load(open(ps_path)):
            if r["rank_in_year"] == 0:
                rank0[r["year"]] = r["date"]
    paths = {}
    for year in YEARS:
        date = rank0.get(year)
        cand = None
        if date:
            cand = os.path.join(CACHE, f"{year}_{date}_ndvi.npz")
        if not cand or not os.path.exists(cand):
            fs = sorted(glob.glob(os.path.join(CACHE, f"{year}_*_ndvi.npz")))
            cand = fs[0] if fs else None
        if cand:
            paths[year] = cand
    return paths


def _centroids_utm(npz_path):
    """Detect candidates on a cached scene and return Nx2 UTM centroids."""
    data = np.load(npz_path)
    ndvi = data["ndvi"]
    tr = data["transform"]  # a,b,c,d,e,f of affine (x = a*col + b*row + c)
    cfg = CandidateConfig()
    labels, cands = detect(ndvi, cfg)
    pts = []
    for c in cands:
        r, col = c["centroid_rc"]
        x = tr[0] * col + tr[1] * r + tr[2]
        y = tr[3] * col + tr[4] * r + tr[5]
        pts.append((x, y))
    return np.array(pts) if pts else np.zeros((0, 2))


def _greedy_match(a, b, dist):
    """Match points a->b within dist. Return list of (i,j) and unmatched sets."""
    if len(a) == 0 or len(b) == 0:
        return [], set(range(len(a))), set(range(len(b)))
    from scipy.spatial import cKDTree
    tree = cKDTree(b)
    d, j = tree.query(a, k=1)
    pairs = []
    used_b = set()
    order = np.argsort(d)
    for i in order:
        if d[i] <= dist and j[i] not in used_b:
            pairs.append((int(i), int(j[i])))
            used_b.add(int(j[i]))
    matched_a = {i for i, _ in pairs}
    return pairs, set(range(len(a))) - matched_a, set(range(len(b))) - used_b


def run():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import pandas as pd

    paths = _rank0_paths()
    years = [y for y in YEARS if y in paths]
    if len(years) < 2:
        print("Need cached scenes for >=2 years. Run multiscene_detect.py first.")
        return
    cents = {y: _centroids_utm(paths[y]) for y in years}
    for y in years:
        print(f"{y}: {len(cents[y])} centroids", flush=True)

    # Build tracks: each track is a dict year->index (and UTM coord).
    # Start tracks from the first year, extend greedily year-by-year.
    tracks = []  # each: {"coords": {year: (x,y)}}
    # seed with first year
    first = years[0]
    for i in range(len(cents[first])):
        tracks.append({"coords": {first: tuple(cents[first][i])}})

    # active index per track pointing at its last year's point
    for k in range(1, len(years)):
        prev_y, cur_y = years[k - 1], years[k]
        # tracks that have a point in prev_y
        active = [t for t in tracks if prev_y in t["coords"]]
        a_pts = np.array([t["coords"][prev_y] for t in active]) if active else np.zeros((0, 2))
        b_pts = cents[cur_y]
        pairs, un_a, un_b = _greedy_match(a_pts, b_pts, MATCH_DIST_M)
        for i, j in pairs:
            active[i]["coords"][cur_y] = tuple(b_pts[j])
        # unmatched current-year points -> new tracks
        for j in un_b:
            tracks.append({"coords": {cur_y: tuple(b_pts[j])}})

    # classify
    def classify(present_years):
        """Censoring-aware classes. Nothing can be 'new' in the first years or
        'abandoned' in the last years of a 7-year series, so those labels need
        >= MIN_OBS observed years plus >= 2 years of absence at the relevant end.
        Tracks seen in <= 2 years are 'short_lived' (cannot be classified)."""
        pset = set(present_years)
        n = len(pset)
        first, last = min(pset), max(pset)
        if n / len(years) >= 0.7:
            return "persistent"
        if n <= 2:
            return "short_lived"
        if first >= years[2] and last == years[-1]:
            return "new"
        if first == years[0] and last <= years[-3]:
            return "abandoned"
        return "intermittent"

    rows = []
    for tid, t in enumerate(tracks):
        py = sorted(t["coords"].keys())
        cls = classify(py)
        xs = [t["coords"][y][0] for y in py]
        ys = [t["coords"][y][1] for y in py]
        rows.append({
            "track_id": tid, "n_years_present": len(py),
            "first_year": py[0], "last_year": py[-1],
            "class": cls,
            "years_present": ";".join(str(y) for y in py),
            "mean_x": float(np.mean(xs)), "mean_y": float(np.mean(ys)),
            **{f"y{y}": int(y in t["coords"]) for y in years},
        })
    df = pd.DataFrame(rows)
    df.to_csv(os.path.join(ROOT, "results", "trajectories.csv"), index=False)
    print("tracks:", len(df), "| class counts:\n", df["class"].value_counts().to_string())

    # per-year class counts (how many of each class are present in that year)
    summ = []
    for y in years:
        present = df[df[f"y{y}"] == 1]
        row = {"year": y}
        for cls in ["persistent", "new", "abandoned", "intermittent", "short_lived"]:
            row[cls] = int((present["class"] == cls).sum())
        row["total_present"] = int(len(present))
        summ.append(row)
    summ_df = pd.DataFrame(summ)
    summ_df.to_csv(os.path.join(ROOT, "results", "trajectory_summary.csv"), index=False)
    print(summ_df.to_string(index=False))

    # figure: stacked bars per year
    classes = ["persistent", "new", "intermittent", "abandoned", "short_lived"]
    colors = {"persistent": "#1b7837", "new": "#2166ac",
              "intermittent": "#f4a582", "abandoned": "#b2182b", "short_lived": "#999999"}
    fig, ax = plt.subplots(figsize=(8, 4.5))
    bottom = np.zeros(len(years))
    for cls in classes:
        vals = summ_df[cls].values.astype(float)
        ax.bar(years, vals, bottom=bottom, label=cls, color=colors[cls])
        bottom += vals
    ax.set_xlabel("year"); ax.set_ylabel("candidate pivots present (UNVALIDATED)")
    ax.set_title(f"Pivot trajectory classes per year (centroid match <= {int(MATCH_DIST_M)} m)\n"
                 "UNVALIDATED; end years are censored (new needs first>=2021, abandoned needs last<=2023)")
    ax.legend()
    fig.tight_layout()
    fig.savefig(os.path.join(ROOT, "figures", "trajectories.png"), dpi=110, bbox_inches="tight")
    plt.close(fig)
    print("wrote figures/trajectories.png")

    # map: centroids by class
    fig, ax = plt.subplots(figsize=(7, 7))
    for cls in classes:
        sub = df[df["class"] == cls]
        ax.scatter(sub["mean_x"], sub["mean_y"], s=10, c=colors[cls], label=cls, alpha=0.7)
    ax.set_aspect("equal")
    ax.set_xlabel("UTM 37N easting (m)"); ax.set_ylabel("UTM 37N northing (m)")
    ax.set_title("Al-Jawf AOI pivot trajectory classes (mean centroid, UTM)\nUNVALIDATED")
    ax.legend()
    os.makedirs(os.path.join(ROOT, "maps"), exist_ok=True)
    fig.tight_layout()
    fig.savefig(os.path.join(ROOT, "maps", "trajectory_map.png"), dpi=110, bbox_inches="tight")
    plt.close(fig)
    print("wrote maps/trajectory_map.png")
    return df


if __name__ == "__main__":
    run()
