#!/usr/bin/env bash
# Reproduce the Al-Jawf center-pivot pipeline.
# Activate an environment with the geo stack first; set PYTHON to override the interpreter.
# Step 5 needs PyTorch; use an environment that has both, or set TORCH_PYTHON.
# Heavy steps use `choom -n 900` so the OOM killer targets this job, not the desktop.
set -euo pipefail
cd "$(dirname "$0")/.."

PY=${PYTHON:-python}
GEO=$PY
TORCH=${TORCH_PYTHON:-$PY}

echo "[1/7] STAC availability (writes data/availability.csv)"
choom -n 900 -- $GEO src/acquisition/fetch.py

echo "[2/7] Per-year single-scene quicklook + UNREVIEWED candidate detection"
# NOTE: the planned 6-scene Jan-Mar MEDIAN composite is in src/acquisition/composite.py
# but did not finish within the compute budget (see docs/reproducibility.md).
# quicklook_detect.py is the bounded single-scene fallback actually used here.
for Y in 2019 2023 2025; do
  choom -n 900 -- $GEO src/acquisition/quicklook_detect.py $Y
done

echo "[3/7] Temporal analysis (figures + results/annual_summary.csv)"
choom -n 900 -- $GEO src/temporal_analysis/analyze.py

echo "[4/7] Human-review package (results/review_2023.gpkg)"
choom -n 900 -- $GEO src/annotation/review_package.py 2023

echo "[5/7] Segmentation smoke test on SYNTHETIC data (proves code + metrics)"
CUDA_VISIBLE_DEVICES="" choom -n 900 -- $TORCH -m src.segmentation.train_eval --model unet --epochs 3 --out results/seg_synthetic_unet.json
CUDA_VISIBLE_DEVICES="" choom -n 900 -- $TORCH -m src.segmentation.train_eval --model segformer --epochs 2 --out results/seg_synthetic_segformer.json

echo "[6/7] Tests"
choom -n 900 -- $GEO -m pytest tests/ -q -W ignore | tee docs/test_output.txt

echo "DONE. Candidates are UNREVIEWED. Run human review (docs/annotation_guidelines.md) before training."

echo "[7/7] multi-scene detection, sensitivity, trajectories, figures (needs network for step a)"
choom -n 900 -- $GEO -m src.acquisition.multiscene_detect            # a) ~1-2 min per scene, 21 scenes
choom -n 900 -- $GEO -m src.temporal_analysis.sensitivity            # b) cached, no network
choom -n 900 -- $GEO -m src.temporal_analysis.trajectories           # c)
choom -n 900 -- $GEO -m src.temporal_analysis.figures_round2         # d) + water_use_indicative.csv
choom -n 900 -- $GEO -m src.temporal_analysis.overview               # e) overview.png, study_area.png
