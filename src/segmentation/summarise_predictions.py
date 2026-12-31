"""Summarise per-year pivot counts and irrigated area from segmentation predictions.

Input: the `summary.csv` files written by `src/segmentation/infer.py`, one per
checkpoint, at `<predictions-dir>/<run>/summary.csv`. A run name ends in
`_seed<N>`; the text before it is the model name (for example
`unet_resnet34`). Each file has one row per scene with `date`, `year`,
`n_polygons` and `area_ha`.

For every model and year the script reports:
  * the median count and area over the scenes of one seed, then the mean and
    sample standard deviation (ddof = 1) of those medians across seeds;
  * the within-season range: max - min over the scenes of one seed, averaged
    over seeds, and the ratio max / min of the count;
  * the minimum and maximum over all scenes and seeds.
It also reports the change in the median count and area from the first to the
last year, per seed, as mean and standard deviation across seeds, and states
whether the absolute change exceeds the largest within-season range of any
year. The candidate-detector series (`results/annual_summary_multiscene.csv`)
is placed beside it with the same quantities.

With fewer than 2 seeds or 2 scenes per year the corresponding spread is
empty (not zero). The script reads files only and uses no GPU.

Usage:
    python -m src.segmentation.summarise_predictions --predictions-dir <dir> \
        --output results/segmentation_annual_summary.csv
"""
from __future__ import annotations

import argparse
import csv
import io
import os
import re
import statistics
import sys
from collections import defaultdict

RUN_RE = re.compile(r"^(?P<model>.+)_seed(?P<seed>\d+)$")
DEFAULT_DETECTOR = os.path.join("results", "annual_summary_multiscene.csv")
FIELDS = ["model", "year", "n_seeds", "n_scenes_per_seed",
          "count_median_mean", "count_median_sd", "count_min", "count_max",
          "count_range_mean", "count_ratio_max_min",
          "area_ha_median_mean", "area_ha_median_sd", "area_ha_min", "area_ha_max",
          "area_ha_range_mean"]


class SummaryError(ValueError):
    """Raised when the prediction files are missing or malformed."""


def parse_run_name(run: str) -> tuple[str, int]:
    match = RUN_RE.match(run)
    if not match:
        raise SummaryError(f"run folder '{run}' does not end in _seed<N>")
    return match.group("model"), int(match.group("seed"))


def read_run_summary(path: str) -> list[dict]:
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    if not rows:
        raise SummaryError(f"{path} has no rows")
    out = []
    for row in rows:
        try:
            out.append({"date": row["date"], "year": int(row["year"]),
                        "count": float(row["n_polygons"]), "area": float(row["area_ha"])})
        except (KeyError, ValueError) as err:
            raise SummaryError(f"{path}: bad row {row}: {err}") from err
    return out


def load_runs(predictions_dir: str) -> dict[str, dict[int, list[dict]]]:
    """Return {model: {seed: scene rows}}."""
    if not os.path.isdir(predictions_dir):
        raise SummaryError(f"{predictions_dir} is not a folder; run src/segmentation/infer.py first")
    runs: dict[str, dict[int, list[dict]]] = defaultdict(dict)
    for name in sorted(os.listdir(predictions_dir)):
        path = os.path.join(predictions_dir, name, "summary.csv")
        if not os.path.isfile(path):
            continue
        model, seed = parse_run_name(name)
        runs[model][seed] = read_run_summary(path)
    if not runs:
        raise SummaryError(f"no <run>/summary.csv found in {predictions_dir}")
    return dict(runs)


def _sd(values: list[float]) -> float | None:
    return statistics.stdev(values) if len(values) > 1 else None


def _mean(values: list[float]) -> float | None:
    return statistics.fmean(values) if values else None


def per_seed_year(rows: list[dict]) -> dict[int, dict]:
    """Per year of one seed: scene median, min, max of count and area."""
    by_year: dict[int, list[dict]] = defaultdict(list)
    for r in rows:
        by_year[r["year"]].append(r)
    out = {}
    for year, scenes in by_year.items():
        counts = [s["count"] for s in scenes]
        areas = [s["area"] for s in scenes]
        out[year] = {"n": len(scenes), "counts": counts, "areas": areas,
                     "count_median": statistics.median(counts), "area_median": statistics.median(areas)}
    return out


def summarise_model(model: str, seeds: dict[int, list[dict]]) -> list[dict]:
    per_seed = {seed: per_seed_year(rows) for seed, rows in seeds.items()}
    years = sorted({y for s in per_seed.values() for y in s})
    out = []
    for year in years:
        parts = [s[year] for s in per_seed.values() if year in s]
        all_counts = [c for p in parts for c in p["counts"]]
        all_areas = [a for p in parts for a in p["areas"]]
        multi = [p for p in parts if p["n"] > 1]
        c_rng = [max(p["counts"]) - min(p["counts"]) for p in multi]
        a_rng = [max(p["areas"]) - min(p["areas"]) for p in multi]
        c_med = [p["count_median"] for p in parts]
        a_med = [p["area_median"] for p in parts]
        ratio = (max(all_counts) / min(all_counts)) if multi and min(all_counts) > 0 else None
        out.append({
            "model": model, "year": year, "n_seeds": len(parts),
            "n_scenes_per_seed": min(p["n"] for p in parts),
            "count_median_mean": _mean(c_med), "count_median_sd": _sd(c_med),
            "count_min": min(all_counts), "count_max": max(all_counts),
            "count_range_mean": _mean(c_rng), "count_ratio_max_min": ratio,
            "area_ha_median_mean": _mean(a_med), "area_ha_median_sd": _sd(a_med),
            "area_ha_min": min(all_areas), "area_ha_max": max(all_areas),
            "area_ha_range_mean": _mean(a_rng),
        })
    return out


