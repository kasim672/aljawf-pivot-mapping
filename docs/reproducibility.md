# Reproducibility

This file records the environment, the order of commands, known failures and the verification state of the saved results.

## Environment

- Machine: 16 CPU cores, 15 GB RAM, NVIDIA RTX 4060 with 8 GB VRAM. The detection stages do not use the GPU.
- Python 3.11. Two virtual environments were used: `.venv-geo` (geospatial stack) and `.venv` (PyTorch). The geospatial packages are installed in both, so `pytest tests` passes in either. Pinned versions are in `requirements.txt`.
- Network access to the Microsoft Planetary Computer STAC API is required for stages that read imagery. Stages that read the cached NDVI arrays (`data/cache/`, git-ignored) need no network.
- Commands in `scripts/run_all.sh` run under `choom -n 900` so that the out-of-memory killer targets the job and not the desktop session.

## Order of commands

1. `src/acquisition/fetch.py` writes `data/availability.csv` (1207 scenes, tile 37RDP, CRS EPSG:32637 checked at run time).
2. `src/acquisition/quicklook_detect.py <year>` for 2019, 2023 and 2025 writes single-scene candidates (`results/candidates_<year>.geojson`, `results/detect_summary_<year>.json`) and quicklooks.
3. `src/temporal_analysis/analyze.py` writes `results/annual_summary.csv` and the single-scene figures.
4. `src/annotation/review_package.py 2023` writes `results/review_2023.gpkg` (175 proposed polygons, `review_status = proposed`).
5. `src/segmentation/train_eval.py` on synthetic data writes `results/seg_synthetic_<model>.json` and a checkpoint to `checkpoints/`.
6. `src/acquisition/multiscene_detect.py` runs the detector on 3 scenes per year for 2019-2025 (21 scenes).
7. `src/temporal_analysis/sensitivity.py`, `trajectories.py`, `figures_round2.py` and `overview.py` write the sensitivity grid, trajectories, the indicative water-use table and the overview figures.
8. `src/acquisition/cache_scenes.py` reads the 7 bands B02, B03, B04, B08, B11, B12 and SCL of the least-cloudy scene of each year 2019-2025 and writes `data/processed/s2_<date>.tif` (7 files, 48.2 MB; `--all-scenes` adds 14 more, 145.1 MB for all 21). It took about 4.5 min on the development host (network bound).
9. `src/segmentation/build_chips.py` turns a reviewed GeoPackage and a cached scene into 256 x 256 px chips and masks in `data/chips/` (about 1.4 s for the 2023 scene). It exits with code 2 if any polygon has `review_status = proposed`. The option `--allow-unreviewed-for-smoke-test` accepts only an output below `/tmp`, treats proposed polygons as positive, and the output must be deleted after the test.
10. `src/segmentation/train.py` trains one model on `data/chips` (`--model unet` or `--model segformer --variant b0|b2`). It writes `best.pt` to `<checkpoint-dir>/<model>_<variant>_seed<seed>/` and `config.json`, `log.jsonl`, `val_metrics.json`, `test_metrics.json` and `summary.json` to `<output-dir>/<same name>/`. The checkpoint is selected on validation IoU only. The test split is evaluated once at the end; `evaluate.py` refuses to overwrite `test_metrics.json` unless `--allow-retest` is given, and records the repeat.
11. `src/segmentation/evaluate.py` scores a checkpoint on `val` or `test`: IoU, Dice, pixel precision and recall from pixel counts summed over chips (mask 255 excluded), and farm-level precision and recall from connected components at IoU >= 0.5 (components under 50 px removed, threshold 0.5).
12. `src/segmentation/infer.py` runs a checkpoint over the cached scenes (`--years` selects years) with 256 px tiles and 64 px overlap, and writes `<date>_mask.tif`, `<date>_polygons.gpkg` and `summary.csv` to `--output-dir`, which is required and should lie outside the repository. `src/acquisition/cache_scenes.py --all-scenes` caches the 21 scenes of the three-scene analysis (about 7 MB each); the default caches one scene per year.

Segmentation code status: `tests/test_segmentation_pipeline.py` runs 2-step training for the U-Net and for SegFormer b0, the evaluation, the once-only test rule and inference on synthetic chips and a synthetic scene. These runs check the code path only. No result from them is reported, and no model has been trained on reviewed labels. SegFormer is randomly initialised (no pre-trained MiT weights were downloaded), and the b2 configuration is built by hand from the published layer sizes.

## Measured runtimes

Recorded during development, not under a controlled benchmark:

- Single-scene quicklook and detection: about 60-90 s per scene, limited by network reads.
- Multi-scene detection: about 1-2 min per scene (network bound).
- Unit tests: see `docs/test_output.txt`.

## Known failures and reduced steps

- The planned median composite of 6 scenes per year (`src/acquisition/composite.py`) stalled at 97 % on a host with about 3 GB of free RAM and no swap. It was replaced by single-scene and 3-scene detection. No composite exists, and the composite code is untested at full scale.
- A duplicated acquisition (2022-03-28, listed under processing baselines 04.00 and 05.10) was counted twice in a first multi-scene run. The deduplication key now uses the first five `_`-separated fields of the scene id (`tests/test_multiscene_dedupe.py`).
- The partial acquisition 2025-03-19 (valid fraction 0.5824 when no-data counts as invalid) is excluded by the rule valid fraction >= 0.95 (`results/multiscene_excluded.json`). The rule was written after the result was seen. The first version of the code counted no-data as valid and reported 0.9926. The NaN counts for this scene were measured on a cached array that was then deleted. Only the valid fraction and the reason are stored.
- The stricter valid-fraction definition was applied to 2022 and 2025 only. For 2019-2021 and 2023-2024 the cached NDVI arrays contain no NaN (`results/cache_nodata_check.json`), but their stored `valid_fraction` values use the earlier definition.
- Sensitivity and trajectory analyses use the first accepted (least cloudy) scene per year only.
- Basemap: only Natural Earth 110 m country outlines.
- Per-candidate image crops were not produced. Full-AOI overlays with written observations are in `maps/checks/VISUAL_CHECK.md`.
- Segmentation code was run on CPU on synthetic circles only (2-step smoke runs). No model was trained on candidates or on reviewed labels.

## Verification state

- Unit tests: `docs/test_output.txt`. Tests that need files under `results/` skip when they are absent (`docs/test_skip_proof.txt`: 17 passed, 2 skipped when run in a copy without `results/`; this was recorded before `tests/test_train_cli.py` was added).
- The literature values from Lopez Valencia et al. (2020) were read by section; the page or table number of the 2015 Al-Jawf figures is not verified.
- Continuous integration (`.github/workflows/tests.yml`) ran successfully after the first push.
