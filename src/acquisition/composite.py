"""Build per-year Jan-Mar median composites and annual NDVI p90 layers.

Memory-bounded: loads only the AOI window at 10 m, uses dask (threaded,
chunks 1024), processes one year at a time, writes COG + sidecar + quicklook.
"""
from __future__ import annotations

import json
import os
import sys
import warnings

import numpy as np
import yaml

warnings.filterwarnings("ignore")

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, ROOT)

from src.preprocessing.s2_corrections import (
    BASELINE_THRESHOLD,
    SCL_DROP_DEFAULT,
    parse_baseline,
)

CFG = yaml.safe_load(open(os.path.join(ROOT, "configs", "acquisition.yaml")))
BANDS = CFG["load"]["bands"]
DROP = tuple(CFG["scl"]["drop_classes"])


def _least_cloudy(items, k):
    def cc(it):
        v = it.properties.get("eo:cloud_cover")
        return 999 if v is None else v
    return sorted(items, key=cc)[:k]


def _window_items(items, months):
    out = []
    for it in items:
        dt = it.properties.get("datetime", "")
        if len(dt) >= 7 and int(dt[5:7]) in months:
            out.append(it)
    return out


def load_stack(items, bbox):
    import odc.stac

    ds = odc.stac.load(
        items,
        bands=BANDS,
        bbox=bbox,
        resolution=CFG["load"]["resolution_m"],
        chunks={"x": CFG["load"]["dask_chunks"], "y": CFG["load"]["dask_chunks"]},
        groupby="solar_day",
    )
    return ds


def _offset_correct(ds, items):
    """Subtract 1000 from optical bands for items with baseline >= 04.00.

    odc groups by solar_day; we apply offset per time step by matching the
    item baseline for that date. Conservative: if any item on a date needs the
    offset we apply it (dates are homogeneous in practice).
    """
    import pandas as pd

    # Map date -> needs_offset
    date_off = {}
    for it in items:
        dt = it.properties.get("datetime", "")[:10]
        b = parse_baseline(it.properties.get("s2:processing_baseline"))
        date_off[dt] = date_off.get(dt, False) or (not np.isnan(b) and b >= BASELINE_THRESHOLD)
    optical = [b for b in BANDS if b != "SCL"]
    times = ds["time"].values
    for i, t in enumerate(times):
        d = str(np.datetime_as_string(t, unit="D"))
        if date_off.get(d, False):
            for b in optical:
                ds[b][i] = (ds[b][i] - 1000).clip(min=0)
    return ds


def build_composite(items, bbox, year, outdir, mapsdir):
    import rioxarray  # noqa: F401
    from dask.diagnostics import ProgressBar

    months = CFG["composite"]["window_months"]
    win = _window_items(items, months)
    chosen = _least_cloudy(win, CFG["composite"]["max_scenes"])
    if not chosen:
        print(f"{year}: no Jan-Mar scenes; skipping composite")
        return None
    ds = load_stack(chosen, bbox)
    ds = _offset_correct(ds, chosen)
    scl = ds["SCL"]
    valid = ~scl.isin(list(DROP))
    optical = [b for b in BANDS if b != "SCL"]
    masked = ds[optical].where(valid)
    with ProgressBar():
        median = masked.median(dim="time", skipna=True).compute()
    # valid pixel fraction (band B04)
    vpf = float(valid.any(dim="time").mean().compute())

    # write COG (scaled DN int16 -> reflectance*10000)
    comp = median.to_array(dim="band")  # (band, y, x)
    comp = comp.rio.write_crs(median.rio.crs)
    tif = os.path.join(outdir, f"composite_{year}.tif")
    comp.rio.to_raster(tif, driver="COG", dtype="int16")
    sidecar = {
        "year": year,
        "type": "jan_mar_median_composite",
        "item_ids": [it.id for it in chosen],
        "dates": [it.properties.get("datetime") for it in chosen],
        "n_scenes": len(chosen),
        "bands": optical,
        "valid_pixel_fraction": vpf,
        "crs": str(median.rio.crs),
        "scl_dropped": list(DROP),
        "offset_applied_to_baseline_ge": BASELINE_THRESHOLD,
    }
    json.dump(sidecar, open(tif.replace(".tif", ".json"), "w"), indent=2)

    # quicklook RGB (B04,B03,B02)
    _quicklook(comp, year, mapsdir)
    print(f"{year}: composite done vpf={vpf:.3f} scenes={len(chosen)}")
    return sidecar


def build_ndvi_p90(items, bbox, year, outdir):
    import rioxarray  # noqa: F401
    from dask.diagnostics import ProgressBar

    # one low-cloud scene per month
    by_month = {}
    for it in items:
        dt = it.properties.get("datetime", "")
        if len(dt) < 7:
            continue
        m = int(dt[5:7])
        cc = it.properties.get("eo:cloud_cover")
        cc = 999 if cc is None else cc
        if m not in by_month or cc < by_month[m][1]:
            by_month[m] = (it, cc)
    chosen = [v[0] for v in by_month.values()]
    if not chosen:
        print(f"{year}: no scenes for NDVI")
        return None
    import odc.stac

    ds = odc.stac.load(
        chosen, bands=["B04", "B08", "SCL"], bbox=bbox,
        resolution=CFG["load"]["resolution_m"],
        chunks={"x": 1024, "y": 1024}, groupby="solar_day",
    )
    ds = _offset_correct(ds, chosen)
    valid = ~ds["SCL"].isin(list(DROP))
    red = ds["B04"].where(valid).astype("float32")
    nir = ds["B08"].where(valid).astype("float32")
    ndvi = (nir - red) / (nir + red)
    with ProgressBar():
        p90 = ndvi.quantile(0.90, dim="time", skipna=True).compute()
    p90 = p90.rio.write_crs(ds.rio.crs)
    tif = os.path.join(outdir, f"ndvi_p90_{year}.tif")
    p90.rio.to_raster(tif, driver="COG", dtype="float32")
    sidecar = {
        "year": year, "type": "ndvi_p90",
        "item_ids": [it.id for it in chosen],
        "dates": [it.properties.get("datetime") for it in chosen],
        "n_scenes": len(chosen), "percentile": 90,
        "crs": str(ds.rio.crs),
    }
    json.dump(sidecar, open(tif.replace(".tif", ".json"), "w"), indent=2)
    print(f"{year}: ndvi_p90 done scenes={len(chosen)}")
    return sidecar


def _quicklook(comp, year, mapsdir):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    band_names = list(comp["band"].values) if "band" in comp.coords else None
    arr = comp.values  # (band,y,x) DN
    def idx(name):
        return band_names.index(name) if band_names and name in band_names else None
    try:
        r = arr[idx("B04")]; g = arr[idx("B03")]; b = arr[idx("B02")]
    except Exception:
        r, g, b = arr[2], arr[1], arr[0]
    rgb = np.dstack([r, g, b]).astype("float32") / 3000.0
    rgb = np.clip(rgb, 0, 1)
    fig, ax = plt.subplots(figsize=(5, 5))
    ax.imshow(rgb)
    ax.set_title(f"Al-Jawf AOI {year} Jan-Mar median (RGB)")
    ax.axis("off")
    fig.savefig(os.path.join(mapsdir, f"quicklook_{year}.png"), dpi=90, bbox_inches="tight")
    plt.close(fig)
