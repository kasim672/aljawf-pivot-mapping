"""Segmentation metrics: pixel-level (IoU, Dice, precision, recall) and
object-level (farm precision/recall at IoU >= 0.5 via greedy matching).

Pure numpy so they are unit tested on synthetic masks.
"""
from __future__ import annotations

import numpy as np
from scipy import ndimage as ndi


def _binarize(x, thresh=0.5):
    return (np.asarray(x) >= thresh).astype(np.uint8)


def pixel_metrics(pred, target, thresh=0.5, eps=1e-7):
    """Return dict with iou, dice, precision, recall at pixel level."""
    p = _binarize(pred, thresh).ravel()
    t = _binarize(target, 0.5).ravel()
    tp = float(np.sum((p == 1) & (t == 1)))
    fp = float(np.sum((p == 1) & (t == 0)))
    fn = float(np.sum((p == 0) & (t == 1)))
    union = tp + fp + fn
    iou = tp / (union + eps)
    dice = 2 * tp / (2 * tp + fp + fn + eps)
    precision = tp / (tp + fp + eps)
    recall = tp / (tp + fn + eps)
    return {
        "iou": float(iou),
        "dice": float(dice),
        "precision": float(precision),
        "recall": float(recall),
        "tp": tp,
        "fp": fp,
        "fn": fn,
    }


def _objects(mask, thresh=0.5):
    """Label connected components of a binary mask."""
    b = _binarize(mask, thresh)
    labels, n = ndi.label(b)
    return labels, n


def _pair_iou(mask_a, mask_b):
    inter = np.sum(mask_a & mask_b)
    union = np.sum(mask_a | mask_b)
    return inter / union if union else 0.0


def object_metrics(pred, target, iou_thresh=0.5, pred_thresh=0.5):
    """Object-level (farm-level) precision/recall via greedy IoU matching.

    A predicted object is a true positive if it matches a target object with
    IoU >= iou_thresh (each target used at most once). Returns dict with
    precision, recall, f1, n_pred, n_true, tp.
    """
    pred_lbl, n_pred = _objects(pred, pred_thresh)
    true_lbl, n_true = _objects(target, 0.5)

    true_masks = [(true_lbl == i) for i in range(1, n_true + 1)]
    matched_true = set()
    tp = 0
    for pi in range(1, n_pred + 1):
        pmask = pred_lbl == pi
        best_iou, best_j = 0.0, -1
        for j, tmask in enumerate(true_masks):
            if j in matched_true:
                continue
            iou = _pair_iou(pmask, tmask)
            if iou > best_iou:
                best_iou, best_j = iou, j
        if best_iou >= iou_thresh and best_j >= 0:
            tp += 1
            matched_true.add(best_j)
    fp = n_pred - tp
    fn = n_true - tp
    eps = 1e-7
    precision = tp / (tp + fp + eps)
    recall = tp / (tp + fn + eps)
    f1 = 2 * precision * recall / (precision + recall + eps)
    return {
        "precision": float(precision),
        "recall": float(recall),
        "f1": float(f1),
        "n_pred": int(n_pred),
        "n_true": int(n_true),
        "tp": int(tp),
    }
