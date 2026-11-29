"""Radiometric and cloud-masking utilities for Sentinel-2 L2A.

All functions are pure (return new arrays, never mutate inputs) and are unit
tested in tests/ so the behaviour is verifiable without downloading data.
"""
from __future__ import annotations

import numpy as np

# SCL classes to drop: cloud shadow (3), cloud medium (8), cloud high (9),
# thin cirrus (10). See configs/acquisition.yaml for justification.
SCL_DROP_DEFAULT = (3, 8, 9, 10)

# Sentinel-2 processing baseline 04.00 (effective 2022-01-25) added a +1000
# DN offset. BOA_ADD_OFFSET = -1000 harmonizes to the pre-04.00 convention.
BASELINE_THRESHOLD = 4.00
BOA_ADD_OFFSET = -1000
DEFAULT_SCALE = 10000.0


def parse_baseline(value) -> float:
    """Parse an s2:processing_baseline value (e.g. '04.00', '05.09') to float.

    Returns NaN if it cannot be parsed, so callers can decide conservatively.
    """
    if value is None:
        return float("nan")
    try:
        return float(str(value))
    except (TypeError, ValueError):
        return float("nan")


def needs_offset(baseline) -> bool:
    """True if an item's processing baseline requires the -1000 offset."""
    b = parse_baseline(baseline)
    if np.isnan(b):
        return False
    return b >= BASELINE_THRESHOLD


def apply_offset(dn: np.ndarray, baseline) -> np.ndarray:
    """Apply the BOA_ADD_OFFSET harmonization to raw DN values.

    For items with baseline >= 04.00, subtract 1000. Values are clipped at 0
    (negative DN after offset are physically invalid). Returns a NEW array.
    """
    out = dn.astype("float32", copy=True)
    if needs_offset(baseline):
        out = out + BOA_ADD_OFFSET
    return np.clip(out, 0, None)


def dn_to_reflectance(dn: np.ndarray, baseline, scale: float = DEFAULT_SCALE) -> np.ndarray:
    """Convert raw DN to surface reflectance (0..1) with offset harmonization."""
    corrected = apply_offset(dn, baseline)
    return corrected / float(scale)


def scl_valid_mask(scl: np.ndarray, drop_classes=SCL_DROP_DEFAULT) -> np.ndarray:
    """Boolean mask: True where the pixel is VALID (not a dropped SCL class).

    NaN in scl is treated as invalid.
    """
    scl_arr = np.asarray(scl)
    valid = np.ones(scl_arr.shape, dtype=bool)
    for cls in drop_classes:
        valid &= scl_arr != cls
    # Treat NaN SCL as invalid
    if np.issubdtype(scl_arr.dtype, np.floating):
        valid &= ~np.isnan(scl_arr)
    return valid


def valid_pixel_fraction(scl: np.ndarray, drop_classes=SCL_DROP_DEFAULT) -> float:
    """Fraction of pixels that are valid under the SCL mask."""
    mask = scl_valid_mask(scl, drop_classes)
    total = mask.size
    return float(mask.sum()) / total if total else 0.0


def ndvi(red: np.ndarray, nir: np.ndarray) -> np.ndarray:
    """NDVI = (NIR - RED) / (NIR + RED), safe against divide-by-zero."""
    red = np.asarray(red, dtype="float32")
    nir = np.asarray(nir, dtype="float32")
    denom = nir + red
    with np.errstate(divide="ignore", invalid="ignore"):
        out = (nir - red) / denom
    out[denom == 0] = 0.0
    return out
