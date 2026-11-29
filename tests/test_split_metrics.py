import os
import sys

import numpy as np

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from src.annotation.split import SplitConfig, make_split, no_leakage
from src.segmentation.metrics import object_metrics, pixel_metrics
from src.segmentation.synthetic import make_sample


def test_block_split_no_leakage():
    rng = np.random.default_rng(0)
    n = 400
    xs = rng.uniform(0, 10000, n)
    ys = rng.uniform(0, 10000, n)
    bounds = (0, 0, 10000, 10000)
    labels, block_id, block_split = make_split(xs, ys, bounds, SplitConfig(seed=1))
    assert no_leakage(labels, block_id)
    # Every non-buffer block maps to exactly one split
    for bid, lab in block_split.items():
        assert lab in ("train", "val", "test")


def test_block_split_rough_proportions():
    rng = np.random.default_rng(2)
    n = 1000
    xs = rng.uniform(0, 10000, n)
    ys = rng.uniform(0, 10000, n)
    bounds = (0, 0, 10000, 10000)
    labels, _, _ = make_split(xs, ys, bounds, SplitConfig(n_blocks_x=5, n_blocks_y=5, seed=3))
    kept = labels[labels != "buffer"]
    frac_train = np.mean(kept == "train")
    # Should be roughly 70% (block granularity makes it approximate)
    assert 0.5 < frac_train < 0.9


def test_pixel_metrics_perfect():
    _, mask = make_sample(seed=5)
    m = pixel_metrics(mask, mask)
    assert np.isclose(m["iou"], 1.0, atol=1e-4)
    assert np.isclose(m["dice"], 1.0, atol=1e-4)


def test_pixel_metrics_half():
    target = np.zeros((10, 10))
    target[:, :6] = 1  # 60 px
    pred = np.zeros((10, 10))
    pred[:, :3] = 1  # 30 px, all correct
    m = pixel_metrics(pred, target)
    # tp=30, fp=0, fn=30 -> iou=30/60=0.5, precision=1, recall=0.5
    assert np.isclose(m["iou"], 0.5, atol=1e-3)
    assert np.isclose(m["precision"], 1.0, atol=1e-3)
    assert np.isclose(m["recall"], 0.5, atol=1e-3)


def test_object_metrics_matching():
    img, mask = make_sample(seed=7, n_circles=3)
    # Perfect prediction -> precision=recall=1, tp=n_true
    om = object_metrics(mask, mask)
    assert om["tp"] == om["n_true"]
    assert np.isclose(om["precision"], 1.0, atol=1e-3)
    assert np.isclose(om["recall"], 1.0, atol=1e-3)
    # Empty prediction -> recall 0
    om2 = object_metrics(np.zeros_like(mask), mask)
    assert om2["recall"] < 1e-3
