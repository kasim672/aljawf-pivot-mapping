# Annotation guidelines — Al-Jawf center-pivot review

Purpose: turn UNREVIEWED machine candidates (`results/review_2023.gpkg`) into
human-verified reference labels for training and evaluation. Until this review
is done, NO candidate is ground truth.

## Class definitions (set in the `status` field)

- **active** — a center-pivot field with clear crop/greenness on the reference
  image; near-circular, sharp edge, uniform interior texture.
- **fallow** — a recognizable pivot circle (soil track / wheel ruts / faint
  outline) with little or no greenness. The infrastructure exists but the field
  is not actively irrigated on this date.
- **partial / half** — only part of the circle is green (common when a pivot
  arm has watered a sector), or a half/quarter-circle pivot by design. Mark the
  full circle footprint and note the active fraction.

## Shape / edge rules

- Digitize the **full circular footprint**, not just the green part (so active
  vs fallow is a `status` attribute, not a geometry difference).
- For touching circles, split along the visible boundary; do not merge two
  pivots into one polygon.
- Ignore rectangular fields, roads, and natural vegetation — pivots only.

## Cloud / quality rules

- If a candidate sits under cloud or cloud shadow on the reference image, set
  `status = unknown` and note `cloud`. Do not guess.
- If unsure between fallow and bare desert, prefer `fallow` only when a circular
  track is visible; otherwise delete the candidate.

## QGIS review procedure (step by step)

1. Open `results/review_2023.gpkg` (layer `candidate_farms`) in QGIS.
2. Load the RGB quicklook `maps/quicklook_2023.png` or, better, the live
   Planetary Computer / Sentinel-2 basemap for the reference date
   (2023-02-28) as context.
3. Toggle editing on the gpkg layer.
4. For each polygon: set `status` (active/fallow/partial/unknown), fix geometry
   if the circle is off, set `reviewer` = your initials, add `notes`.
5. **Change `review_status` from `proposed` to `accepted`** only after you have
   looked at the farm. Use `rejected` to drop false positives (do not delete;
   keep the record for precision bookkeeping).
6. Add any pivots the detector MISSED (draw new circles, `source = manual`).
7. Save edits. Re-run `src/annotation/split.py` to regenerate train/val/test
   blocks and masks from the reviewed layer.

## Time estimate

- ~150–300 farms. At a steady 20–40 s per farm (classify + minor geometry fix)
  plus adding missed farms, budget **1.5–3 hours** for one reference year.
  Reviewing all seven years is a multi-day effort; start with 2023.
