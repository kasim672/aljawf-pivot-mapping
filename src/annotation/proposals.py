"""Transparent classical detector for candidate center-pivot farms.

Pipeline: NDVI threshold -> morphology -> connected components ->
distance-transform watershed (split touching circles) -> area + circularity
filters. Output is UNREVIEWED candidate polygons, never ground truth.

Every threshold is justified inline or flagged ASSUMPTION. All thresholds live
in CandidateConfig so they are explicit and reproducible.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
from scipy import ndimage as ndi
from skimage import measure, morphology, segmentation


@dataclass
class CandidateConfig:
    # ASSUMPTION: NDVI >= 0.30 marks actively irrigated vegetation against bare
    # desert (NDVI typically < 0.15 for sand). 0.30 is a conservative green
    # threshold; to be calibrated against the user's reviewed labels.
    ndvi_threshold: float = 0.30
    # Center-pivot radii are typically ~200-800 m. At 10 m/pixel a full circle
    # of radius 200 m ~ 1256 px area (12.6 ha); radius 800 m ~ 20106 px (201 ha).
    # Filter candidates far outside this plausible range. ASSUMPTION on bounds.
    min_area_px: int = 300      # ~3 ha, smallest plausible partial pivot
    max_area_px: int = 50000    # ~500 ha, reject huge merged/field blobs
    # Circularity = 4*pi*area / perimeter^2 in [0,1]; 1.0 is a perfect circle.
    # Pivots are near-circular; 0.55 keeps partial/half pivots but rejects
    # linear fields and ragged blobs. ASSUMPTION threshold.
    min_circularity: float = 0.55
    # Morphology: close small gaps (1 px) then remove salt noise.
    close_radius: int = 1
    min_hole_px: int = 50
    # Watershed footprint for splitting touching circles (local-max distance).
    watershed_min_distance: int = 15
    pixel_size_m: float = 10.0


def ndvi_mask(ndvi_arr: np.ndarray, cfg: CandidateConfig) -> np.ndarray:
    """Binary vegetation mask from an NDVI layer."""
    arr = np.asarray(ndvi_arr, dtype="float32")
    mask = arr >= cfg.ndvi_threshold
    return np.nan_to_num(mask).astype(bool)


def clean_mask(mask: np.ndarray, cfg: CandidateConfig) -> np.ndarray:
    """Morphological cleanup: close gaps, fill small holes, drop specks."""
    m = morphology.binary_closing(mask, morphology.disk(cfg.close_radius))
    m = morphology.remove_small_holes(m, area_threshold=cfg.min_hole_px)
    m = morphology.remove_small_objects(m, min_size=cfg.min_area_px)
    return m


def split_touching(mask: np.ndarray, cfg: CandidateConfig) -> np.ndarray:
    """Distance-transform watershed to split touching circular blobs.

    Returns an integer label image (0 = background).
    """
    if mask.sum() == 0:
        return np.zeros(mask.shape, dtype="int32")
    distance = ndi.distance_transform_edt(mask)
    # Local maxima as watershed seeds.
    from skimage.feature import peak_local_max

    coords = peak_local_max(
        distance,
        min_distance=cfg.watershed_min_distance,
        labels=mask,
    )
    seeds = np.zeros(distance.shape, dtype=bool)
    if len(coords):
        seeds[tuple(coords.T)] = True
    markers, _ = ndi.label(seeds)
    if markers.max() == 0:
        # No seeds found: fall back to plain connected components.
        labels, _ = ndi.label(mask)
        return labels.astype("int32")
    labels = segmentation.watershed(-distance, markers, mask=mask)
    return labels.astype("int32")


def circularity(area_px: float, perimeter_px: float) -> float:
    """4*pi*A / P^2, clipped to [0, 1]. Returns 0 for degenerate perimeters."""
    if perimeter_px <= 0:
        return 0.0
    c = 4.0 * math.pi * area_px / (perimeter_px * perimeter_px)
    return float(min(max(c, 0.0), 1.0))


def region_candidates(labels: np.ndarray, cfg: CandidateConfig):
    """Yield (label_id, props) for regions passing area + circularity filters."""
    out = []
    for prop in measure.regionprops(labels):
        area = prop.area
        if area < cfg.min_area_px or area > cfg.max_area_px:
            continue
        perim = prop.perimeter
        circ = circularity(area, perim)
        if circ < cfg.min_circularity:
            continue
        out.append(
            {
                "label": int(prop.label),
                "area_px": int(area),
                "area_ha": area * (cfg.pixel_size_m ** 2) / 1e4,
                "circularity": round(circ, 4),
                "centroid_rc": (float(prop.centroid[0]), float(prop.centroid[1])),
                "equiv_diameter_m": prop.equivalent_diameter * cfg.pixel_size_m,
            }
        )
    return out


def detect(ndvi_arr: np.ndarray, cfg: CandidateConfig | None = None):
    """Full detection returning (labels, candidate list). Pure in-memory."""
    cfg = cfg or CandidateConfig()
    veg = ndvi_mask(ndvi_arr, cfg)
    veg = clean_mask(veg, cfg)
    labels = split_touching(veg, cfg)
    cands = region_candidates(labels, cfg)
    return labels, cands
