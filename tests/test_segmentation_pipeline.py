"""Training, evaluation and inference on synthetic chips (2-step smoke runs).

The synthetic circles are not real data; no number from these tests is a result.
"""
import json
import os
import sys

import numpy as np
import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from src.segmentation import data as D  # noqa: E402
from src.segmentation.evaluate import remove_small, score  # noqa: E402
from src.segmentation.synthetic import make_sample  # noqa: E402


def _write_chips(root, n_per_split=2):
    for k, split in enumerate(("train", "val", "test")):
        os.makedirs(os.path.join(root, split), exist_ok=True)
        for i in range(n_per_split):
            img, mask = make_sample(size=256, n_circles=4, seed=10 * k + i)
            mask = mask.copy()
            mask[:20] = D.IGNORE
            mask[:, :20] = D.IGNORE
            np.savez_compressed(os.path.join(root, split, f"chip{i}.npz"),
                                image=(img * 3000).astype("uint16"),
                                scl=np.full((256, 256), 4, "uint8"), mask=mask)
    return str(root)


@pytest.fixture()
def chips_dir(tmp_path):
    return _write_chips(tmp_path / "chips")


def test_load_stats_and_batch(chips_dir):
    chips = D.load_chips(chips_dir, "train")
    assert len(chips) == 2 and chips[0].image.shape == (6, 256, 256)
    mean, std = D.band_stats(chips)
    assert mean.shape == (6,) and (std > 0).all()
    x, y = D.sample_batch(chips, np.random.default_rng(0), 3, 64, mean, std)
    assert x.shape == (3, 6, 64, 64) and y.shape == (3, 64, 64)
    assert set(np.unique(y)) <= {0, 1, D.IGNORE}
    assert D.auto_pos_weight(chips) >= 1.0


def test_load_missing_split_raises(tmp_path):
    with pytest.raises(FileNotFoundError):
        D.load_chips(str(tmp_path), "train")


def test_batch_is_reproducible(chips_dir):
    chips = D.load_chips(chips_dir, "train")
    mean, std = D.band_stats(chips)
    a = D.sample_batch(chips, np.random.default_rng(3), 2, 64, mean, std)
    b = D.sample_batch(chips, np.random.default_rng(3), 2, 64, mean, std)
    assert np.array_equal(a[0], b[0]) and np.array_equal(a[1], b[1])


def test_score_perfect_and_ignore():
    mask = np.zeros((1, 100, 100), "uint8")
    mask[0, 20:60, 20:60] = 1
    res = score(mask.astype(float), mask)
    assert res["pixel"]["iou"] == pytest.approx(1.0, abs=1e-4)
    assert res["farm"]["precision"] == 1.0 and res["farm"]["recall"] == 1.0
    # a false positive inside an ignore region is not counted
    pred = mask.astype(float).copy()
    pred[0, 80:95, 80:95] = 1
    masked = mask.copy()
    masked[0, 75:, 75:] = D.IGNORE
    res2 = score(pred, masked)
    assert res2["pixel"]["fp"] == 0 and res2["farm"]["n_pred"] == 1


def test_score_counts_farm_errors():
    mask = np.zeros((1, 120, 120), "uint8")
    mask[0, 10:40, 10:40] = 1
    mask[0, 70:100, 70:100] = 1
    pred = np.zeros((1, 120, 120))
    pred[0, 10:40, 10:40] = 1      # match
    pred[0, 50:62, 5:17] = 1       # false positive, 144 px
    res = score(pred, mask)
    assert (res["farm"]["tp"], res["farm"]["n_pred"], res["farm"]["n_true"]) == (1, 2, 2)
    assert res["farm"]["precision"] == 0.5 and res["farm"]["recall"] == 0.5


def test_remove_small():
    m = np.zeros((20, 20), "uint8")
    m[1:3, 1:3] = 1
    m[8:18, 8:18] = 1
    out = remove_small(m, 10)
    assert out[1:3, 1:3].sum() == 0 and out[8:18, 8:18].sum() == 100


def test_masked_bce_ignores_255():
    torch = pytest.importorskip("torch")
    from src.segmentation.train import masked_bce

    logit = torch.zeros(1, 1, 4, 4)
    target = torch.zeros(1, 4, 4, dtype=torch.uint8)
    target[0, :2] = D.IGNORE
    base = masked_bce(logit, target)
    logit[0, 0, :2] = 50.0  # huge logit only on ignored pixels
    assert masked_bce(logit, target).item() == pytest.approx(base.item())
    assert base.item() == pytest.approx(0.6931, abs=1e-3)


