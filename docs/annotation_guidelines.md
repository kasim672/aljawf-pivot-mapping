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

This step is manual and has to be done once before any chips are built or any model is trained. All 175 polygons of `results/review_2023.gpkg` start with `review_status = proposed` and `status = unknown`.

Before you start:

1. Make a backup copy of `results/review_2023.gpkg` outside the repository. Edit one copy only.
2. Cache the reference scene if `data/processed/s2_2023-02-28.tif` does not exist: `python -m src.acquisition.cache_scenes` (about 40 s per scene, 7 MB per scene).

Review:

3. Open QGIS (3.x). Use Layer > Add Layer > Add Vector Layer and select `results/review_2023.gpkg`; choose the layer `candidate_farms`. Its CRS is read from the file.
4. Add the image as context: Layer > Add Layer > Add Raster Layer, select `data/processed/s2_2023-02-28.tif`. In the layer properties (Symbology) choose Multiband colour with red = band 3 (B04), green = band 2 (B03), blue = band 1 (B02), and set the contrast to min/max stretch. For a second view with the near-infrared band, use red = band 4 (B08). `maps/quicklook_2023.png` is only a picture without coordinates and cannot be used for editing.
5. Set the polygon layer to outline-only symbology so that the image remains visible. Open the attribute table (F6).
6. Toggle editing on the polygon layer (pencil icon).
7. For each polygon, in the order of `farm_id`, look at the image and fill in these fields:
   - `review_status`: `accepted` if the polygon is a pivot and its outline is correct; `edited` if it is a pivot and you corrected the outline (use the Vertex tool); `rejected` if it is not a pivot (do not delete it, the record is needed to compute the detector precision). The value `proposed` must not remain on any polygon.
   - `status`: `active`, `fallow` or `partial` as defined above. Use `unknown` only for polygons under cloud or shadow. The chip builder turns every accepted or edited polygon with `status = unknown` into ignore pixels, so a polygon left at the default `unknown` contributes no positive label.
   - `reviewer`: your initials. `notes`: free text, for example `cloud` or `half circle`.
8. Add pivots that the detector missed: Edit > Add Polygon Feature (or a circle from Vector > Geoprocessing tools after placing a centre point), draw the full circular footprint, then set `farm_id` to a new value such as `AJ2023-M001`, `source = manual`, `review_status = accepted`, `status` and `reviewer`.
9. Save the layer edits (Save Layer Edits) and toggle editing off. Check in the attribute table that sorting by `review_status` shows no `proposed` row (a filter `"review_status" = 'proposed'` returns 0 features).
10. Copy the edited file back to `results/review_2023.gpkg` only if you intend to publish the labels; otherwise keep it elsewhere and pass it with `--gpkg`.

After the review:

11. Run `python -m src.segmentation.build_chips --gpkg results/review_2023.gpkg --scene data/processed/s2_2023-02-28.tif --out data/chips`. While any polygon is still `proposed`, the script stops with exit code 2 and the message that the review is not finished. It writes `data/chips/manifest.json`; check the number of farms in the test set there (the target is at least 15 % of the accepted farms) before training.
12. The detector precision is the number of `accepted` and `edited` polygons divided by the number of reviewed candidates. The number of manual additions (`source = manual`) is the count of pivots the detector missed. Record both, the reviewer and the review time in `docs/data_card.md`.

## Time estimate

- 175 candidates at 20 to 40 s each (classify and fix the outline) take 58 to 117 min. Missed pivots, outline fixes and a second pass add about 2 h. Plan 3 to 4 h for the reference year 2023. These figures are estimates, not measurements.
- Reviewing all seven years is a multi-day effort; this repository uses 2023 only.
- There is one reviewer, so no inter-annotator agreement can be reported.
