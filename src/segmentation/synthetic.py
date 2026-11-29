"""Synthetic center-pivot dataset: 6-band tiles with drawn circles + masks.

Used to PROVE the segmentation training/eval code runs and that metrics are
correct. This is NOT real data and is never presented as a result.
"""
from __future__ import annotations

import numpy as np


def _draw_circle(mask, cy, cx, r):
    yy, xx = np.ogrid[: mask.shape[0], : mask.shape[1]]
    circle = (yy - cy) ** 2 + (xx - cx) ** 2 <= r * r
    mask[circle] = 1
    return circle


def make_sample(size=128, n_circles=3, n_bands=6, seed=0):
    """Return (image [n_bands,H,W] float32, mask [H,W] uint8).

    Circles get elevated NIR-like signal; background is low with noise.
    """
    rng = np.random.default_rng(seed)
    mask = np.zeros((size, size), dtype=np.uint8)
    img = rng.normal(0.08, 0.02, size=(n_bands, size, size)).astype("float32")
    for _ in range(n_circles):
        r = rng.integers(10, 22)
        cy = rng.integers(r, size - r)
        cx = rng.integers(r, size - r)
        circ = _draw_circle(mask, cy, cx, r)
        # Vegetation: raise NIR (band idx 3) and green, lower red (band idx 2).
        img[3, circ] += 0.5   # NIR
        img[1, circ] += 0.2   # green
        img[2, circ] -= 0.02  # red
    img = np.clip(img, 0, 1).astype("float32")
    return img, mask


def make_dataset(n=8, **kw):
    imgs, masks = [], []
    for i in range(n):
        img, m = make_sample(seed=i, **kw)
        imgs.append(img)
        masks.append(m)
    return np.stack(imgs), np.stack(masks)
