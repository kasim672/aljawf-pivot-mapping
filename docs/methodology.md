# Methodology — Al-Jawf center-pivot mapping 

Every number quoted anywhere in this repo comes from a command that was run,
with its output saved under `results/`. Candidate polygons are UNREVIEWED
detector output, never ground truth. This document states the method, the
thresholds, and the memory discipline used (about 3 GB of free RAM and no swap during the original runs).

## 1. Study area and data

- AOI: about 10 x 10 km centred 30.00 N, 38.25 E (`configs/aoi.geojson`).
  This is the central zone where Lopez Valencia et al. (2020, HESS) report the
  largest Al-Jawf fields (lit review Sect. 4.2). It is a small part of the full
  Al-Jawf agricultural region (29-32 N, 36-41 E).
- Source: Microsoft Planetary Computer STAC, collection `sentinel-2-l2a`.
- Tile: MGRS 37RDP, UTM zone 37N, EPSG:32637 (verified at runtime, printed in
  `results/detect_summary_*.json`).
- Availability: 1207 scenes over 2019-2025 (`data/availability.csv`), Feb-Apr
  coverage every year.

## 2. Crop-calendar window (why Feb-Apr)

From `docs/literature_review.md`, read from Lopez Valencia et al. (2020) Sect.
4.2 / Fig. 9: seasonal pivots are most irrigated February-May; January and
December are the most inactive months; the fewest inactive perennial fields are
in March. The detection window is therefore **1 February - 30 April**. January
is excluded because it is the lowest-activity month. This is a partially
validated assumption: the months come from the cited paper; the exact scene
dates are chosen only by cloud cover.

## 3. Radiometric and cloud handling

- Processing baseline >= 04.00 (effective 2022-01-25) carries a +1000 DN BOA
  offset; it is removed per scene (`src/preprocessing/s2_corrections.py`,
  unit tested). Verified per-scene: 2019-2021 scenes are baseline 02.12
  (no offset); 2022-2025 scenes are baseline 04.00-05.11 (offset applied).
  See the `offset_applied` column in `results/multiscene_per_scene.json`.
- SCL classes dropped: 3 (cloud shadow), 8 (cloud medium), 9 (cloud high),
  10 (thin cirrus). Bright bare-desert classes are kept to avoid over-masking.
  The chosen Feb-Apr scenes are near cloud-free: valid-pixel fraction is 1.000
  for all but one scene (2025-03-19 at 0.993).

## 4. Classical candidate detector (`src/annotation/proposals.py`)

NDVI = (B08 - B04) / (B08 + B04). Pipeline:
1. NDVI >= 0.30 vegetation mask (ASSUMPTION; sand is typically NDVI < 0.15).
2. Morphological close (1 px), fill holes < 50 px, drop objects < 300 px.
3. Distance-transform watershed to split touching circles.
4. Keep regions with area 300-50000 px (about 3-500 ha) and circularity
   4*pi*A/P^2 >= 0.55 (keeps partial/half pivots, rejects linear fields).

All thresholds live in `CandidateConfig` and are justified inline. Detector
geometry (circle area in UTM, circularity, watershed split) is unit tested
against synthetic shapes.

## 5. Within-season uncertainty

`src/acquisition/multiscene_detect.py` runs the detector on the **3 least-cloudy
Feb-Apr scenes of every year 2019-2025**. For each year it reports the median
and the min-max of candidate count and area over the 3 scenes, plus every
per-scene value (`results/annual_summary_multiscene.csv`,
`results/multiscene_per_scene.json`). This replaces a single-date
point per year with a within-season spread, so single-scene noise is visible rather than
hidden. The earlier single-scene numbers are kept in `results/annual_summary.csv` and labelled "first run".

Scene selection rules (added after review of the first multi-scene run):
- **Deduplicate by acquisition.** The same sensing (for example 2022-03-28) can
  be listed twice under two processing baselines (04.00 and 05.10). The key is
  the first five `_`-separated fields of the scene id; the newest processing
  is kept (`dedupe_by_acquisition`, tested in `tests/test_multiscene_dedupe.py`).
  The first run had counted 2022-03-28 twice. After deduplication the third 2022
  scene is 2022-02-08.
