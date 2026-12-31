"""Train a U-Net (resnet34) or SegFormer (b0, b2) on chips from `build_chips.py`.

Loss: binary cross-entropy on the pivot logit, pixels with mask 255 excluded,
optional positive-class weight (`--pos-weight 5` or `auto`). AMP on CUDA.
Model selection uses the validation IoU only (pixel counts summed over the
validation chips). After the last step the best checkpoint is evaluated on the
validation split with farm-level metrics and once on the test split.

Weights go to `<checkpoint-dir>/<model>_<variant>_seed<seed>/best.pt` and logs and
metrics to `<output-dir>/<model>_<variant>_seed<seed>/`.

Usage (GPU, see PRIVATE plan for the lock command):
    python -m src.segmentation.train --model unet --batch-size 16 --steps 3000 --seed 0
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys
import time

import numpy as np

from src.segmentation.data import (IGNORE, auto_pos_weight, band_stats, load_chips,
                                   sample_batch)
from src.segmentation.evaluate import evaluate_split, predict_probs, score
from src.segmentation.runtime import (DEFAULT_VARIANT, MODEL_KINDS, build_model, foreground_logit,
                                      run_tag, save_checkpoint)


def masked_bce(logit, target, pos_weight: float = 1.0):
    """Mean BCE over labelled pixels. `logit` B x 1 x H x W, `target` B x H x W uint8."""
    import torch
    import torch.nn.functional as F

    t = target.unsqueeze(1)
    valid = (t != IGNORE).float()
    y = (t == 1).float()
    loss = F.binary_cross_entropy_with_logits(logit.float(), y, reduction="none")
    weight = (1.0 + (pos_weight - 1.0) * y) * valid
    return (loss * weight).sum() / valid.sum().clamp(min=1.0)


def cosine_lr(step: int, steps: int, base: float, warmup: int) -> float:
    if step < warmup:
        return base * (step + 1) / max(warmup, 1)
    prog = (step - warmup) / max(steps - warmup, 1)
    return base * 0.5 * (1.0 + math.cos(math.pi * min(prog, 1.0)))


def validate(model, kind, val_chips, mean, std, device, batch_size, amp, farm_level=False):
    probs = predict_probs(model, kind, val_chips, mean, std, device, batch_size, amp)
    return score(probs, np.stack([c.mask for c in val_chips]), farm_level=farm_level)


def train(args) -> dict:
    import torch

    if args.model == "unet" and args.crop % 32:
        raise ValueError("--crop must be a multiple of 32 for the U-Net")
    device = args.device or ("cuda" if torch.cuda.is_available() else "cpu")
    amp = (not args.no_amp) and device.startswith("cuda")
    variant = args.variant or DEFAULT_VARIANT[args.model]
    tag = f"{run_tag(args.model, variant)}_seed{args.seed}"
    ckpt_path = os.path.join(args.checkpoint_dir, tag, "best.pt")
    run_dir = os.path.join(args.output_dir, tag)
    os.makedirs(run_dir, exist_ok=True)

    rng = np.random.default_rng(args.seed)
    torch.manual_seed(args.seed)
    train_chips = load_chips(args.data_dir, "train")
    val_chips = load_chips(args.data_dir, "val")
    mean, std = band_stats(train_chips)
    pos_weight = auto_pos_weight(train_chips) if args.pos_weight == "auto" else float(args.pos_weight)

    model = build_model(args.model, variant).to(device)
    opt = torch.optim.AdamW(model.parameters(), lr=args.lr, weight_decay=args.weight_decay)
    scaler = torch.amp.GradScaler("cuda", enabled=amp)
    warmup = max(1, int(0.05 * args.steps))
    config = {**vars(args), "variant": variant, "device": device, "amp": amp,
              "pos_weight_used": pos_weight, "n_train_chips": len(train_chips),
              "n_val_chips": len(val_chips), "band_mean": mean.tolist(), "band_std": std.tolist(),
              "n_parameters": int(sum(p.numel() for p in model.parameters()))}
    with open(os.path.join(run_dir, "config.json"), "w") as fh:
        json.dump(config, fh, indent=2)

    best_iou, best_step, t0 = -1.0, -1, time.time()
    log = open(os.path.join(run_dir, "log.jsonl"), "w")
    for step in range(args.steps):
        for group in opt.param_groups:
            group["lr"] = cosine_lr(step, args.steps, args.lr, warmup)
        model.train()
        x, y = sample_batch(train_chips, rng, args.batch_size, args.crop, mean, std)
        x, y = torch.from_numpy(x).to(device), torch.from_numpy(y).to(device)
        with torch.autocast(device_type="cuda", dtype=torch.float16, enabled=amp):
            logit = foreground_logit(model, args.model, x)
        loss = masked_bce(logit, y, pos_weight)
        opt.zero_grad(set_to_none=True)
        scaler.scale(loss).backward()
        scaler.step(opt)
        scaler.update()
        record = {"step": step + 1, "loss": float(loss.item()), "seconds": time.time() - t0}
        last = step + 1 == args.steps
        if (step + 1) % args.val_every == 0 or last:
            val = validate(model, args.model, val_chips, mean, std, device, args.batch_size, amp)
            record["val_iou"] = val["pixel"]["iou"]
            if val["pixel"]["iou"] > best_iou:
                best_iou, best_step = val["pixel"]["iou"], step + 1
                save_checkpoint(ckpt_path, model, args.model, variant, mean, std,
                                {"step": best_step, "val_iou": best_iou, "seed": args.seed})
        log.write(json.dumps(record) + "\n")
        log.flush()
        if (step + 1) % max(args.val_every, 1) == 0:
            print(record, flush=True)
    log.close()

    summary = {"run": tag, "best_step": best_step, "best_val_iou": best_iou,
               "checkpoint": os.path.abspath(ckpt_path), "train_seconds": time.time() - t0}
    val_final = evaluate_split(ckpt_path, "val", args.data_dir, run_dir, device, amp=amp)
    summary["val_pixel"], summary["val_farm"] = val_final["pixel"], val_final["farm"]
    if not args.skip_test:
        test = evaluate_split(ckpt_path, "test", args.data_dir, run_dir, device, amp=amp)
        summary["test_pixel"], summary["test_farm"] = test["pixel"], test["farm"]
    with open(os.path.join(run_dir, "summary.json"), "w") as fh:
        json.dump(summary, fh, indent=2)
    return summary


def parse_args(argv=None):
    ap = argparse.ArgumentParser(description="Train a segmentation model on pivot chips")
    ap.add_argument("--model", choices=MODEL_KINDS, required=True)
    ap.add_argument("--variant", default=None, help="segformer: b0 or b2; unet: resnet34")
    ap.add_argument("--data-dir", default="data/chips")
    ap.add_argument("--checkpoint-dir", default="checkpoints",
                    help="folder for best.pt (default checkpoints/, git-ignored)")
    ap.add_argument("--output-dir", default="results/runs",
                    help="folder for config, log and metrics of the run")
    ap.add_argument("--steps", type=int, default=3000)
    ap.add_argument("--batch-size", type=int, default=16)
    ap.add_argument("--crop", type=int, default=256)
    ap.add_argument("--lr", type=float, default=1e-3)
    ap.add_argument("--weight-decay", type=float, default=1e-2)
    ap.add_argument("--pos-weight", default="1.0", help="positive-class weight or 'auto'")
    ap.add_argument("--val-every", type=int, default=100)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--device", default=None)
    ap.add_argument("--no-amp", action="store_true")
    ap.add_argument("--skip-test", action="store_true", help="do not evaluate the test split")
    return ap.parse_args(argv)


if __name__ == "__main__":
    print(json.dumps(train(parse_args()), indent=2))
    sys.exit(0)
