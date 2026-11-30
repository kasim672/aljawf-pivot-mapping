"""Build 256 x 256 px chips and masks from reviewed labels and a cached scene.

Inputs
  * a GeoPackage with a `review_status` column (layer `candidate_farms`, see
    `src/annotation/review_package.py`);
  * a 7-band scene from `src/acquisition/cache_scenes.py`
    (B02, B03, B04, B08, B11, B12, SCL).

Labels. Polygons with `review_status` in {accepted, edited} are positives.
`rejected` polygons are dropped. Any `proposed` polygon means the review is
incomplete, and the script stops, unless `--allow-unreviewed-for-smoke-test` is
given. That flag treats `proposed` as positive, accepts only an output
directory below /tmp, and writes a marker file; delete the output after the
test. Positive polygons with `status` = unknown (cloud or unclear) are written
as ignore (255) in the mask.

Split. The AOI is divided into the 4 x 4 block grid of `src/annotation/split.py`
(`SplitConfig`). Farm centroids are assigned to blocks and blocks to
train, val or test by `make_split`. There is one chip per block that holds at
least one farm. A chip is a 256 x 256 px window centred on the block. Mask
pixels outside the block interior, that is the block shrunk by `buffer_m`
(200 m = 20 px) on each side, are set to 255 (ignore). Interiors of different
blocks are therefore at least 400 m apart, and the imagery margin of a chip
beyond its block (a few pixels, because a block is about 251 px wide) never
reaches the interior of a block of another split.

Output (per chip, compressed `.npz` in `<out>/<split>/`):
  image  uint16 (6, 256, 256) reflectance DN (offset already removed), 0 padded
  scl    uint8  (256, 256)
  mask   uint8  (256, 256) values 0 background, 1 pivot, 255 ignore
and `<out>/manifest.json`.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, ROOT)

from src.annotation.split import SplitConfig, make_split, no_leakage  # noqa: E402

CHIP = 256
IGNORE = 255
POSITIVE_STATUS = ("accepted", "edited")
KNOWN_STATUS = POSITIVE_STATUS + ("rejected", "proposed")
BAND_ORDER = ("B02", "B03", "B04", "B08", "B11", "B12")
SMOKE_MARKER = "SMOKE_TEST_NOT_FOR_TRAINING.txt"


class ReviewError(ValueError):
    """Raised when the label file is not in a state that allows chip building."""


def select_positive(gdf, allow_unreviewed: bool):
    """Return the polygons used as positives; refuse an unfinished review."""
    if "review_status" not in gdf.columns:
        raise ReviewError("the label file has no review_status column")
    status = gdf["review_status"].astype(str).str.strip().str.lower()
    unknown = sorted(set(status) - set(KNOWN_STATUS))
    if unknown:
        raise ReviewError(f"unknown review_status values: {unknown}")
    n_proposed = int((status == "proposed").sum())
    if n_proposed and not allow_unreviewed:
        raise ReviewError(
            f"the QGIS review is not finished: {n_proposed} of {len(gdf)} polygons still have "
            "review_status='proposed'. Open the layer candidate_farms of the review GeoPackage in "
            "QGIS and set review_status to accepted, edited or rejected for every polygon, then "
            "save the edits. Steps: docs/annotation_guidelines.md, section 'QGIS review procedure'. "
            "For a throw-away test only, pass --allow-unreviewed-for-smoke-test with an output "
            "folder below /tmp."
        )
    keep = status.isin(POSITIVE_STATUS) | ((status == "proposed") & allow_unreviewed)
    out = gdf.loc[keep].copy()
    out["_review"] = status[keep]
    if out.empty:
        raise ReviewError("no polygons with review_status accepted or edited; every polygon "
                          "is rejected, so there is nothing to train on")
    return out.reset_index(drop=True)


def check_smoke_output(out_dir: str) -> None:
    real = os.path.realpath(out_dir)
    if not (real == "/tmp" or real.startswith("/tmp/")) or real == "/tmp":
        raise ReviewError("with --allow-unreviewed-for-smoke-test the output must be below /tmp")


def block_pixel_edges(bounds, shape, cfg: SplitConfig, block: int):
    """Pixel box (row0, row1, col0, col1) of a block, float edges, row 0 at north."""
    minx, miny, maxx, maxy = bounds
    h, w = shape
    bx, by = block % cfg.n_blocks_x, block // cfg.n_blocks_x
    cw, ch = w / cfg.n_blocks_x, h / cfg.n_blocks_y
    col0, col1 = bx * cw, (bx + 1) * cw
    # block row index counts from the south (miny); raster row 0 is the north edge
    row1 = h - by * ch
    row0 = row1 - ch
    return row0, row1, col0, col1


def chip_window(box, shape, size: int = CHIP):
    """Top-left (row, col) of a size x size window centred on a pixel box."""
    row0, row1, col0, col1 = box
    r = int(round((row0 + row1) / 2 - size / 2))
    c = int(round((col0 + col1) / 2 - size / 2))
    return r, c


def crop_padded(arr: np.ndarray, r: int, c: int, size: int = CHIP, fill=0):
    """Crop arr[..., r:r+size, c:c+size], padding outside the array with `fill`."""
    h, w = arr.shape[-2:]
    out = np.full(arr.shape[:-2] + (size, size), fill, dtype=arr.dtype)
    r0, c0 = max(r, 0), max(c, 0)
    r1, c1 = min(r + size, h), min(c + size, w)
    if r1 > r0 and c1 > c0:
        out[..., r0 - r:r1 - r, c0 - c:c1 - c] = arr[..., r0:r1, c0:c1]
    return out


def interior_mask(box, r: int, c: int, buffer_px: int, size: int = CHIP):
    """True inside the block box shrunk by buffer_px, in chip coordinates."""
    row0, row1, col0, col1 = box
    rows = np.arange(size) + r + 0.5
    cols = np.arange(size) + c + 0.5
    ri = (rows >= row0 + buffer_px) & (rows <= row1 - buffer_px)
    ci = (cols >= col0 + buffer_px) & (cols <= col1 - buffer_px)
    return ri[:, None] & ci[None, :]


def rasterize_labels(positive, transform, shape):
    """Full-scene mask: 1 pivot, 255 positive polygons with status unknown."""
    from rasterio import features

    mask = np.zeros(shape, dtype="uint8")
    shapes = [(g, 1) for g in positive.geometry]
    if shapes:
        mask = features.rasterize(shapes, out_shape=shape, transform=transform,
                                  fill=0, dtype="uint8")
    if "status" in positive.columns:
        unclear = positive[positive["status"].astype(str).str.lower() == "unknown"]
        if len(unclear) and not (positive["_review"] == "proposed").all():
            ign = features.rasterize([(g, 1) for g in unclear.geometry], out_shape=shape,
                                     transform=transform, fill=0, dtype="uint8")
            mask = np.where(ign == 1, IGNORE, mask).astype("uint8")
    return mask


def build(gpkg, scene, out_dir, layer="candidate_farms", allow_unreviewed=False,
          cfg: SplitConfig | None = None):
    import geopandas as gpd
    import rasterio

    cfg = cfg or SplitConfig()
    if allow_unreviewed:
        check_smoke_output(out_dir)
    gdf = gpd.read_file(gpkg, layer=layer)
    positive = select_positive(gdf, allow_unreviewed)
    if (not allow_unreviewed and "status" in positive.columns
            and (positive["status"].astype(str).str.lower() == "unknown").all()):
        print("warning: every accepted polygon has status='unknown', so all of them become ignore "
              "pixels (255) and the chips hold no positives. Set status to active, fallow or "
              "partial in QGIS (docs/annotation_guidelines.md).", file=sys.stderr)

    with rasterio.open(scene) as src:
        data = src.read()
        transform, crs, bounds = src.transform, src.crs, src.bounds
        descr = tuple(src.descriptions)
    if descr[:7] != BAND_ORDER + ("SCL",):
        raise ReviewError(f"unexpected band order in {scene}: {descr}")
    positive = positive.to_crs(crs)
    shape = data.shape[1:]
    full_mask = rasterize_labels(positive, transform, shape)

    cent = positive.geometry.centroid
    labels, block_id, block_split = make_split(cent.x.values, cent.y.values, tuple(bounds), cfg)
    if not no_leakage(labels, block_id):
        raise ReviewError("block split leaks between sets")
    positive = positive.assign(block=block_id, split=labels)

    buffer_px = int(math.ceil(cfg.buffer_m / abs(transform.a)))
    os.makedirs(out_dir, exist_ok=True)
    chips = []
    for block, split in sorted(block_split.items()):
        box = block_pixel_edges(bounds, shape, cfg, block)
        r, c = chip_window(box, shape)
        inside = interior_mask(box, r, c, buffer_px)
        mask = crop_padded(full_mask, r, c, fill=IGNORE)
        mask = np.where(inside, mask, IGNORE).astype("uint8")
        image = crop_padded(data[:6], r, c)
        scl = crop_padded(data[6].astype("uint8"), r, c)
        name = f"{os.path.splitext(os.path.basename(scene))[0]}_block{block:02d}"
        os.makedirs(os.path.join(out_dir, split), exist_ok=True)
        np.savez_compressed(os.path.join(out_dir, split, name + ".npz"),
                            image=image, scl=scl, mask=mask)
        farms = positive[(positive["block"] == block) & (positive["split"] == split)]
        chips.append({
            "name": name, "split": split, "block": int(block), "row": r, "col": c,
            "n_farms": int(len(farms)),
            "farm_ids": [str(x) for x in farms.get("farm_id", [])],
            "positive_px": int((mask == 1).sum()), "ignore_px": int((mask == IGNORE).sum()),
        })
    manifest = {
        "scene": os.path.basename(scene), "gpkg": os.path.basename(gpkg),
        "chip_size": CHIP, "bands": list(BAND_ORDER), "mask_values": {"0": "background",
        "1": "pivot", "255": "ignore"}, "split_config": {k: getattr(cfg, k) for k in
        ("n_blocks_x", "n_blocks_y", "train_frac", "val_frac", "test_frac", "buffer_m", "seed")},
        "n_farms_used": int(len(positive)),
        "n_farms_in_buffer": int((labels == "buffer").sum()),
        "unreviewed_smoke_test": bool(allow_unreviewed), "chips": chips,
    }
    with open(os.path.join(out_dir, "manifest.json"), "w") as fh:
        json.dump(manifest, fh, indent=2)
    if allow_unreviewed:
        with open(os.path.join(out_dir, SMOKE_MARKER), "w") as fh:
            fh.write("Built from unreviewed (proposed) labels. Not for training. Delete.\n")
    return manifest


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Build 256 x 256 chips and masks from reviewed labels")
    ap.add_argument("--gpkg", default=os.path.join(ROOT, "results", "review_2023.gpkg"))
    ap.add_argument("--layer", default="candidate_farms")
    ap.add_argument("--scene", default=os.path.join(ROOT, "data", "processed", "s2_2023-02-28.tif"))
    ap.add_argument("--out", default=os.path.join(ROOT, "data", "chips"))
    ap.add_argument("--allow-unreviewed-for-smoke-test", action="store_true",
                    help="use proposed polygons; output must be below /tmp and is not for training")
    args = ap.parse_args(argv)
    for label, path in (("review GeoPackage", args.gpkg), ("cached scene", args.scene)):
        if not os.path.isfile(path):
            hint = ("restore results/review_2023.gpkg from the repository"
                    if label.startswith("review") else "run python -m src.acquisition.cache_scenes")
            print(f"refused: {label} not found: {path} ({hint})", file=sys.stderr)
            return 2
    try:
        m = build(args.gpkg, args.scene, args.out, args.layer, args.allow_unreviewed_for_smoke_test)
    except ReviewError as err:
        print(f"refused: {err}", file=sys.stderr)
        return 2
    counts = {s: sum(1 for c in m["chips"] if c["split"] == s) for s in ("train", "val", "test")}
    print(f"wrote {len(m['chips'])} chips {counts} to {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