@pytest.mark.parametrize("model,variant", [("unet", None), ("segformer", "b0")])
def test_two_step_smoke_train_and_test_once(chips_dir, tmp_path, model, variant):
    pytest.importorskip("torch")
    pytest.importorskip("segmentation_models_pytorch" if model == "unet" else "transformers")
    from src.segmentation import train as T

    argv = ["--model", model, "--data-dir", chips_dir, "--steps", "2", "--batch-size", "2",
            "--crop", "64", "--val-every", "1", "--device", "cpu", "--seed", "1",
            "--checkpoint-dir", str(tmp_path / "ckpt"), "--output-dir", str(tmp_path / "runs"),
            "--pos-weight", "auto"] + (["--variant", variant] if variant else [])
    summary = T.train(T.parse_args(argv))
    run = summary["run"]
    assert os.path.isfile(tmp_path / "ckpt" / run / "best.pt")
    for name in ("config.json", "log.jsonl", "val_metrics.json", "test_metrics.json", "summary.json"):
        assert os.path.isfile(tmp_path / "runs" / run / name), name
    log = [json.loads(line) for line in open(tmp_path / "runs" / run / "log.jsonl")]
    assert len(log) == 2 and all(np.isfinite(r["loss"]) for r in log)
    # best step is chosen from validation IoU only
    best = max(log, key=lambda r: r["val_iou"])
    assert summary["best_step"] == best["step"]
    # the test split is evaluated once
    from src.segmentation.evaluate import evaluate_split
    args = (str(tmp_path / "ckpt" / run / "best.pt"), "test", chips_dir, str(tmp_path / "runs" / run))
    with pytest.raises(FileExistsError):
        evaluate_split(*args, device="cpu")
    assert evaluate_split(*args, device="cpu", allow_retest=True)["retest"] is True


def test_train_cli_flags():
    import subprocess

    r = subprocess.run([sys.executable, "-m", "src.segmentation.train", "--help"],
                       capture_output=True, text=True)
    for flag in ("--checkpoint-dir", "--output-dir", "--pos-weight", "--model"):
        assert flag in r.stdout


def test_tile_starts_cover():
    from src.segmentation.infer import tile_starts

    for n in (256, 300, 1000, 1011):
        s = tile_starts(n, 256, 192)
        assert s[0] == 0 and s[-1] + 256 >= min(n, 256) and s[-1] == max(n - 256, 0)
        assert all(b - a <= 192 for a, b in zip(s, s[1:]))


def test_inference_writes_mask_and_polygons(tmp_path):
    pytest.importorskip("torch")
    pytest.importorskip("segmentation_models_pytorch")
    rasterio = pytest.importorskip("rasterio")
    pytest.importorskip("geopandas")
    from rasterio.transform import from_origin

    from src.segmentation import infer
    from src.segmentation.runtime import build_model, save_checkpoint

    scenes = tmp_path / "scenes"
    scenes.mkdir()
    img, _ = make_sample(size=300, n_circles=3, seed=2)
    data = np.concatenate([(img * 3000).astype("uint16"), np.full((1, 300, 300), 4, "uint16")])
    data[6, :10] = 0
    with rasterio.open(scenes / "s2_2023-02-28.tif", "w", driver="GTiff", height=300, width=300,
                       count=7, dtype="uint16", crs="EPSG:32637",
                       transform=from_origin(500000, 3300000, 10, 10)) as dst:
        dst.write(data)
    model = build_model("unet")
    ckpt = tmp_path / "ckpt" / "unet_resnet34_seed0" / "best.pt"
    save_checkpoint(str(ckpt), model, "unet", "resnet34", np.full(6, 0.1), np.full(6, 0.1), {})
    out = tmp_path / "pred"
    rc = infer.main(["--checkpoint", str(ckpt), "--scenes-dir", str(scenes), "--output-dir",
                     str(out), "--device", "cpu", "--years", "2023", "--min-area-px", "5"])
    assert rc == 0
    run = out / "unet_resnet34_seed0"
    assert (run / "2023-02-28_mask.tif").is_file() and (run / "2023-02-28_polygons.gpkg").is_file()
    with rasterio.open(run / "2023-02-28_mask.tif") as m:
        assert m.shape == (300, 300) and m.crs.to_string() == "EPSG:32637"
        assert m.read(1)[:10].sum() == 0  # no-data rows are never pivots
    assert "n_polygons" in (run / "summary.csv").read_text()
    assert infer.main(["--checkpoint", str(ckpt), "--scenes-dir", str(scenes),
                       "--output-dir", str(out), "--years", "1999"]) == 2
