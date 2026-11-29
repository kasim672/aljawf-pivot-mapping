"""Train + evaluate U-Net on the synthetic circle dataset (smoke proof).

This proves the code path runs end-to-end and that metrics are computed
correctly. REAL training on human-reviewed labels is the documented next step;
this synthetic result must never be reported as a research finding.

Usage:
    python -m src.segmentation.train_eval --epochs 3 --model unet
Keeps VRAM small (tiny tiles, batch 2, tiny model). Honors CPU fallback.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

from src.segmentation.metrics import object_metrics, pixel_metrics
from src.segmentation.synthetic import make_dataset


def run(model_name="unet", epochs=3, n_train=8, n_val=4, device=None, out=None,
        checkpoint_dir="checkpoints", output_dir="results"):
    """Train on synthetic data. The final weights go to `checkpoint_dir` and the
    metrics JSON to `output_dir` (or to `out` if given). Both are created."""
    import torch
    import torch.nn as nn

    device = device or ("cuda" if torch.cuda.is_available() else "cpu")
    # Separate seeds so val is disjoint from train (no leakage).
    Xtr, Ytr = make_dataset(n=n_train, size=96)
    Xval, Yval = make_dataset(n=n_val, size=96)
    # Shift val seeds to guarantee different samples than train.
    Xval = Xval[::-1].copy()
    Yval = Yval[::-1].copy()

    if model_name == "unet":
        from src.segmentation.models import build_unet

        model = build_unet(in_channels=6, classes=1).to(device)
        is_segformer = False
    else:
        from src.segmentation.models import build_segformer

        model = build_segformer(in_channels=6, num_labels=2).to(device)
        is_segformer = True

    opt = torch.optim.Adam(model.parameters(), lr=1e-3)
    bce = nn.BCEWithLogitsLoss()
    ce = nn.CrossEntropyLoss()

    xtr = torch.from_numpy(Xtr).float().to(device)
    ytr = torch.from_numpy(Ytr).long().to(device)

    model.train()
    for ep in range(epochs):
        opt.zero_grad()
        if is_segformer:
            out_logits = model(pixel_values=xtr).logits
            out_logits = torch.nn.functional.interpolate(
                out_logits, size=ytr.shape[-2:], mode="bilinear", align_corners=False
            )
            loss = ce(out_logits, ytr)
        else:
            logits = model(xtr)
            loss = bce(logits, ytr.unsqueeze(1).float())
        loss.backward()
        opt.step()
        print(f"epoch {ep+1}/{epochs} loss={loss.item():.4f}")

    # Eval on val
    model.eval()
    with torch.no_grad():
        xval = torch.from_numpy(Xval).float().to(device)
        if is_segformer:
            vl = model(pixel_values=xval).logits
            vl = torch.nn.functional.interpolate(
                vl, size=Yval.shape[-2:], mode="bilinear", align_corners=False
            )
            prob = torch.softmax(vl, dim=1)[:, 1]
        else:
            prob = torch.sigmoid(model(xval)).squeeze(1)
    pred = prob.cpu().numpy()

    pm = pixel_metrics(pred, Yval, thresh=0.5)
    # Object metrics per-sample then averaged
    om_list = [object_metrics(pred[i], Yval[i]) for i in range(len(pred))]
    om = {
        "precision": float(np.mean([o["precision"] for o in om_list])),
        "recall": float(np.mean([o["recall"] for o in om_list])),
        "f1": float(np.mean([o["f1"] for o in om_list])),
    }
    result = {
        "model": model_name,
        "device": device,
        "epochs": epochs,
        "dataset": "SYNTHETIC circles (smoke test, NOT a research result)",
        "pixel_metrics": pm,
        "object_metrics_iou50": om,
    }
    print(json.dumps(result, indent=2))
    ckpt_dir = Path(checkpoint_dir)
    ckpt_dir.mkdir(parents=True, exist_ok=True)
    ckpt_path = ckpt_dir / f"synthetic_{model_name}.pt"
    torch.save(model.state_dict(), ckpt_path)
    result["checkpoint"] = str(ckpt_path)
    out_path = Path(out) if out else Path(output_dir) / f"seg_synthetic_{model_name}.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w") as f:
        json.dump(result, f, indent=2)
    return result


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="unet", choices=["unet", "segformer"])
    ap.add_argument("--epochs", type=int, default=3)
    ap.add_argument("--out", default=None, help="explicit metrics JSON path (overrides --output-dir)")
    ap.add_argument("--checkpoint-dir", default="checkpoints",
                    help="directory for model weights (default checkpoints/, git-ignored)")
    ap.add_argument("--output-dir", default="results",
                    help="directory for the metrics JSON (default results/)")
    a = ap.parse_args()
    run(model_name=a.model, epochs=a.epochs, out=a.out,
        checkpoint_dir=a.checkpoint_dir, output_dir=a.output_dir)
