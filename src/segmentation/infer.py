"""Per-year inference with a trained checkpoint on the cached 6-band scenes.

For each scene `data/processed/s2_<date>.tif` (7 bands, see
`src/acquisition/cache_scenes.py`) the script writes to
`<output-dir>/<run>/`:
  <date>_mask.tif       uint8 GeoTIFF, 1 = pivot, 0 = other, same grid as the scene
  <date>_polygons.gpkg  one polygon per connected component with area_ha
  summary.csv           date, year, n_polygons, area_ha, no-data and cloud fractions

Scenes are cut into 256 x 256 px tiles with overlap; probabilities of
overlapping tiles are averaged. Pixels with SCL = 0 (no data) are set to 0.
Cloud pixels (SCL 8, 9, 10) are not removed; their share is reported.
`--output-dir` is required so that large outputs are never written into the
repository by accident.

Usage:
    python -m src.segmentation.infer --checkpoint checkpoints/unet_resnet34_seed0/best.pt \
        --output-dir <output-dir>/predictions --years 2019 2023
"""
from __future__ import annotations

import argparse
import csv
import os
import re
import sys

import numpy as np

from src.segmentation.data import REFLECTANCE_SCALE, normalise
from src.segmentation.evaluate import MIN_AREA_PX, THRESHOLD, remove_small

TILE = 256
CLOUD_CLASSES = (8, 9, 10)
SCENE_RE = re.compile(r"^s2_(\d{4})-(\d{2})-(\d{2})\.tif$")


def tile_starts(length: int, tile: int, stride: int) -> list[int]:
    """Start offsets that cover `length` with windows of `tile`; the last one is flush."""
    if length <= tile:
        return [0]
    starts = list(range(0, length - tile + 1, stride))
    if starts[-1] != length - tile:
        starts.append(length - tile)
    return starts


def predict_scene(model, kind, image, mean, std, device, tile=TILE, overlap=64,
                  batch_size=8, amp=False) -> np.ndarray:
    """Probability map H x W for a float reflectance image 6 x H x W (>= tile size)."""
    import torch

    from src.segmentation.runtime import foreground_logit

    _, h, w = image.shape
    if h < tile or w < tile:
        raise ValueError(f"scene {h} x {w} is smaller than the tile {tile}")
    stride = tile - overlap
    norm = normalise(image, mean, std)
    origins = [(r, c) for r in tile_starts(h, tile, stride) for c in tile_starts(w, tile, stride)]
    acc = np.zeros((h, w), "float32")
    cnt = np.zeros((h, w), "float32")
    model.eval()
    with torch.no_grad():
        for i in range(0, len(origins), batch_size):
            part = origins[i:i + batch_size]
            x = torch.from_numpy(np.stack([norm[:, r:r + tile, c:c + tile] for r, c in part]))
            with torch.autocast(device_type="cuda", dtype=torch.float16,
                                enabled=amp and device.startswith("cuda")):
                logit = foreground_logit(model, kind, x.to(device))
            prob = torch.sigmoid(logit.float()).squeeze(1).cpu().numpy()
            for (r, c), p in zip(part, prob):
                acc[r:r + tile, c:c + tile] += p
                cnt[r:r + tile, c:c + tile] += 1.0
    return acc / np.maximum(cnt, 1.0)


def polygonise(mask: np.ndarray, transform, crs):
    """Connected components of a uint8 mask as a GeoDataFrame with area_ha."""
    import geopandas as gpd
    from rasterio import features
    from shapely.geometry import shape

    geoms = [shape(g) for g, v in features.shapes(mask, mask=mask == 1, transform=transform,
                                                  connectivity=4) if v == 1]
    gdf = gpd.GeoDataFrame({"geometry": geoms}, geometry="geometry", crs=crs)
    gdf["area_ha"] = gdf.geometry.area / 1e4
    return gdf


def scene_list(scenes_dir: str, years=None) -> list[tuple[str, str]]:
    """(date, path) of cached scenes, optionally restricted to `years`, sorted by date."""
    found = []
    for fname in sorted(os.listdir(scenes_dir)):
        m = SCENE_RE.match(fname)
        if m and (not years or int(m.group(1)) in years):
            found.append((f"{m.group(1)}-{m.group(2)}-{m.group(3)}", os.path.join(scenes_dir, fname)))
    return found


def infer_scene(model, meta, path, date, out_dir, device, min_area_px=MIN_AREA_PX,
                threshold=THRESHOLD, overlap=64, batch_size=8, amp=False) -> dict:
    import rasterio

    with rasterio.open(path) as src:
        data = src.read()
        profile = src.profile
        transform, crs = src.transform, src.crs
    image = data[:6].astype("float32") / REFLECTANCE_SCALE
    scl = data[6]
    prob = predict_scene(model, meta["kind"], image, meta["mean"], meta["std"], device,
                         overlap=overlap, batch_size=batch_size, amp=amp)
    mask = remove_small((prob >= threshold) & (scl != 0), min_area_px)
    os.makedirs(out_dir, exist_ok=True)
    profile.update(count=1, dtype="uint8", compress="deflate", nodata=None)
    profile.pop("predictor", None)
    with rasterio.open(os.path.join(out_dir, f"{date}_mask.tif"), "w", **profile) as dst:
        dst.write(mask.astype("uint8"), 1)
    polys = polygonise(mask.astype("uint8"), transform, crs)
    polys.to_file(os.path.join(out_dir, f"{date}_polygons.gpkg"), driver="GPKG")
    return {"date": date, "year": int(date[:4]), "n_polygons": int(len(polys)),
            "area_ha": round(float(polys["area_ha"].sum()), 2),
            "nodata_fraction": round(float((scl == 0).mean()), 4),
            "cloud_fraction": round(float(np.isin(scl, CLOUD_CLASSES).mean()), 4)}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Per-year inference on cached scenes")
    ap.add_argument("--checkpoint", required=True)
    ap.add_argument("--output-dir", required=True, help="folder outside git for masks and polygons")
    ap.add_argument("--scenes-dir", default="data/processed")
    ap.add_argument("--years", type=int, nargs="*", default=None, help="default: all cached years")
    ap.add_argument("--min-area-px", type=int, default=MIN_AREA_PX)
    ap.add_argument("--threshold", type=float, default=THRESHOLD)
    ap.add_argument("--overlap", type=int, default=64)
    ap.add_argument("--batch-size", type=int, default=8)
    ap.add_argument("--amp", action="store_true")
    ap.add_argument("--device", default=None)
    a = ap.parse_args(argv)

    import torch

    from src.segmentation.runtime import load_checkpoint

    device = a.device or ("cuda" if torch.cuda.is_available() else "cpu")
    scenes = scene_list(a.scenes_dir, a.years)
    if not scenes:
        print(f"refused: no scenes s2_<date>.tif for years {a.years} in {a.scenes_dir}", file=sys.stderr)
        return 2
    model, meta = load_checkpoint(a.checkpoint, device)
    run = os.path.basename(os.path.dirname(os.path.abspath(a.checkpoint))) or "run"
    out_dir = os.path.join(a.output_dir, run)
    rows = []
    for date, path in scenes:
        rows.append(infer_scene(model, meta, path, date, out_dir, device, a.min_area_px,
                                a.threshold, a.overlap, a.batch_size, a.amp))
        print(rows[-1], flush=True)
    with open(os.path.join(out_dir, "summary.csv"), "w", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    return 0


if __name__ == "__main__":
    sys.exit(main())
