"""Model construction, forward pass and checkpoint I/O shared by training,
evaluation and inference."""
from __future__ import annotations

import os

import numpy as np

MODEL_KINDS = ("unet", "segformer")
DEFAULT_VARIANT = {"unet": "resnet34", "segformer": "b0"}


def run_tag(kind: str, variant: str) -> str:
    return f"{kind}_{variant}"


def build_model(kind: str, variant: str | None = None):
    """Return a randomly initialised 6-band model. Variants: unet resnet34;
    segformer b0 or b2."""
    from src.segmentation.models import build_segformer, build_unet

    variant = variant or DEFAULT_VARIANT[kind]
    if kind == "unet":
        if variant != "resnet34":
            raise ValueError("the U-Net is defined with the resnet34 encoder only")
        return build_unet()
    if kind == "segformer":
        return build_segformer(variant=variant)
    raise ValueError(f"unknown model kind {kind!r}; expected one of {MODEL_KINDS}")


def foreground_logit(model, kind: str, x):
    """Logit of the pivot class, shape B x 1 x H x W.

    The U-Net has one output channel. SegFormer has two (background, pivot) at
    1/4 resolution; they are upsampled and reduced to logit(pivot) - logit(background),
    which equals the logit of the two-class softmax probability.
    """
    import torch.nn.functional as F

    if kind == "unet":
        return model(x)
    out = model(pixel_values=x).logits
    out = F.interpolate(out, size=x.shape[-2:], mode="bilinear", align_corners=False)
    return out[:, 1:2] - out[:, 0:1]


def save_checkpoint(path: str, model, kind: str, variant: str, mean, std, extra: dict) -> None:
    import torch

    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    torch.save({"kind": kind, "variant": variant, "mean": np.asarray(mean).tolist(),
                "std": np.asarray(std).tolist(), "state_dict": model.state_dict(),
                "extra": extra}, path)


def load_checkpoint(path: str, device: str = "cpu"):
    """Return (model in eval mode, meta dict with kind, variant, mean, std, extra)."""
    import torch

    ckpt = torch.load(path, map_location=device, weights_only=False)
    model = build_model(ckpt["kind"], ckpt["variant"])
    model.load_state_dict(ckpt["state_dict"])
    model.to(device).eval()
    meta = {"kind": ckpt["kind"], "variant": ckpt["variant"],
            "mean": np.asarray(ckpt["mean"], "float32"), "std": np.asarray(ckpt["std"], "float32"),
            "extra": ckpt.get("extra", {})}
    return model, meta