def trend(model: str, seeds: dict[int, list[dict]], rows: list[dict]) -> dict:
    """Change of the median count and area from the first to the last year."""
    per_seed = [per_seed_year(r) for r in seeds.values()]
    years = sorted({y for s in per_seed for y in s})
    if len(years) < 2:
        raise SummaryError("at least 2 years are needed for a trend")
    first, last = years[0], years[-1]
    d_count = [s[last]["count_median"] - s[first]["count_median"]
               for s in per_seed if first in s and last in s]
    d_area = [s[last]["area_median"] - s[first]["area_median"]
              for s in per_seed if first in s and last in s]
    ranges = [r["count_range_mean"] for r in rows if r["count_range_mean"] is not None]
    max_range = max(ranges) if ranges else None
    mean_change = _mean(d_count)
    exceeds = None if (max_range is None or mean_change is None) else abs(mean_change) > max_range
    return {"model": model, "first_year": first, "last_year": last, "n_seeds": len(d_count),
            "count_change_mean": mean_change, "count_change_sd": _sd(d_count),
            "area_ha_change_mean": _mean(d_area), "area_ha_change_sd": _sd(d_area),
            "max_within_season_count_range": max_range, "change_exceeds_range": exceeds}


def read_detector(path: str) -> list[dict]:
    """Candidate-detector series; the first line of the file is a comment."""
    with open(path, encoding="utf-8") as fh:
        text = "".join(line for line in fh if not line.startswith("#"))
    out = []
    for r in csv.DictReader(io.StringIO(text)):
        out.append({"year": int(r["year"]), "count_median": float(r["count_median"]),
                    "count_min": float(r["count_min"]), "count_max": float(r["count_max"]),
                    "area_median": float(r["area_ha_median"])})
    return sorted(out, key=lambda r: r["year"])


def detector_trend(series: list[dict]) -> dict:
    first, last = series[0], series[-1]
    max_range = max(r["count_max"] - r["count_min"] for r in series)
    max_ratio = max(r["count_max"] / r["count_min"] for r in series if r["count_min"] > 0)
    change = last["count_median"] - first["count_median"]
    return {"first_year": first["year"], "last_year": last["year"], "count_change": change,
            "area_ha_change": last["area_median"] - first["area_median"],
            "max_within_season_count_range": max_range, "max_count_ratio": max_ratio,
            "change_exceeds_range": abs(change) > max_range}


def _fmt(value, digits=1) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return str(value)
    return f"{value:.{digits}f}"


def write_csv(path: str, rows: list[dict]) -> None:
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=FIELDS)
        writer.writeheader()
        for r in rows:
            writer.writerow({k: (_fmt(v, 3) if k == "count_ratio_max_min" else _fmt(v, 2))
                             if isinstance(v, float) else v for k, v in r.items()})


def report(rows: list[dict], trends: list[dict], detector: list[dict] | None) -> str:
    lines = ["Segmentation model predictions: counts and area per year",
             "(mean +- sd across seeds of the per-seed scene median; range = max - min over scenes)", ""]
    for r in rows:
        sd = "" if r["count_median_sd"] is None else f" +- {r['count_median_sd']:.1f}"
        lines.append(f"{r['model']} {r['year']}: count {r['count_median_mean']:.1f}{sd}, "
                     f"min-max {r['count_min']:.0f}-{r['count_max']:.0f}, "
                     f"area {r['area_ha_median_mean']:.1f} ha, seeds {r['n_seeds']}, "
                     f"scenes per seed {r['n_scenes_per_seed']}")
    lines.append("")
    for t in trends:
        sd = "" if t["count_change_sd"] is None else f" +- {t['count_change_sd']:.1f}"
        lines.append(f"{t['model']} change {t['first_year']} to {t['last_year']}: "
                     f"count {t['count_change_mean']:+.1f}{sd}, area {t['area_ha_change_mean']:+.1f} ha; "
                     f"largest within-season count range {_fmt(t['max_within_season_count_range'])}; "
                     f"change exceeds range: {t['change_exceeds_range']}")
    if detector:
        d = detector_trend(detector)
        lines += ["", f"NDVI candidate detector change {d['first_year']} to {d['last_year']}: "
                      f"count {d['count_change']:+.1f}, area {d['area_ha_change']:+.1f} ha; "
                      f"largest within-season count range {d['max_within_season_count_range']:.0f}, "
                      f"largest count ratio {d['max_count_ratio']:.2f}; "
                      f"change exceeds range: {d['change_exceeds_range']}"]
    return "\n".join(lines)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--predictions-dir", required=True,
                    help="folder with <run>/summary.csv written by infer.py")
    ap.add_argument("--detector-csv", default=DEFAULT_DETECTOR,
                    help="candidate-detector series to compare with (skipped if missing)")
    ap.add_argument("--output", default=None, help="write the per-model, per-year table as CSV")
    a = ap.parse_args(argv)
    try:
        runs = load_runs(a.predictions_dir)
        rows, trends = [], []
        for model, seeds in sorted(runs.items()):
            model_rows = summarise_model(model, seeds)
            rows += model_rows
            trends.append(trend(model, seeds, model_rows))
    except SummaryError as err:
        print(f"refused: {err}", file=sys.stderr)
        return 2
    detector = read_detector(a.detector_csv) if os.path.isfile(a.detector_csv) else None
    if detector is None:
        print(f"note: {a.detector_csv} not found; no detector comparison", file=sys.stderr)
    print(report(rows, trends, detector))
    if a.output:
        write_csv(a.output, rows)
        print(f"wrote {a.output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
