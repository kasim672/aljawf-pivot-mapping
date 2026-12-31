"""Tests for src/segmentation/build_chips.py on a synthetic scene and label file."""
import json
import os
import sys

import numpy as np
import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

rasterio = pytest.importorskip("rasterio")
gpd = pytest.importorskip("geopandas")
from rasterio.transform import from_origin  # noqa: E402
from shapely.geometry import Point  # noqa: E402

from src.annotation.split import SplitConfig  # noqa: E402
from src.segmentation import build_chips as bc  # noqa: E402

H, W, RES = 400, 400, 10.0
ORIGIN = (500000.0, 3300000.0 + H * RES)
CRS = "EPSG:32637"
CFG = SplitConfig(n_blocks_x=2, n_blocks_y=2, buffer_m=100.0, seed=0)


def _scene(path):
    rng = np.random.default_rng(0)
    data = rng.integers(100, 3000, size=(7, H, W)).astype("uint16")
    data[6] = 4
    with rasterio.open(path, "w", driver="GTiff", height=H, width=W, count=7, dtype="uint16",
                       crs=CRS, transform=from_origin(ORIGIN[0], ORIGIN[1], RES, RES)) as dst:
        dst.write(data)
        for i, n in enumerate(bc.BAND_ORDER + ("SCL",), 1):
            dst.set_band_description(i, n)


def _gpkg(path, statuses, unknown_idx=None):
    # one pivot of 40 px radius at the centre of each 200 x 200 px block
    pts = [(500000 + 1000, 3300000 + 3000), (500000 + 3000, 3300000 + 3000),
           (500000 + 1000, 3300000 + 1000), (500000 + 3000, 3300000 + 1000)]
    geoms = [Point(x, y).buffer(300) for x, y in pts]
    gdf = gpd.GeoDataFrame({
        "farm_id": [f"F{i}" for i in range(4)],
        "status": ["active"] * 4,
        "review_status": statuses,
    }, geometry=geoms, crs=CRS)
    if unknown_idx is not None:
        gdf.loc[unknown_idx, "status"] = "unknown"
    gdf.to_file(path, driver="GPKG", layer="candidate_farms")


@pytest.fixture()
def files(tmp_path):
    scene = str(tmp_path / "s2_test.tif")
    _scene(scene)
    return scene, tmp_path


def test_refuses_proposed(files):
    scene, tmp = files
    gp = str(tmp / "l.gpkg")
    _gpkg(gp, ["accepted", "accepted", "proposed", "rejected"])
    with pytest.raises(bc.ReviewError, match="proposed"):
        bc.build(gp, scene, str(tmp / "out"), cfg=CFG)
    assert bc.main(["--gpkg", gp, "--scene", scene, "--out", str(tmp / "out")]) == 2
    assert not (tmp / "out").exists()


def test_refuses_unknown_status_value(files):
    scene, tmp = files
    gp = str(tmp / "l.gpkg")
    _gpkg(gp, ["accepted", "accepted", "ok", "rejected"])
    with pytest.raises(bc.ReviewError, match="unknown review_status"):
        bc.build(gp, scene, str(tmp / "out"), cfg=CFG)


def test_requires_a_positive(files):
    scene, tmp = files
    gp = str(tmp / "l.gpkg")
    _gpkg(gp, ["rejected"] * 4)
    with pytest.raises(bc.ReviewError, match="no polygons"):
        bc.build(gp, scene, str(tmp / "out"), cfg=CFG)


def test_builds_reviewed_chips(files):
    scene, tmp = files
    gp = str(tmp / "l.gpkg")
    _gpkg(gp, ["accepted", "edited", "accepted", "rejected"])
    out = str(tmp / "out")
    m = bc.build(gp, scene, out, cfg=CFG)
    assert m["n_farms_used"] == 3 and not m["unreviewed_smoke_test"]
    assert not os.path.exists(os.path.join(out, bc.SMOKE_MARKER))
    blocks = {}
    for c in m["chips"]:
        d = np.load(os.path.join(out, c["split"], c["name"] + ".npz"))
        assert d["image"].shape == (6, 256, 256) and d["image"].dtype == np.uint16
        assert d["scl"].shape == d["mask"].shape == (256, 256)
        assert set(np.unique(d["mask"])) <= {0, 1, bc.IGNORE}
        blocks.setdefault(c["block"], set()).add(c["split"])
    assert all(len(v) == 1 for v in blocks.values())  # one split per block
    # the rejected farm is not a positive: its block has no chip
    assert len(m["chips"]) <= 3
    assert json.load(open(os.path.join(out, "manifest.json")))["chip_size"] == 256


