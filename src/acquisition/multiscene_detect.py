"""Multi-scene within-season detection for ALL years 2019-2025.

For every year it runs the classical detector on the 3 least-cloudy scenes
between 1 Feb and 30 Apr (the Feb-May seasonal green window from
docs/literature_review.md, Sect. 4.2 / Fig. 9 of Lopez Valencia et al. 2020).
This gives a within-season spread (median and min-max of candidate count and
area) instead of a single-date point.

Memory discipline (3 GB-free, no-swap host):
  * one scene at a time; only B04, B08, SCL loaded (plus B02/B03 ONCE per year
    for a quicklook);
  * per-scene baseline offset handled with needs_offset();
  * each scene's NDVI array cached to data/cache/ (gitignored) so the
    threshold-sensitivity and trajectory steps reuse them without re-download.

Outputs:
  results/annual_summary_multiscene.csv  -- per-year stats + per-scene rows
  results/multiscene_per_scene.json      -- full per-scene detail
  maps/quicklook_<year>.png              -- least-cloudy season scene RGB
  data/cache/<year>_<date>_ndvi.npz      -- ndvi + transform + crs (gitignored)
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

YEARS = [2019, 2020, 2021, 2022, 2023, 2024, 2025]
WINDOW_MONTHS = ("02", "03", "04")  # 1 Feb - 30 Apr
N_SCENES = 3
N_SPARE = 3          # extra candidates tried if a scene fails the coverage rule
MIN_VALID = 0.95     # EXCLUSION RULE: scene needs >= 95 % valid (data present, not cloud/shadow)
CACHE = os.path.join(ROOT, "data", "cache")


def acquisition_key(item_id: str) -> str:
    """Acquisition identity: mission, level, sensing time, orbit and tile (drops the
    trailing processing timestamp, which differs between reprocessings)."""
    return "_".join(item_id.split("_")[:5])


def dedupe_by_acquisition(items):
    """Keep one item per acquisition: the newest processing (latest id suffix).

    The same sensing can be listed twice under two processing baselines
    (e.g. 2022-03-28 as 04.00 and 05.10). Counting both inflates n_scenes.
    """
    best = {}
    for it in items:
        k = acquisition_key(it.id)
        if k not in best or it.id.split("_")[-1] > best[k].id.split("_")[-1]:
            best[k] = it
    return list(best.values())


def _season_scenes(cat, bbox, year):
    items = dedupe_by_acquisition(search_year(cat, bbox, year))
    win = [it for it in items if it.properties.get("datetime", "")[5:7] in WINDOW_MONTHS]
    win.sort(key=lambda it: it.properties.get("eo:cloud_cover") or 999)
    return win[:N_SCENES + N_SPARE]


def _load_ndvi(item, bbox, with_rgb=False):
    """Load one scene -> (ndvi, valid, transform, crs, rgb, off). One scene only."""
    import odc.stac

    bands = ["B04", "B08", "SCL"] + (["B02", "B03"] if with_rgb else [])
    ds = odc.stac.load([item], bands=bands, bbox=bbox, resolution=10,
                       chunks={"x": 1024, "y": 1024}, groupby="solar_day")
    arr = ds.isel(time=0).compute()
    off = needs_offset(item.properties.get("s2:processing_baseline"))

    def band(n):
        b = arr[n].values.astype("float32")
        if off and n != "SCL":
            b = np.clip(b - 1000, 0, None)
        return b

    b4, b8, scl = band("B04"), band("B08"), arr["SCL"].values
    ndvi = (b8 - b4) / (b8 + b4 + 1e-6)
    # no-data (SCL 0 or NaN reflectance) counts as INVALID. First version
    # counted it as valid, which hid a 41 %-empty partial swath on 2025-03-19.
    valid = ~np.isin(scl, [0, 3, 8, 9, 10]) & np.isfinite(b4) & np.isfinite(b8)
    ndvi_masked = np.where(valid, ndvi, 0.0).astype("float32")
    transform = ds.odc.geobox.affine
    crs = ds.odc.geobox.crs
    rgb = None
    if with_rgb:
        rgb = np.dstack([band("B04"), band("B03"), band("B02")]) / 3000.0
        rgb = np.clip(rgb, 0, 1)
    del ds, arr
    return ndvi_masked, valid, transform, crs, rgb, bool(off)


def run(years=None):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    os.makedirs(CACHE, exist_ok=True)
    os.makedirs(os.path.join(ROOT, "results"), exist_ok=True)
    os.makedirs(os.path.join(ROOT, "maps"), exist_ok=True)

    bbox, _ = load_aoi_bbox()
    cat = get_catalog()
    cfg = CandidateConfig()

    per_scene = []
    all_excluded = []
    only = set(years) if years else None
    ps_path = os.path.join(ROOT, "results", "multiscene_per_scene.json")
    if only and os.path.exists(ps_path):
        per_scene = [r for r in json.load(open(ps_path)) if r["year"] not in only]
    for year in YEARS:
        if only and year not in only:
            continue
        scenes = _season_scenes(cat, bbox, year)
        print(f"=== {year}: {len(scenes)} season scenes ===", flush=True)
        excluded = []
        i = -1
        for it in scenes:
            if i + 1 >= N_SCENES:
                break
            date = it.properties.get("datetime", "")[:10]
            cloud = it.properties.get("eo:cloud_cover")
            baseline = it.properties.get("s2:processing_baseline")
            with_rgb = (i + 1 == 0)  # one quicklook per year = first accepted scene
            ndvi, valid, transform, crs, rgb, off = _load_ndvi(it, bbox, with_rgb)
            valid_frac = float(valid.mean())
            if valid_frac < MIN_VALID:
                print(f"  EXCLUDED {date} {it.id}: valid fraction {valid_frac:.3f} < {MIN_VALID}", flush=True)
                excluded.append({"year": year, "date": date, "scene_id": it.id,
                                 "valid_fraction": round(valid_frac, 4), "reason": "valid fraction below MIN_VALID (partial swath/no-data)"})
                continue
            i += 1
            labels, cands = detect(ndvi, cfg)
            area_ha = float(sum(c["area_ha"] for c in cands))
            valid_frac = float(valid.mean())
            print(f"  {date} cloud={cloud} base={baseline} off={off} "
                  f"valid={valid_frac:.3f} -> {len(cands)} cand, {area_ha:.1f} ha", flush=True)

            np.savez_compressed(
                os.path.join(CACHE, f"{year}_{date}_ndvi.npz"),
                ndvi=ndvi.astype("float32"),
                transform=np.array(transform).reshape(-1)[:6],
                crs=str(crs),
            )

            per_scene.append({
                "year": year, "date": date, "scene_id": it.id,
                "cloud_cover": cloud, "processing_baseline": baseline,
                "offset_applied": off, "valid_fraction": round(valid_frac, 4),
                "n_candidates": len(cands),
                "area_ha": round(area_ha, 1),
                "rank_in_year": i,
            })

            if with_rgb and rgb is not None:
                fig, ax = plt.subplots(figsize=(6, 6))
                ax.imshow(rgb)
                ax.set_title(f"Al-Jawf AOI {year} least-cloudy season scene (RGB)\n{date} {it.id}")
                ax.axis("off")
                fig.savefig(os.path.join(ROOT, "maps", f"quicklook_{year}.png"),
                            dpi=85, bbox_inches="tight")
                plt.close(fig)
            del ndvi, valid, labels, cands, rgb
        all_excluded.extend(excluded)

    json.dump(per_scene, open(os.path.join(ROOT, "results", "multiscene_per_scene.json"), "w"),
              indent=2)
    ex_path = os.path.join(ROOT, "results", "multiscene_excluded.json")
    prev_ex = [r for r in json.load(open(ex_path)) if only and r["year"] not in only] if (only and os.path.exists(ex_path)) else []
    json.dump(prev_ex + all_excluded, open(ex_path, "w"), indent=2)

    import pandas as pd
    df = pd.DataFrame(per_scene)
    stats_rows = []
    for year, g in df.groupby("year"):
        cnt = g["n_candidates"].values
        area = g["area_ha"].values
        stats_rows.append({
            "year": int(year),
            "n_scenes": len(g),
            "count_median": float(np.median(cnt)),
            "count_min": int(cnt.min()), "count_max": int(cnt.max()),
            "area_ha_median": float(np.median(area)),
            "area_ha_min": float(area.min()), "area_ha_max": float(area.max()),
            "scene_dates": ";".join(g.sort_values("rank_in_year")["date"].tolist()),
        })
    stats = pd.DataFrame(stats_rows).sort_values("year")

    out_csv = os.path.join(ROOT, "results", "annual_summary_multiscene.csv")
    with open(out_csv, "w") as fh:
        fh.write("# PER-YEAR STATS (median and min-max over 3 least-cloudy Feb-Apr scenes; UNVALIDATED)\n")
        stats.to_csv(fh, index=False)
        fh.write("\n# PER-SCENE VALUES\n")
        df.sort_values(["year", "rank_in_year"]).to_csv(fh, index=False)
    print("wrote", out_csv)
    print(stats.to_string(index=False))
    return df, stats


def main(argv=None) -> None:
    import argparse

    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("years", type=int, nargs="*", help="years to process (default: 2019-2025)")
    args = ap.parse_args(argv)
    run(args.years or None)


if __name__ == "__main__":
    main()
