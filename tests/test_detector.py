import math
import os
import sys

import numpy as np

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from src.annotation.proposals import CandidateConfig, circularity, detect


def _draw_circle(size, cy, cx, r):
    yy, xx = np.ogrid[:size, :size]
    return ((yy - cy) ** 2 + (xx - cx) ** 2 <= r * r)


def test_known_circle_area_in_utm():
    # Circle radius 20 px at 10 m/px => radius 200 m => area = pi*200^2 m^2
    size = 128
    r = 20
    circ = _draw_circle(size, 64, 64, r)
    ndvi_arr = np.where(circ, 0.6, 0.05).astype("float32")
    _, cands = detect(ndvi_arr, CandidateConfig(pixel_size_m=10.0))
    assert len(cands) >= 1
    big = max(cands, key=lambda c: c["area_px"])
    # geometric area of pixel circle
    expected_ha = (math.pi * (r ** 2)) * (10.0 ** 2) / 1e4
    # discretization tolerance ~10%
    assert abs(big["area_ha"] - expected_ha) / expected_ha < 0.12


def test_circularity_perfect_circle_near_one():
    # A perfect circle has circularity ~1; computed from discretized props.
    assert circularity(area_px=1256.0, perimeter_px=2 * math.pi * 20) > 0.95


def test_circularity_filter_rejects_line():
    # A thin rectangle (line-like field) should be rejected by circularity.
    size = 128
    arr = np.full((size, size), 0.05, dtype="float32")
    arr[60:65, 10:110] = 0.6  # long thin bar
    _, cands = detect(arr, CandidateConfig(min_area_px=100))
    # The bar has low circularity -> no circular candidates pass
    assert all(c["circularity"] < 0.55 for c in cands) or len(cands) == 0


def test_two_touching_circles_split():
    size = 160
    c1 = _draw_circle(size, 80, 60, 25)
    c2 = _draw_circle(size, 80, 100, 25)
    arr = np.where(c1 | c2, 0.6, 0.05).astype("float32")
    _, cands = detect(arr, CandidateConfig(watershed_min_distance=10))
    # Watershed should yield 2 candidate circles, not 1 merged blob
    assert len(cands) >= 2
