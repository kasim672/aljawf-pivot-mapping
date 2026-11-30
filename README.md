# Al-Jawf center-pivot mapping with Sentinel-2 (2019-2025)

[![tests](https://github.com/kasim672/aljawf-pivot-mapping/actions/workflows/tests.yml/badge.svg)](https://github.com/kasim672/aljawf-pivot-mapping/actions/workflows/tests.yml)
![licence MIT](https://img.shields.io/badge/licence-MIT-blue) ![python 3.11](https://img.shields.io/badge/python-3.11-blue) ![status: partial results, labels not reviewed](https://img.shields.io/badge/status-partial%20results%2C%20labels%20not%20reviewed-orange)

This repository measures how stable a transparent NDVI-based center-pivot detector is on Sentinel-2 scenes of Al-Jawf, Saudi Arabia, for 2019-2025. Counts from three scenes of one season differ by up to a factor of 1.92, and changing the NDVI threshold changes one scene's count by 45 to 124, so a single count cannot show a trend. The 175 candidate polygons of 2023 are packaged for a manual review in QGIS, which has not been done yet. Segmentation training (U-Net and SegFormer) waits for that review; the segmentation code has run on synthetic data only.

## At a glance

| Item | Value |
|---|---|
| Research question | How stable is the count of an NDVI candidate detector across scenes of one season and across threshold choices? |
| Data | Sentinel-2 L2A, MGRS tile 37RDP, 10 x 10 km area, 1,207 scenes listed, 21 processed (3 per year, February-April) |
| Methods | NDVI threshold, morphology, watershed, circularity filter; threshold grid; centroid trajectories; U-Net and SegFormer code (synthetic data only) |
| Status | Detector results done; candidate polygons await manual review in QGIS; no model trained on real labels; no accuracy reported |
| Hardware used | NVIDIA RTX 4060 (8 GB VRAM), 15 GB RAM, 16 CPU cores; detection stages use CPU and network only |

![overview](figures/overview.png)

Overview figure: candidate counts and areas per year and scene, unreviewed detector output.

## Contents

- [Quick start](#quick-start)
- [Abstract](#abstract) and [Key results](#key-results)
- [Motivation](#motivation), [Contributions](#contributions)
- [Study area and data](#study-area-and-data), [Methods](#methods)
- [Results and discussion](#results-and-discussion), [Indicative water-use estimate](#indicative-water-use-estimate)
- [Validity and limitations](#validity-and-limitations), [Reproducibility](#reproducibility)
- [Repository structure](#repository-structure), [Planned work](#planned-work)
- [Citation](#citation), [Acknowledgements](#acknowledgements), [Licence](#licence)

## Quick start

```bash
git clone https://github.com/kasim672/aljawf-pivot-mapping.git
cd aljawf-pivot-mapping
python3.11 -m venv .venv && source .venv/bin/activate
pip install torch --index-url https://download.pytorch.org/whl/cu128   # CUDA build; needed only for segmentation
pip install -r requirements.txt
python src/acquisition/fetch.py                  # data: STAC availability table (needs network)
python -m pytest -q -p no:cacheprovider          # tests
python -m src.acquisition.multiscene_detect      # first experiment: 21 scenes, about 1-2 min per scene
```

`requirements.txt` pins `torch==2.11.0+cu128`; install it from the PyTorch wheel index as above, or skip PyTorch if you only need the detector. Segmentation training needs reviewed labels first (see [Planned work](#planned-work)).

## Abstract

Groundwater-fed center-pivot irrigation in Al-Jawf, Saudi Arabia, is often summarised by a count of active fields, but the stability of such counts under ordinary Sentinel-2 acquisition and method choices is rarely reported. This repository asks how stable a transparent NDVI-based candidate detector is across scenes and thresholds. The data are Sentinel-2 L2A scenes of a 10 x 10 km area in MGRS tile 37RDP from the Microsoft Planetary Computer: 1,207 scenes were listed for 2019-2025 and 21 February-April scenes (3 per year) were processed. The detector applies an NDVI threshold, morphology, a watershed split and a circularity filter. Counts from three scenes of the same season differ by up to a factor of 1.92 (162, 202 and 311 candidates in 2019), and varying the NDVI threshold (0.25-0.35) and circularity cut (0.45-0.65) changes the count of one scene by 45 to 124 candidates, while the change in the default-setting count from 2019 to 2025 is -18. A count from this detector therefore cannot separate a trend from method and acquisition-date effects. No reference labels have been reviewed yet: the 175 candidate polygons of 2023 are packaged for review in QGIS, and the U-Net and SegFormer code has been run on synthetic data only.

## Key results

All values are unreviewed detector output. No accuracy is reported because no reference labels exist.

| Quantity | Value | Source |
|---|---|---|
| Scenes listed / processed | 1,207 / 21 | `data/availability.csv`, `results/multiscene_per_scene.json` |
| Largest within-season ratio of counts | 311 / 162 = 1.92 (2019, scenes 47 days apart) | `results/annual_summary_multiscene.csv` |
| Yearly median count, range over years | 143 (2025) to 202 (2019) | `results/annual_summary_multiscene.csv` |
| Count range over 9 threshold settings, one scene | 45 (2025) to 124 (2019) | `results/sensitivity.csv` |
| Default-setting count change 2019 to 2025 | 144 - 162 = -18 | `results/sensitivity_note.txt` |
| Centroid tracks / present in at most 2 of 7 years / in at least 5 | 504 / 330 / 69 | `results/trajectories.csv` |
| Candidate polygons in the review package (2023) | 175, none reviewed | `results/review_2023.gpkg` |

## Motivation

Lopez Valencia et al. (2020) estimated that more than 90 % of agriculture in Al Jawf is irrigated from groundwater through center pivots, and mapped 5,567 fields covering 2,494 km2 for 2015 with Landsat 8, together with an abstraction of 5.56 billion m3 for the region (HESS 24, 5251-5277, DOI 10.5194/hess-24-5251-2020). Li et al. (2023, Remote Sensing 15(3), 731) place national agricultural development in Saudi Arabia in a 1990-2021 trajectory. A count or area of active pivots is therefore a first proxy for groundwater demand, but it is only useful for monitoring if the number is stable under the choices that a mapper makes: acquisition date within the growing season, vegetation threshold and shape filter. Any reported change over years needs an uncertainty estimate of this kind, which is the quantity measured here. The sources are listed in `docs/literature_review.md` and `docs/references.bib`.

## Contributions

- Within-season spread (median and min-max over 3 scenes) of candidate count and area for each of 7 years, in place of one date per year.
- A threshold-sensitivity grid (3 NDVI thresholds x 3 circularity cuts) that compares method choice with the multi-year change.
- Censoring-aware centroid trajectories across 7 years.
- Two audit rules found by inspection: deduplication by acquisition, and a coverage rule that counts no-data as invalid.
- A geographic block split designed to avoid spatial leakage, a QGIS review package, and U-Net and SegFormer code with pixel and farm-level metrics, checked on synthetic data.
- An indicative groundwater-volume scaling with every assumption stated.

## Study area and data

![study area](maps/study_area.png)

| Item | Value |
|---|---|
| Area of interest | about 10 x 10 km box centred 30.00 N, 38.25 E, 1005 x 1010 pixels at 10 m (`configs/aoi.geojson`) |
| Tile and CRS | MGRS 37RDP, EPSG:32637 (checked at run time) |
| Imagery | Sentinel-2 L2A, collection `sentinel-2-l2a`, Microsoft Planetary Computer STAC |
| Availability | 1,207 scenes for 2019-2025 at all cloud levels (`data/availability.csv`) |
| Processed | 21 scenes: the 3 least cloudy distinct acquisitions per year between 1 February and 30 April |
| Bands used | B04, B08 and SCL for detection; B02 and B03 for quicklooks |
| Cached 6-band scenes | 7 scenes (one per year, 48.2 MB), bands B02, B03, B04, B08, B11, B12 and SCL, for chip building (`src/acquisition/cache_scenes.py`, git-ignored) |

Processing baselines range from 02.12 (2019-2021 scenes) to 05.11 (2025 scenes). Baseline 04.00 and later (effective 2022-01-25) adds an offset of +1000 to reflectance digital numbers. The code subtracts 1000 and clips at 0 for those scenes (`src/preprocessing/s2_corrections.py`, `tests/test_corrections.py`). Details and known data issues are in `docs/data_card.md`.

Licences. The Sentinel-2 data are Copernicus Sentinel data, provided on a free, full and open basis under EU law (Commission Delegated Regulation (EU) No 1159/2013) and the Copernicus Sentinel data terms. The STAC collection record on the Planetary Computer lists its licence as `proprietary` and links to the Copernicus Sentinel data terms. The separate Planetary Computer terms of use for the access service were not read: UNVERIFIED. Imagery is not redistributed in this repository. Country outlines in `maps/study_area.png` come from Natural Earth (public domain).

## Methods

```mermaid
flowchart LR
  A[STAC search 2019-2025] --> B[3 least-cloudy Feb-Apr scenes per year]
  B --> C[dedupe by acquisition, valid fraction >= 0.95]
  C --> D[offset fix, SCL mask, NDVI]
  D --> E[threshold, morphology, watershed, circularity]
  E --> F[counts and areas per scene]
  E --> G[threshold grid]
  E --> H[centroid tracks]
  E --> I[QGIS review package]
  I -.reviewed labels.-> J[U-Net / SegFormer]
```

Protocol (`docs/methodology.md`):

1. Window: 1 February to 30 April, because seasonal pivots are most irrigated from February to May in Lopez Valencia et al. (2020, Sect. 4.2).
2. Cloud handling: SCL classes 3, 8, 9 and 10 are masked. A scene must have a valid-pixel fraction of at least 0.95, with no-data counted as invalid.
3. Detector: NDVI >= 0.30, 1 px closing, hole filling below 50 px, objects below 300 px removed, distance-transform watershed, then areas of 300 to 50,000 px and circularity 4*pi*A/P^2 >= 0.55. The thresholds are assumed and not calibrated.
4. Within-season spread: median and min-max of count and area over the 3 scenes of each year.
5. Sensitivity: NDVI threshold in {0.25, 0.30, 0.35} x circularity in {0.45, 0.55, 0.65} on the first accepted scene per year.
6. Trajectories: greedy nearest-neighbour matching of centroids between years within 300 m, with censoring-aware classes (assumed cut-offs, not tuned).
7. Block split: geographic blocks assigned to train, validation and test sets (`src/annotation/split.py`) so that neighbouring chips do not cross sets.
8. Segmentation: U-Net (ResNet-34 encoder, `segmentation_models_pytorch`) and SegFormer on 6 bands (B02, B03, B04, B08, B11, B12), with IoU, Dice, pixel and farm-level precision and recall.

## Results and discussion

Per-scene values and the trajectory table are in `docs/results.md`.

| Year | Count median | Count min-max | Area median (ha) | Area min-max (ha) |
|---|---|---|---|---|
| 2019 | 202 | 162-311 | 3460.4 | 3143.8-4087.2 |
| 2020 | 162 | 140-184 | 2734.5 | 2414.4-3006.6 |
| 2021 | 188 | 182-198 | 3058.1 | 2751.7-3100.8 |
| 2022 | 186 | 143-198 | 3319.1 | 2395.7-3358.6 |
| 2023 | 180 | 175-201 | 3465.3 | 3119.3-3547.5 |
| 2024 | 192 | 192-224 | 3494.1 | 3319.2-3936.1 |
| 2025 | 143 | 130-144 | 2475.7 | 2277.6-2532.3 |

![sensitivity](figures/sensitivity.png)

Within-season instability. The 2019 scenes of 2019-02-22, 2019-04-03 and 2019-04-10 give 311, 202 and 162 candidates (ratio 1.92). In 2022 the range is 143-198, with the lowest value on 2022-02-08. Candidate area ranges from 2,277.6 to 4,087.2 ha across all 21 scenes. The dates differ, so crop calendar and detector threshold act together, and the repository does not separate them.

Threshold sensitivity. Over the 9 settings, the maximum minus the minimum count of one scene is 124 (2019), 62 (2020), 64 (2021), 62 (2022), 62 (2023), 75 (2024) and 45 (2025). The default-setting change from 2019 to 2025 is -18, so the spread caused by the threshold choice is 2.5 to 6.9 times larger than the multi-year change.

The 2025 counts (130-144) have the lowest yearly median, but they overlap the 2020 range (140-184) and the 2022 range (143-198). A decline is therefore not established, and whether any difference is real or a result of the season's phenology cannot be decided without labels.

![trajectories](figures/trajectories.png)

Trajectories. Of 504 centroid tracks, 330 appear in at most 2 of 7 years and 69 in at least 5. Classes are end-censored by construction (no "new" track before 2021, no "abandoned" track after 2023). A large short-lived group is consistent with single-date noise, but it may also contain real field changes.

Data problems found by inspection. The acquisition of 2022-03-28 was listed under two processing baselines and was counted twice in a first run. The acquisition of 2025-03-19 is partial (valid fraction 0.5824, 73 candidates instead of about 143; the 73 is from `docs/methodology.md`, and the result is not stored in `results/`). Both are handled by the rules above. The exclusion rule for 2025-03-19 was written after the result was seen.

## Indicative water-use estimate

This is a scaling exercise, not a measurement of water use. The estimate multiplies candidate area by the 2015 regional mean depth implied by Lopez Valencia et al. (2020): 5.56e9 m3 / 2.494e9 m2 = 2.229 m (page or table number UNVERIFIED). Results for the median candidate area per year (`results/water_use_indicative.csv`):

| Year | 2019 | 2020 | 2021 | 2022 | 2023 | 2024 | 2025 |
|---|---|---|---|---|---|---|---|
| Volume (million m3) | 77.1 | 61.0 | 68.2 | 74.0 | 77.3 | 77.9 | 55.2 |

Assumptions: (1) the 2015 regional depth applies to every year; (2) candidate area equals irrigated area, whereas it is NDVI-green area on one date; (3) the same depth applies to all crops, including partial pivots; (4) the field definition of Lopez Valencia et al. (LAI above 0.3 for at least 30 days, Landsat 8) equals the one used here, which it does not; (5) the AOI is representative of Al-Jawf. These volumes should not be quoted as water use.

## Validity and limitations

| Item | Status |
|---|---|
| STAC availability and CRS | Validated (checked at run time) |
| Offset correction, SCL masking, deduplication, coverage rule, block split | Validated by unit tests (`tests/`) |
| Detector geometry (area, circularity, watershed) | Validated on synthetic shapes only |
| Segmentation code and metrics | Run on synthetic data only; the metrics are a code check, not a result |
| Every polygon, count, area, trend and trajectory class | Not validated (no reviewed labels) |
| Detector precision and recall | Not measured |
| Water-volume figures | Not validated, indicative only |
| Representativeness of the AOI for Al-Jawf | Not validated |

Limitations. One tile and one 10 x 10 km AOI. Three scenes per year, with no median composites (a 6-scene composite stalled at 97 % on a host with about 3 GB of free RAM). NDVI greenness is not irrigation, so fallow pivots are missed. Thresholds are assumed. Sensitivity and trajectory analyses use one scene per year. The stricter valid-fraction definition was applied to 2022 and 2025 only (`docs/reproducibility.md`).

Threats to validity. Scene dates differ within a season, so phenology and method effects are confounded. Trajectory classes depend on assumed cut-offs. The AOI may not represent all of Al-Jawf.

## Reproducibility

Hardware used: NVIDIA RTX 4060 (8 GB VRAM), 15 GB RAM, 16 CPU cores. The detection stages are CPU and network bound and do not use the GPU. Setup: `uv pip install -r requirements.txt` or `pip install -r requirements.txt`. Two environments were used (a geospatial stack and a PyTorch stack); activate the one you need before running the commands below. `scripts/run_all.sh` uses `python` from the active environment, or the interpreters named in `PYTHON` and `TORCH_PYTHON`. Either environment runs the tests.

```bash
bash scripts/run_all.sh                                           # all stages
python -m src.acquisition.multiscene_detect      # 21 scenes
python -m pytest tests -q                        # unit tests
python -m src.acquisition.cache_scenes             # 7 six-band scenes, 48 MB
python -m src.acquisition.cache_scenes --all-scenes  # all 21 scenes, about 145 MB
python -m src.segmentation.build_chips            # needs a reviewed gpkg
python -m src.segmentation.train_eval --model unet --epochs 3 \
    --checkpoint-dir checkpoints --output-dir results             # synthetic smoke test

# After the review (no model has been trained yet). Models: unet (resnet34), segformer b0 or b2.
python -m src.segmentation.train --model unet --batch-size 16 --steps 3000 --seed 0 \
    --checkpoint-dir checkpoints --output-dir results/runs        # best.pt chosen on validation IoU; test evaluated once
python -m src.segmentation.train --model segformer --variant b2 --batch-size 16 --steps 3000 --seed 0
python -m src.segmentation.evaluate --checkpoint checkpoints/unet_resnet34_seed0/best.pt \
    --split val --output-dir results/runs/unet_resnet34_seed0     # IoU, Dice, pixel and farm-level precision and recall
python -m src.segmentation.infer --checkpoint checkpoints/unet_resnet34_seed0/best.pt \
    --output-dir <folder outside the repository> --years 2019 2023  # mask GeoTIFFs, polygons, summary.csv
python -m src.segmentation.summarise_predictions --predictions-dir <folder outside the repository> \
    --output results/segmentation_annual_summary.csv              # per-year counts and area, spread over scenes and seeds
```

Measured runtimes (development runs): about 60-90 s per scene for single-scene detection and about 1-2 min per scene for multi-scene detection, both limited by network reads. The test suite takes 5.0 s in the geospatial environment (52 passed, 5 skipped because PyTorch is absent there) and 15.3 s in the PyTorch environment (59 passed). Tests that need files under `results/`, PyTorch or `transformers` skip when those are absent. Full output: `docs/test_output.txt`. More detail: `docs/reproducibility.md`.

## Repository structure

```text
configs/                 AOI and acquisition settings
data/                    availability table (rasters and caches are git-ignored)
docs/                    methodology, results, data card, literature review,
                         annotation guidelines, reproducibility, references.bib
figures/, maps/          figures and maps used in the documentation
results/                 CSV, JSON, GeoJSON and the review GeoPackage
scripts/run_all.sh       all stages in order
src/acquisition/         scene search, detection and 6-band scene cache
src/annotation/          candidate detector, block split, review package
src/preprocessing/       offset correction and SCL masking
src/segmentation/        models, metrics, synthetic data, chip builder, chip loader,
                         training, evaluation, per-scene inference and summary
src/temporal_analysis/   sensitivity, trajectories, figures
tests/                   unit and consistency tests
```

## Planned work

1. Review `results/review_2023.gpkg` in QGIS following the numbered steps in `docs/annotation_guidelines.md` (manual, estimated 3 to 4 h: set `review_status` to accepted, edited or rejected for each of the 175 polygons, set `status`, add missed pivots, save). `python -m src.segmentation.build_chips` stops with exit code 2 and an explanation while any polygon is still `proposed`. Question: what are the precision and recall of the NDVI candidate detector against reviewed polygons?
2. Build 6-band chips and masks from the reviewed polygons on the block split and train U-Net (ResNet-34) and SegFormer (b0, b2). The scene cache (`src/acquisition/cache_scenes.py`), the chip builder (`src/segmentation/build_chips.py`: one 256 x 256 px chip per block with farms, pixels outside the block interior set to ignore, refuses polygons with `review_status = proposed`), the training script (`src/segmentation/train.py`), the evaluation script (`src/segmentation/evaluate.py`) and the per-scene inference script (`src/segmentation/infer.py`) are implemented and tested on synthetic chips with 2-step runs. No model has been trained on real labels. Training uses binary cross-entropy that excludes ignore pixels, an optional positive-class weight, mixed precision on CUDA, and picks the checkpoint by validation IoU only. The test split is evaluated once per run. Metrics are IoU, Dice, pixel precision and recall, and farm-level precision and recall at IoU >= 0.5 from connected components. Question: how well do the models segment pivots in held-out blocks?
3. Apply the trained models to the 21 cached scenes of 2019-2025 with `src/segmentation/infer.py`, then summarise the per-scene `summary.csv` files with `src/segmentation/summarise_predictions.py` (implemented and tested on synthetic predictions): per-year count and area as the median over the 3 scenes, mean and standard deviation of that median across seeds, the within-season range, and the change from 2019 to 2025 beside the same quantities of the candidate detector. Question: is the count of a trained model more stable across the 3 scenes of one season than the NDVI detector?
4. Compare the model-based trend with the candidate-detector trend, with uncertainty (the summary script prints both and states whether the change exceeds the largest within-season range). Question: does the 2019-2025 change exceed the within-season spread?
5. Optional pre-training on a public labelled dataset. A Landsat-based center-pivot segmentation dataset for Brazil exists (Liu et al., 2023, ISPRS Journal of Photogrammetry and Remote Sensing, DOI 10.1016/j.isprsjprs.2023.10.007; Zenodo record 10046320, listed as CC BY 4.0, 9.1 GB, 30 m Landsat 5, 7 and 8). It has not been downloaded because of its size. Question: does pre-training on another region and sensor help with about 100 labelled farms?

## Citation

See `CITATION.cff`. Related work: Lopez Valencia, O. M. et al. (2020), Hydrology and Earth System Sciences 24, 5251-5277, DOI 10.5194/hess-24-5251-2020; Li, T., Lopez Valencia, O. M., Johansen, K., McCabe, M. F. (2023), Remote Sensing 15(3), 731 (DOI in `docs/references.bib` is UNVERIFIED by direct fetch).

## Acknowledgements

Sentinel-2 data: Copernicus Sentinel data (European Union and ESA), accessed through the Microsoft Planetary Computer. Country outlines: Natural Earth. The work builds on Lopez Valencia et al. (2020) and Li et al. (2023).

## Licence

MIT, see `LICENSE`. Sentinel-2 data are subject to the Copernicus Sentinel data terms.