- **Coverage rule.** A scene needs a valid-pixel fraction >= 0.95, where
  no-data (SCL 0 or NaN reflectance) counts as invalid. 2025-03-19 has a valid
  fraction of 0.582 under this definition (see `results/multiscene_excluded.json`).
  It is a partial acquisition: its NDVI array is NaN in 416,416 of 1,015,050
  pixels, all south of row 390. The first version of the code counted no-data as
  valid, which reported 0.9926 and hid this. It gave 73 candidates, about half of
  the 143-144 on 2025-03-12 and 2025-03-16, because half the AOI was empty, not
  because pivots vanished. It is excluded by the rule and the next-least-cloudy
  scene (2025-03-02) is used. The NaN counts were measured interactively on the cached array before the cache for this excluded scene was deleted; only the valid fraction (0.5824) and exclusion reason are saved in `results/multiscene_excluded.json`.
- The stricter valid-fraction definition was run for 2022 and 2025 only. For
  2019-2021 and 2023-2024 the cached NDVI arrays contain no NaN
  (`results/cache_nodata_check.json`), so no scene there has an empty-swath
  problem; their stored `valid_fraction` values still use the old definition.

Memory discipline: one scene loaded at a time; only B04, B08, SCL loaded (plus
B02/B03 once per year for the quicklook); each scene's NDVI array cached to
`data/cache/*.npz` (gitignored) so later steps reuse it with no network.

## 6. Threshold sensitivity

`src/temporal_analysis/sensitivity.py` reruns the detector on the cached
least-cloudy scene per year over a 3 x 3 grid: NDVI threshold in {0.25, 0.30,
0.35} (chosen +/- 0.05) and circularity in {0.45, 0.55, 0.65} (chosen +/- 0.10).
Output `results/sensitivity.csv`, figure `figures/sensitivity.png`, summary
`results/sensitivity_note.txt`. This quantifies how much of the year-to-year
trend could be method choice.

## 7. Pivot trajectories (UNVALIDATED)

`src/temporal_analysis/trajectories.py` builds persistent pivot ids across
2019-2025 from the least-cloudy accepted scene of each year. Candidate centroids
are converted to UTM and matched year-to-year by greedy nearest neighbour within
**300 m**. Classes are censoring-aware, because nothing can be "new" in 2019 and
nothing can be confirmed "abandoned" in 2025:
- persistent: present in >= 70 % of the 7 years;
- short_lived: present in <= 2 years (not classifiable, includes noise);
- new: first seen in 2021 or later, seen >= 3 years, present in 2025;
- abandoned: first seen in 2019, seen >= 3 years, last seen in 2023 or earlier;
- intermittent: everything else.
The first version labelled any track absent in 2019 and present in 2025 as
"new" (113 in 2025, mostly one-year tracks). Outputs: `results/trajectories.csv`,
`results/trajectory_summary.csv`, `figures/trajectories.png`,
`maps/trajectory_map.png`. These are tracks of UNVALIDATED single-date
candidates and the classes are indicative only. The class rules and cut-offs
(70 %, 3 years, 2021/2023) are ASSUMPTIONS, not tuned.

## 8. Indicative water use (indicative only)

See `docs/results.md` section "Indicative only". The 2015 implied mean applied
depth (5.56 BCM / 2494 km2 = 2.229 m) from Lopez Valencia et al. (2020) is
multiplied by the AOI candidate area per year to produce an order-of-magnitude
volume. It is NOT a measurement; all assumptions are listed in `docs/results.md`
and in `results/water_use_indicative.csv`.

## 9. Segmentation

U-Net (SMP resnet34) and SegFormer code with IoU/Dice/pixel/farm-level metrics
run end-to-end on synthetic data only (`results/seg_synthetic_*.json`). No model
is trained on candidates. Real training is blocked on the human review that
turns candidates into reference labels (`docs/annotation_guidelines.md`).
