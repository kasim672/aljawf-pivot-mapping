# Visual sanity check — UNREVIEWED candidate detections

Source overlays: `maps/checks/ndvi_candidates_<year>.png`
(NDVI with blue candidate outlines) and `maps/quicklook_<year>.png` (RGB).

The planned per-candidate 3-crop-per-year images require re-reading the
rasters, which falls after the 04:18 processing cutoff and the slow-network
constraint. Instead, the full-AOI NDVI+candidate overlays and RGB quicklooks
were inspected directly. Observations (operator visual review):

## 2023 (scene S2B_MSIL2A_20230228T075849, cloud 0.00002%)
- The AOI is unambiguously a dense center-pivot irrigation field: dozens of
  clean circular farms visible in the RGB quicklook. AOI placement is correct.
- Bright-green circles (actively irrigated) are captured well by the NDVI
  detector outlines.
- MANY faint/bare circles in the RGB (fallow or just-tilled pivots) are NOT
  green and are correctly NOT flagged as active candidates. This is expected
  behaviour of an NDVI-greenness detector and is a key reason candidate counts
  differ between years.
- Failure modes seen: (a) a few adjacent circles are merged into one blob where
  the watershed did not split them; (b) some crescent / half-pivot shapes are
  partially captured; (c) small bright non-circular green patches near field
  edges occasionally pass the filters.

## 2019 (scene S2B_MSIL2A_20190222T080939, cloud 0.02%)
- 311 candidates — the most of the three years. The February 2019 scene shows
  broad greenness; the detector flags many partial / lower-circularity shapes.
  Higher count is detector sensitivity to that scene's greenness, NOT a
  validated increase in farms.

## 2025 (scene S2A_MSIL2A_20250316T080021, cloud 0.0002%)
- 144 candidates, the fewest. Mid-March scene; fewer bright-green circles on
  that single date. Again a single-date snapshot, not a validated decline.

## Conclusion
Detector geometry and masking work and align with visible pivots. Counts are
single-date greenness snapshots and MUST be treated as unvalidated. The
year-to-year differences are dominated by scene date / crop phenology and
detector sensitivity, not by confirmed farm gain/loss. Human review in QGIS is
required before any of these numbers are used as results.
