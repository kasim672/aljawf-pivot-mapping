"""Chip loading, normalisation and batch sampling for segmentation training.

Chips are the `.npz` files written by `src/segmentation/build_chips.py`
(`image` uint16 6 x H x W, `scl` uint8, `mask` uint8 with 0, 1 and 255 = ignore).
A split holds at most about 16 chips of 256 x 256 px, so all chips of a split are
read into memory and batches are drawn with numpy. No DataLoader is needed.
"""
from __future__ import annotations

import os
from dataclasses import dataclass

import numpy as np

IGNORE = 255
REFLECTANCE_SCALE = 10000.0
SPLITS = ("train", "val", "test")


@dataclass(frozen=True)
class Chip:
    name: str
    image: np.ndarray  # float32 reflectance, 6 x H x W
    scl: np.ndarray    # uint8 H x W
    mask: np.ndarray   # uint8 H x W, values 0, 1, 255


def load_chips(root: str, split: str) -> list[Chip]:
    """Read every chip of `<root>/<split>/*.npz`, sorted by file name."""
    if split not in SPLITS:
        raise ValueError(f"unknown split {split!r}; expected one of {SPLITS}")
    folder = os.path.join(root, split)
    if not os.path.isdir(folder):
        raise FileNotFoundError(f"no chip folder {folder}; run src.segmentation.build_chips first")
    chips = []
    for fname in sorted(os.listdir(folder)):
        if not fname.endswith(".npz"):
            continue
        with np.load(os.path.join(folder, fname)) as z:
            image = z["image"].astype("float32") / REFLECTANCE_SCALE
            chips.append(Chip(fname[:-4], image, z["scl"].astype("uint8"), z["mask"].astype("uint8")))
    if not chips:
        raise FileNotFoundError(f"no .npz chips in {folder}")
    return chips


def band_stats(chips: list[Chip]) -> tuple[np.ndarray, np.ndarray]:
    """Per-band mean and standard deviation over training pixels with SCL != 0."""
    sums = None
    for chip in chips:
        valid = chip.scl != 0
        px = chip.image[:, valid].astype("float64")
        if px.shape[1] == 0:
            continue
        part = np.stack([px.sum(1), (px ** 2).sum(1), np.full(px.shape[0], px.shape[1], "float64")])
        sums = part if sums is None else sums + part
    if sums is None:
        raise ValueError("no valid pixels (SCL != 0) in the training chips")
    mean = sums[0] / sums[2]
    var = np.maximum(sums[1] / sums[2] - mean ** 2, 1e-8)
    return mean.astype("float32"), np.sqrt(var).astype("float32")


def normalise(image: np.ndarray, mean: np.ndarray, std: np.ndarray) -> np.ndarray:
    return ((image - mean[:, None, None]) / std[:, None, None]).astype("float32")


def positive_fraction(chips: list[Chip]) -> float:
    """Share of pivot pixels among non-ignored pixels."""
    pos = sum(int((c.mask == 1).sum()) for c in chips)
    valid = sum(int((c.mask != IGNORE).sum()) for c in chips)
    return pos / valid if valid else 0.0


def auto_pos_weight(chips: list[Chip], cap: float = 20.0) -> float:
    """Negative-to-positive pixel ratio of the training chips, capped."""
    frac = positive_fraction(chips)
    if frac <= 0:
        raise ValueError("the training chips contain no pivot pixels")
    return float(min((1.0 - frac) / frac, cap))


def _augment(img: np.ndarray, msk: np.ndarray, rng: np.random.Generator):
    k = int(rng.integers(4))
    img, msk = np.rot90(img, k, axes=(1, 2)), np.rot90(msk, k, axes=(0, 1))
    if rng.integers(2):
        img, msk = img[:, :, ::-1], msk[:, ::-1]
    return np.ascontiguousarray(img), np.ascontiguousarray(msk)


def sample_batch(chips: list[Chip], rng: np.random.Generator, batch_size: int, crop: int,
                 mean: np.ndarray, std: np.ndarray, min_valid: float = 0.2, tries: int = 20):
    """Random crops with flips and 90-degree rotations.

    A crop is redrawn (up to `tries` times) while less than `min_valid` of its
    pixels carry a label, because the ring outside a block interior is ignore.
    Returns images float32 B x 6 x crop x crop and masks uint8 B x crop x crop.
    """
    images, masks = [], []
    for _ in range(batch_size):
        chip = chips[int(rng.integers(len(chips)))]
        h, w = chip.mask.shape
        if crop > min(h, w):
            raise ValueError(f"crop {crop} is larger than the chip {h} x {w}")
        for _try in range(tries):
            r, c = int(rng.integers(h - crop + 1)), int(rng.integers(w - crop + 1))
            msk = chip.mask[r:r + crop, c:c + crop]
            if (msk != IGNORE).mean() >= min_valid:
                break
        img = normalise(chip.image[:, r:r + crop, c:c + crop], mean, std)
        img, msk = _augment(img, msk, rng)
        images.append(img)
        masks.append(msk)
    return np.stack(images), np.stack(masks)
