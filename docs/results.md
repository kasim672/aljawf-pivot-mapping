# Results (all numbers are UNVALIDATED detector output)

Source: `results/annual_summary_multiscene.csv` and `results/multiscene_per_scene.json`
(3 scenes per year, Feb-Apr, deduplicated by acquisition, valid fraction >= 0.95).

| year | scenes (dates) | count median | count min-max | area median (ha) | area min-max (ha) |
|---|---|---|---|---|---|
| 2019 | 04-10, 02-22, 04-03 | 202 | 162-311 | 3460.4 | 3143.8-4087.2 |
| 2020 | 02-17, 04-22, 03-08 | 162 | 140-184 | 2734.5 | 2414.4-3006.6 |
| 2021 | 03-28, 03-10, 02-26 | 188 | 182-198 | 3058.1 | 2751.7-3100.8 |
| 2022 | 03-28, 03-13, 02-08 | 186 | 143-198 | 3319.1 | 2395.7-3358.6 |
| 2023 | 02-28, 03-18, 03-08 | 180 | 175-201 | 3465.3 | 3119.3-3547.5 |
| 2024 | 02-11, 02-08, 04-18 | 192 | 192-224 | 3494.1 | 3319.2-3936.1 |
| 2025 | 03-16, 03-12, 03-02 | 143 | 130-144 | 2475.7 | 2277.6-2532.3 |

![overview](../figures/overview.png)

## 1. Within-season instability
The largest single-year ratio is 2019: 311 / 162 = 1.92 candidates between two
scenes 47 days apart (2019-02-22 and 2019-04-10). In 2022 the range is 143-198
(the 143 scene is 2022-02-08). Dates differ, so crop calendar and the NDVI
threshold interact; this repo does not separate the two (needs reviewed labels).

## 2. Threshold sensitivity
`results/sensitivity.csv`: NDVI threshold {0.25, 0.30, 0.35} x circularity
{0.45, 0.55, 0.65} on the first accepted scene per year. Max-min count over the
9 settings: 2019 124, 2020 62, 2021 64, 2022 62, 2023 62, 2024 75, 2025 45. The
default-setting change 2019 to 2025 is 162 to 144 = -18 (`results/sensitivity_note.txt`).
Threshold choice moves counts by 2.5 to 6.9 times more than the 2019-2025 change.
![sensitivity](../figures/sensitivity.png)

## 3. Trajectories (indicative)
`results/trajectory_summary.csv` (classes defined in `docs/methodology.md` section 7):

| year | persistent | new | abandoned | intermittent | short_lived | total |
|---|---|---|---|---|---|---|
| 2019 | 47 | 0 | 34 | 0 | 81 | 162 |
| 2020 | 55 | 0 | 34 | 9 | 42 | 140 |
| 2021 | 69 | 0 | 34 | 43 | 42 | 188 |
| 2022 | 69 | 6 | 20 | 51 | 40 | 186 |
| 2023 | 69 | 20 | 0 | 44 | 42 | 175 |
| 2024 | 58 | 20 | 0 | 30 | 84 | 192 |
| 2025 | 31 | 20 | 0 | 0 | 93 | 144 |

504 tracks in total, 330 of them present in at most 2 of 7 years. Only 69 tracks
are present in >= 5 years. The classes are end-censored by construction (no
"new" before 2021, no "abandoned" after 2023). The short-lived majority is
consistent with single-date noise, but could also include real field changes;
this is not resolved without labels.
![trajectories](../figures/trajectories.png)

## 4. Excluded and corrected items
- 2022-03-28 was counted twice in the first run (baselines 04.00 and 05.10). Fixed.
- 2025-03-19 excluded: valid fraction 0.5824, partial acquisition (`results/multiscene_excluded.json`).
- Trajectory classes redefined to remove end-year bias (the first version showed 113 "new" in 2025).

## 5. Indicative only: groundwater volume
`results/water_use_indicative.csv`. Volume = candidate area x 2.229 m.
Source: Lopez Valencia et al. (2020), HESS 24, 5251-5277 (page range UNVERIFIED), DOI
10.5194/hess-24-5251-2020: 5.56 BCM abstraction and 2494 km2 of fields for Al Jawf
in 2015 (Abstract and Sect. 4.2/4.3 per `docs/literature_review.md`; a specific
table or page number was not verified). 5.56e9 m3 / 2.494e9 m2 = 2.229 m.
Assumptions: (1) the 2015 regional depth applies to every year; (2) candidate
area equals irrigated area (it is NDVI-green area on one date); (3) the same
depth applies to all crops, including partial pivots; (4) their field definition
(LAI over >= 30 days, Landsat 8) equals ours (it does not); (5) the AOI is
representative of Al-Jawf. Median results: 2019 77.1, 2020 61.0, 2021 68.2,
2022 74.0, 2023 77.3, 2024 77.9, 2025 55.2 Mm3. These are not measurements of
water use and should not be quoted as such.

## 6. Synthetic segmentation smoke test
`results/seg_synthetic_*.json` show the code and metrics run on synthetic circles
(CPU, 3 and 2 epochs). The metrics are not a research result.

## Additional figures

The first three figures come from the first single-scene run (2019, 2023 and 2025 only, one scene each). The scene dates and counts of that run differ from the 3-scene medians in the tables above, so they are kept only as the record of the first run.

![annual count, first run](figures/annual_count.png)

Figure A. Candidate count of the first single-scene run for 2019, 2023 and 2025 (311, 175 and 144). Unvalidated detector output. Source: `src/temporal_analysis/analyze.py`.

![annual area, first run](figures/annual_area.png)

Figure B. Candidate area of the same run (4,087.2, 3,119.3 and 2,475.7 ha, read from `results/annual_summary.csv`). Unvalidated detector output.

![change 2019 to 2025, first run](figures/change_2019_2025.png)

Figure C. Count (left axis) and area (right axis) of the same three scenes on one plot. The straight lines between 2019, 2023 and 2025 are not observations for the missing years.

![annual multi-scene](figures/annual_multiscene.png)

Figure D. Candidate count (left) and area (right) per year: median of 3 February-April scenes with the min-max band, and the first-run single scene as a cross. Source: `src/temporal_analysis/figures_round2.py`, `results/annual_summary_multiscene.csv`.
