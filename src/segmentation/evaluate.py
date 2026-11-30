"""Evaluate a trained checkpoint on the chips of one split.

Pixel metrics (IoU, Dice, precision, recall) are computed from pixel counts
summed over all chips of the split, ignoring pixels with mask 255. Farm-level
precision and recall use connected components of the thresholded probability and
of the mask, matched one-to-one at IoU >= 0.5 (`object_metrics`), with counts
summed over chips.

The test split is meant to be evaluated once. `evaluate_split` refuses to
overwrite an existing `test_metrics.json` unless `allow_retest` is set, and the
re-run is then marked in the output.

Usage:
    python -m src.segmentation.evaluate --checkpoint checkpoints/unet_resnet34_seed0/best.pt \
        --split val --output-dir runs/unet_resnet34_seed0
"""
from __future__ import annotations

import argparse
import json
import os
import sys

import numpy as np
from scipy import ndimage as ndi

from src.segmentation.data import IGNORE, load_chips, normalise
from src.segmentation.metrics import object_metrics, pixel_metrics

THRESHOLD = 0.5
MIN_AREA_PX = 50


def remove_small(binary: np.ndarray, min_area_px: int) -> np.ndarray:
    """Drop connected components smaller than `min_area_px` pixels."""
    if min_area_px <= 1:
        return binary.astype("uint8")
    labels, n = ndi.label(binary)
    if n == 0:
        return binary.astype("uint8")
    sizes = np.bincount(labels.ravel())
    keep = sizes >= min_area_px
    keep[0] = False
    return keep[labels].astype("uint8")


def score(probs, masks, threshold: float = THRESHOLD, min_area_px: int = MIN_AREA_PX,
          farm_level: bool = True) -> dict:
    """Metrics from probabilities N x H x W and masks N x H x W (0, 1, 255)."""
    probs, masks = np.asarray(probs), np.asarray(masks)
    valid = masks != IGNORE
    if not valid.any():
        raise ValueError("every pixel is ignore; nothing to evaluate")
    binary = np.stack([remove_small(p >= threshold, min_area_px) for p in probs])
    pm = pixel_metrics(binary[valid], (masks[valid] == 1).astype("uint8"), thresh=0.5)
    result = {"pixel": pm, "threshold": threshold, "min_area_px": min_area_px,
              "n_chips": int(len(probs)), "n_valid_px": int(valid.sum())}
    if farm_level:
        tp = n_pred = n_true = 0
        for b, m, v in zip(binary, masks, valid):
            om = object_metrics(np.where(v, b, 0), np.where(v, m == 1, 0).astype("uint8"), 0.5)
            tp, n_pred, n_true = tp + om["tp"], n_pred + om["n_pred"], n_true + om["n_true"]
        prec = tp / n_pred if n_pred else 0.0
        rec = tp / n_true if n_true else 0.0
        f1 = 2 * prec * rec / (prec + rec) if prec + rec else 0.0
        result["farm"] = {"iou_threshold": 0.5, "tp": tp, "n_pred": n_pred, "n_true": n_true,
                          "precision": prec, "recall": rec, "f1": f1}
    return result


def predict_probs(model, kind: str, chips, mean, std, device: str, batch_size: int = 8,
                  amp: bool = False) -> np.ndarray:
    """Pivot probability for each chip, N x H x W float32 (no test-time augmentation)."""
    import torch

    from src.segmentation.runtime import foreground_logit

    model.eval()
    out = []
    with torch.no_grad():
        for i in range(0, len(chips), batch_size):
            x = np.stack([normalise(c.image, mean, std) for c in chips[i:i + batch_size]])
            x = torch.from_numpy(x).to(device)
            with torch.autocast(device_type="cuda", dtype=torch.float16,
                                enabled=amp and device.startswith("cuda")):
                logit = foreground_logit(model, kind, x)
            out.append(torch.sigmoid(logit.float()).squeeze(1).cpu().numpy())
    return np.concatenate(out)


def evaluate_split(checkpoint: str, split: str, data_dir: str, output_dir: str,
                   device: str | None = None, allow_retest: bool = False,
                   batch_size: int = 8, amp: bool = False, farm_level: bool = True) -> dict:
    import torch

    from src.segmentation.runtime import load_checkpoint

    device = device or ("cuda" if torch.cuda.is_available() else "cpu")
    out_path = os.path.join(output_dir, f"{split}_metrics.json")
    retest = False
    if split == "test" and os.path.exists(out_path):
        if not allow_retest:
            raise FileExistsError(f"{out_path} exists: the test split is evaluated once. "
                                  "Pass --allow-retest to repeat it; the repeat is recorded.")
        retest = True
    model, meta = load_checkpoint(checkpoint, device)
    chips = load_chips(data_dir, split)
    probs = predict_probs(model, meta["kind"], chips, meta["mean"], meta["std"], device,
                          batch_size, amp)
    result = score(probs, np.stack([c.mask for c in chips]), farm_level=farm_level)
    result.update({"split": split, "checkpoint": os.path.abspath(checkpoint), "model": meta["kind"],
                   "variant": meta["variant"], "chips": [c.name for c in chips],
                   "retest": retest})
    os.makedirs(output_dir, exist_ok=True)
    with open(out_path, "w") as fh:
        json.dump(result, fh, indent=2)
    return result


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Evaluate a checkpoint on one chip split")
    ap.add_argument("--checkpoint", required=True)
    ap.add_argument("--split", choices=("val", "test"), default="val")
    ap.add_argument("--data-dir", default="data/chips")
    ap.add_argument("--output-dir", required=True, help="folder for <split>_metrics.json")
    ap.add_argument("--batch-size", type=int, default=8)
    ap.add_argument("--amp", action="store_true")
    ap.add_argument("--allow-retest", action="store_true")
    a = ap.parse_args(argv)
    try:
        res = evaluate_split(a.checkpoint, a.split, a.data_dir, a.output_dir,
                             allow_retest=a.allow_retest, batch_size=a.batch_size, amp=a.amp)
    except (FileExistsError, FileNotFoundError, ValueError) as err:
        print(f"refused: {err}", file=sys.stderr)
        return 2
    print(json.dumps({k: res[k] for k in ("split", "pixel", "farm")}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