def test_no_label_pixels_outside_block_interior(files):
    scene, tmp = files
    gp = str(tmp / "l.gpkg")
    _gpkg(gp, ["accepted"] * 4)
    m = bc.build(gp, scene, str(tmp / "out"), cfg=CFG)
    buffer_px = 10
    for c in m["chips"]:
        d = np.load(os.path.join(tmp, "out", c["split"], c["name"] + ".npz"))
        box = bc.block_pixel_edges((0, 0, W * RES, H * RES), (H, W), CFG, c["block"])
        inside = bc.interior_mask(box, c["row"], c["col"], buffer_px)
        assert (d["mask"][~inside] == bc.IGNORE).all()
        assert (d["mask"][inside] != bc.IGNORE).all()
        assert (d["mask"] == 1).sum() > 0


def test_unknown_status_becomes_ignore(files):
    scene, tmp = files
    gp = str(tmp / "l.gpkg")
    _gpkg(gp, ["accepted"] * 4, unknown_idx=0)
    m = bc.build(gp, scene, str(tmp / "out"), cfg=CFG)
    pos = {c["farm_ids"][0]: c["positive_px"] for c in m["chips"] if c["farm_ids"]}
    assert pos["F0"] == 0 and pos["F1"] > 0


def test_smoke_flag_requires_tmp_output(files):
    scene, tmp = files
    gp = str(tmp / "l.gpkg")
    _gpkg(gp, ["proposed"] * 4)
    with pytest.raises(bc.ReviewError, match="below /tmp"):
        bc.build(gp, scene, "/home/not_tmp_output", allow_unreviewed=True, cfg=CFG)
    assert bc.main(["--gpkg", gp, "--scene", scene, "--out", "data/chips_x",
                    "--allow-unreviewed-for-smoke-test"]) == 2


def test_smoke_flag_writes_marker_under_tmp(files):
    scene, tmp = files
    gp = str(tmp / "l.gpkg")
    _gpkg(gp, ["proposed"] * 4)
    out = "/tmp/_e2_chips_unit_test"
    try:
        m = bc.build(gp, scene, out, allow_unreviewed=True, cfg=CFG)
        assert m["unreviewed_smoke_test"] and os.path.exists(os.path.join(out, bc.SMOKE_MARKER))
        assert m["n_farms_used"] == 4
    finally:
        import shutil
        shutil.rmtree(out, ignore_errors=True)
    assert not os.path.exists(out)


def test_crop_padded_and_window():
    a = np.arange(36, dtype="uint8").reshape(6, 6)
    out = bc.crop_padded(a, -2, -2, size=4, fill=255)
    assert (out[:2] == 255).all() and (out[:, :2] == 255).all() and out[2, 2] == 0
    assert bc.chip_window((0, 200, 0, 200), (400, 400), size=256) == (-28, -28)


def test_refusal_message_explains_the_review(files, capsys):
    scene, tmp = files
    gp = str(tmp / "l.gpkg")
    _gpkg(gp, ["proposed"] * 4)
    assert bc.main(["--gpkg", gp, "--scene", scene, "--out", str(tmp / "out")]) == 2
    err = capsys.readouterr().err
    assert "review is not finished" in err and "annotation_guidelines.md" in err
    assert "4 of 4" in err


def test_missing_files_give_clear_refusal(files, capsys):
    scene, tmp = files
    assert bc.main(["--gpkg", str(tmp / "none.gpkg"), "--scene", scene]) == 2
    assert "review GeoPackage not found" in capsys.readouterr().err
