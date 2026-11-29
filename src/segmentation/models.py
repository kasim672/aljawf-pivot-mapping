"""Segmentation model builders: U-Net (SMP, resnet34, 6-band) and SegFormer.

6 input bands = B02,B03,B04,B08,B11,B12 (SCL used only for masking, not input).
"""
from __future__ import annotations

N_BANDS = 6
N_CLASSES = 1  # binary: pivot vs background


def build_unet(in_channels: int = N_BANDS, classes: int = N_CLASSES):
    """U-Net with a ResNet-34 encoder. Encoder weights None by default because
    ImageNet weights assume 3 channels; a 6-band encoder is trained from scratch
    (documented limitation). Set encoder_weights='imagenet' + in_channels=3 if
    using RGB only."""
    import segmentation_models_pytorch as smp

    return smp.Unet(
        encoder_name="resnet34",
        encoder_weights=None,
        in_channels=in_channels,
        classes=classes,
        activation=None,  # raw logits; use BCEWithLogitsLoss
    )


def build_segformer(in_channels: int = N_BANDS, num_labels: int = 2, variant: str = "b0"):
    """SegFormer (MiT-b0) from transformers, adapted to 6 input channels.

    Returns the model or raises if transformers is unavailable. We replace the
    first patch-embedding conv to accept 6 channels (random init).
    """
    import torch
    import torch.nn as nn
    from transformers import SegformerConfig, SegformerForSemanticSegmentation

    if variant == "b0":
        arch = dict(depths=[2, 2, 2, 2], hidden_sizes=[32, 64, 160, 256], decoder_hidden_size=256)
    elif variant == "b2":
        arch = dict(depths=[3, 4, 6, 3], hidden_sizes=[64, 128, 320, 512], decoder_hidden_size=768)
    else:
        raise ValueError(f"unknown SegFormer variant: {variant}")
    cfg = SegformerConfig(
        num_channels=in_channels,
        num_labels=num_labels,
        num_encoder_blocks=4,
        **arch,
    )
    model = SegformerForSemanticSegmentation(cfg)
    return model
