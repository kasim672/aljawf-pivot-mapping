"""Geographic block split for leakage-free train/val/test partitioning.

Farms are grouped into spatial blocks (a coarse grid over the AOI). Whole
blocks are assigned to train/val/test so that no farm (and no block) crosses a
split boundary, and an optional buffer separates blocks to reduce spatial
autocorrelation leakage. Target ~70/15/15 by farm count.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np


@dataclass
class SplitConfig:
    n_blocks_x: int = 4
    n_blocks_y: int = 4
    train_frac: float = 0.70
    val_frac: float = 0.15
    test_frac: float = 0.15
    buffer_m: float = 200.0  # gap between blocks; farms inside the buffer dropped
    seed: int = 42
    ratios: tuple = field(default=(0.70, 0.15, 0.15))


def assign_blocks(xs, ys, bounds, cfg: SplitConfig):
    """Assign each (x, y) point to a block id on an n_blocks_x by n_blocks_y grid.

    bounds = (minx, miny, maxx, maxy) in a projected CRS (metres).
    Returns block_id array and a mask of points NOT inside any buffer zone.
    """
    minx, miny, maxx, maxy = bounds
    xs = np.asarray(xs, dtype="float64")
    ys = np.asarray(ys, dtype="float64")
    w = (maxx - minx) / cfg.n_blocks_x
    h = (maxy - miny) / cfg.n_blocks_y

    bx = np.clip(((xs - minx) / w).astype(int), 0, cfg.n_blocks_x - 1)
    by = np.clip(((ys - miny) / h).astype(int), 0, cfg.n_blocks_y - 1)
    block_id = by * cfg.n_blocks_x + bx

    # Buffer: drop points too close to a block edge (within buffer_m).
    left = minx + bx * w
    right = left + w
    bottom = miny + by * h
    top = bottom + h
    keep = (
        (xs - left >= cfg.buffer_m)
        & (right - xs >= cfg.buffer_m)
        & (ys - bottom >= cfg.buffer_m)
        & (top - ys >= cfg.buffer_m)
    )
    return block_id, keep


def split_blocks(block_ids_unique, cfg: SplitConfig, counts=None):
    """Assign unique blocks to train/val/test by cumulative farm count.

    Greedily fills train, then val, then test so proportions are by farm count,
    not block count. Returns dict block_id -> split name.
    """
    rng = np.random.default_rng(cfg.seed)
    blocks = np.array(sorted(block_ids_unique))
    if counts is None:
        counts = {b: 1 for b in blocks}
    order = rng.permutation(blocks)
    total = sum(counts[b] for b in blocks)
    assignment = {}
    cum = 0
    for b in order:
        frac = cum / total if total else 1.0
        if frac < cfg.train_frac:
            assignment[int(b)] = "train"
        elif frac < cfg.train_frac + cfg.val_frac:
            assignment[int(b)] = "val"
        else:
            assignment[int(b)] = "test"
        cum += counts[b]
    return assignment


def make_split(xs, ys, bounds, cfg: SplitConfig | None = None):
    """End-to-end: returns per-point split labels ('train'/'val'/'test'/'buffer').

    Guarantees: every farm belongs to exactly one block; every block maps to
    exactly one split; buffer points are excluded (label 'buffer').
    """
    cfg = cfg or SplitConfig()
    block_id, keep = assign_blocks(xs, ys, bounds, cfg)
    kept_blocks = np.unique(block_id[keep])
    counts = {int(b): int((block_id[keep] == b).sum()) for b in kept_blocks}
    block_split = split_blocks(kept_blocks, cfg, counts)
    labels = np.array(["buffer"] * len(block_id), dtype=object)
    for i in range(len(block_id)):
        if keep[i]:
            labels[i] = block_split[int(block_id[i])]
    return labels, block_id, block_split


def no_leakage(labels, block_id) -> bool:
    """Verify no block id appears in more than one non-buffer split."""
    seen = {}
    for lab, bid in zip(labels, block_id):
        if lab == "buffer":
            continue
        if bid in seen and seen[bid] != lab:
            return False
        seen[bid] = lab
    return True
