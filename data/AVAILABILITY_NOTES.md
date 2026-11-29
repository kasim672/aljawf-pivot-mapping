# Sentinel-2 L2A availability over the Al-Jawf AOI (2019–2025)

Source: `data/availability.csv` (1207 scenes), produced by
`src/acquisition/fetch.py` from Microsoft Planetary Computer STAC
(collection `sentinel-2-l2a`) over the AOI bbox
[38.198, 29.955, 38.302, 30.045].

## Scenes per year (all months, AOI intersection)
| year | scenes | Jan–Mar scenes |
|------|--------|----------------|
| 2019 | 144 | 37 |
| 2020 | 142 | 35 |
| 2021 | 140 | 35 |
| 2022 | 220 | 43 |
| 2023 | 234 | 56 |
| 2024 | 143 | 37 |
| 2025 | 184 | 36 |

- MGRS tile: **37RDP** (single tile covers the AOI).
- Processing baselines present: 2.12, 3.0, 4.0, 5.0, 5.09, 5.1, 5.11.
  Baselines ≥ 04.00 require the −1000 BOA offset harmonization (handled in
  `src/preprocessing/s2_corrections.py`).
- 2022 / 2023 have more scenes (Sentinel-2A + -2B both operating; more frequent
  revisit / reprocessing). No month in 2019–2025 has zero Jan–Mar coverage, so
  the winter-composite window is feasible every year.

Gaps: none fatal for Jan–Mar compositing. Per-month counts and cloud cover for
every scene are in `data/availability.csv`.
