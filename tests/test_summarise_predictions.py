"""Tests of the prediction summary with synthetic infer.py outputs."""
import csv
import math
import os
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

from src.segmentation import summarise_predictions as sp  # noqa: E402


def _write_run(root, run, table):
    """table: {year: [(count, area), ...]}"""
    d = Path(root) / run
    d.mkdir(parents=True)
    with open(d / "summary.csv", "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["date", "year", "n_polygons", "area_ha", "nodata_fraction", "cloud_fraction"])
        for year, scenes in table.items():
            for i, (n, a) in enumerate(scenes):
                w.writerow([f"{year}-0{i + 2}-15", year, n, a, 0, 0])


@pytest.fixture()
def preds(tmp_path):
    _write_run(tmp_path, "unet_resnet34_seed0", {2019: [(100, 1000), (110, 1100), (120, 1200)],
                                                   2025: [(80, 800), (90, 900), (100, 1000)]})
    _write_run(tmp_path, "unet_resnet34_seed1", {2019: [(110, 1100), (120, 1200), (130, 1300)],
                                                   2025: [(90, 900), (100, 1000), (110, 1100)]})
    return tmp_path


def test_run_name_parsing():
    assert sp.parse_run_name("unet_resnet34_seed2") == ("unet_resnet34", 2)
    with pytest.raises(sp.SummaryError):
        sp.parse_run_name("unet")


def test_seed_and_scene_statistics(preds):
    runs = sp.load_runs(str(preds))
    rows = {r["year"]: r for r in sp.summarise_model("unet_resnet34", runs["unet_resnet34"])}
    r = rows[2019]
    assert r["n_seeds"] == 2 and r["n_scenes_per_seed"] == 3
    assert r["count_median_mean"] == 115.0                 # medians 110 and 120
    assert math.isclose(r["count_median_sd"], math.sqrt(50.0))
    assert (r["count_min"], r["count_max"]) == (100, 130)
    assert r["count_range_mean"] == 20.0
    assert math.isclose(r["count_ratio_max_min"], 1.3)
    assert r["area_ha_median_mean"] == 1150.0


def test_trend_and_range_comparison(preds):
    runs = sp.load_runs(str(preds))
    rows = sp.summarise_model("unet_resnet34", runs["unet_resnet34"])
    t = sp.trend("unet_resnet34", runs["unet_resnet34"], rows)
    assert (t["first_year"], t["last_year"], t["n_seeds"]) == (2019, 2025, 2)
    assert t["count_change_mean"] == -20.0 and t["count_change_sd"] == 0.0
    assert t["max_within_season_count_range"] == 20.0
    assert t["change_exceeds_range"] is False               # |-20| is not above 20


def test_single_seed_and_scene_have_no_spread(tmp_path):
    _write_run(tmp_path, "m_seed0", {2019: [(10, 5.0)], 2020: [(12, 6.0)]})
    runs = sp.load_runs(str(tmp_path))
    rows = sp.summarise_model("m", runs["m"])
    assert rows[0]["count_median_sd"] is None and rows[0]["count_range_mean"] is None
    assert rows[0]["count_ratio_max_min"] is None
    assert sp.trend("m", runs["m"], rows)["change_exceeds_range"] is None


def test_detector_series_and_cli(preds, tmp_path, capsys):
    det = tmp_path / "det.csv"
    det.write_text("# comment line\nyear,n_scenes,count_median,count_min,count_max,"
                   "area_ha_median,area_ha_min,area_ha_max,scene_dates\n"
                   "2019,3,202.0,162,311,3460.4,3143.8,4087.2,a\n"
                   "2025,3,143.0,130,144,2475.7,2277.6,2532.3,b\n")
    series = sp.read_detector(str(det))
    d = sp.detector_trend(series)
    assert d["count_change"] == -59.0 and d["max_within_season_count_range"] == 149
    assert math.isclose(d["max_count_ratio"], 311 / 162) and d["change_exceeds_range"] is False
    out = tmp_path / "out" / "summary.csv"
    assert sp.main(["--predictions-dir", str(preds), "--detector-csv", str(det),
                    "--output", str(out)]) == 0
    text = capsys.readouterr().out
    assert "NDVI candidate detector change 2019 to 2025" in text
    with open(out) as fh:
        assert len(list(csv.DictReader(fh))) == 2


def test_missing_inputs_give_clear_refusal(tmp_path, capsys):
    assert sp.main(["--predictions-dir", str(tmp_path / "none")]) == 2
    assert "run src/segmentation/infer.py first" in capsys.readouterr().err
    (tmp_path / "empty").mkdir()
    assert sp.main(["--predictions-dir", str(tmp_path / "empty")]) == 2
