"""Cache 6-band Sentinel-2 L2A scenes of the AOI as compressed GeoTIFFs.

One scene per year 2019-2025 is taken (all 21 accepted scenes with `--all-scenes`) from `results/multiscene_per_scene.json`
(`rank_in_year == 0`, the least cloudy accepted February-April scene). For 2023
this is the reference scene of 2023-02-28.

Output per scene: `data/processed/s2_<date>.tif` with 7 uint16 bands in the order
B02, B03, B04, B08, B11, B12, SCL on a 10 m grid (B11, B12 resampled from 20 m by
nearest neighbour through odc-stac). For processing baseline >= 04.00 the +1000
offset is removed from the reflectance bands (clipped at 0), so values are
digital numbers on the pre-04.00 scale (reflectance = DN / 10000). SCL is stored
unchanged. Value 0 is no-data in SCL; the reflectance bands use 0 for both
no-data and clipped dark pixels, so use SCL to find no-data.

Provenance lines (size and SHA-256 of each scene) are appended to the file named by
the environment variable DOWNLOAD_LOG when it is set. `--ledger` is a deprecated no-op.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, ROOT)

from src.preprocessing.s2_corrections import needs_offset  # noqa: E402

BANDS = ("B02", "B03", "B04", "B08", "B11", "B12", "SCL")
PROCESSED = os.path.join(ROOT, "data", "processed")
SELECTION = os.path.join(ROOT, "results", "multiscene_per_scene.json")


def select_scenes(path: str = SELECTION, all_ranks: bool = False) -> list[dict]:
    """Return the least-cloudy scene of each year (rank_in_year == 0), by year.

    With `all_ranks` every accepted scene of `results/multiscene_per_scene.json`
    is returned (3 per year), sorted by date. They are needed to measure the
    within-season spread of a trained model.
    """
    with open(path) as fh:
        rows = json.load(fh)
    if all_ranks:
        return sorted(rows, key=lambda r: r["date"])
    chosen = [r for r in rows if r.get("rank_in_year") == 0]
    return sorted(chosen, key=lambda r: r["year"])


def scene_path(date: str, out_dir: str = PROCESSED) -> str:
    return os.path.join(out_dir, f"s2_{date}.tif")


def apply_offset(arr: np.ndarray, offset: bool) -> np.ndarray:
    """Return reflectance DN with the +1000 offset removed when `offset` is True."""
    if not offset:
        return arr.astype("uint16")
    return np.clip(arr.astype("int32") - 1000, 0, None).astype("uint16")


def write_scene(path: str, stack: np.ndarray, transform, crs, tags: dict) -> None:
    import rasterio

    n, h, w = stack.shape
    with rasterio.open(
        path, "w", driver="GTiff", height=h, width=w, count=n, dtype="uint16",
        crs=crs, transform=transform, compress="deflate", predictor=2,
        zlevel=9, tiled=True, blockxsize=256, blockysize=256,
    ) as dst:
        dst.write(stack)
        dst.update_tags(**{k: str(v) for k, v in tags.items()})
        for i, name in enumerate(BANDS, start=1):
            dst.set_band_description(i, name)


def fetch_scene(row: dict, bbox, catalog, out_dir: str = PROCESSED) -> str:
    import odc.stac

    item = next(catalog.search(collections=["sentinel-2-l2a"], ids=[row["scene_id"]]).items())
    ds = odc.stac.load([item], bands=list(BANDS), bbox=bbox, resolution=10,
                       chunks={"x": 1024, "y": 1024}, groupby="solar_day")
    arr = ds.isel(time=0).compute()
    off = needs_offset(item.properties.get("s2:processing_baseline"))
    layers = []
    for name in BANDS:
        values = arr[name].values
        values = np.nan_to_num(values, nan=0.0)
        layers.append(values.astype("uint16") if name == "SCL" else apply_offset(values, off))
    stack = np.stack(layers)
    tags = {"scene_id": row["scene_id"], "date": row["date"], "bands": ",".join(BANDS),
            "processing_baseline": item.properties.get("s2:processing_baseline"),
            "offset_removed": off, "cloud_cover": item.properties.get("eo:cloud_cover")}
    os.makedirs(out_dir, exist_ok=True)
    path = scene_path(row["date"], out_dir)
    write_scene(path, stack, ds.odc.geobox.affine, ds.odc.geobox.crs, tags)
    return path


def provenance_append(row: dict, path: str) -> None:
    """Append a provenance line to the file named by DOWNLOAD_LOG, if set."""
    log = os.environ.get("DOWNLOAD_LOG")
    if not log:
        return
    with open(path, "rb") as fh:
        data = fh.read()
    fields = [time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
              f"planetarycomputer sentinel-2-l2a {row['scene_id']}", path,
              str(len(data)), hashlib.sha256(data).hexdigest()]
    with open(log, "a", encoding="utf-8") as fh:
        fh.write("\t".join(fields) + "\n")


def main(argv=None) -> None:
    from src.acquisition.fetch import get_catalog, load_aoi_bbox

    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", default=PROCESSED)
    ap.add_argument("--ledger", default=None, help="deprecated, ignored")
    ap.add_argument("--project", default=None, help="deprecated, ignored")
    ap.add_argument("--all-scenes", action="store_true",
                    help="cache all 3 accepted scenes per year (21) instead of one per year")
    ap.add_argument("--budget-mb", type=float, default=600.0)
    args = ap.parse_args(argv)

    bbox, _ = load_aoi_bbox()
    cat = get_catalog()
    total = 0
    failed: list[str] = []
    for row in select_scenes(all_ranks=args.all_scenes):
        path = scene_path(row["date"], args.out)
        if not os.path.exists(path):
            print("fetching", row["date"], flush=True)
            try:
                path = fetch_scene(row, bbox, cat, args.out)
            except Exception as err:  # a failed read must not stop the other scenes
                print(f"FAILED {row['date']}: {type(err).__name__}", flush=True)
                failed.append(row["date"])
                continue
            provenance_append(row, path)
        size = os.path.getsize(path)
        total += size
        print(f"{row['date']} {size / 1e6:.1f} MB", flush=True)
        if total > args.budget_mb * 1e6:
            raise SystemExit("download budget exceeded")
    print(f"total {total / 1e6:.1f} MB")
    if failed:
        print("not cached:", ", ".join(failed))
        raise SystemExit(1)


if __name__ == "__main__":
    main()
