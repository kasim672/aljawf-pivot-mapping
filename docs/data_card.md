# Data card

| Item | Value | Source file |
|---|---|---|
| Imagery | Sentinel-2 L2A, Microsoft Planetary Computer STAC, collection `sentinel-2-l2a` | `src/acquisition/fetch.py` |
| Licence of imagery | Copernicus Sentinel data terms (free and open). Planetary Computer terms apply to access. Exact wording UNVERIFIED here. | n/a |
| Tile / CRS | MGRS 37RDP, EPSG:32637 (checked at run time) | `data/availability.csv` |
| AOI | about 10 x 10 km box centred 30.00 N, 38.25 E, 1005 x 1010 pixels at 10 m | `configs/aoi.geojson` |
| Scenes listed | 1207 scenes 2019-2025 (availability scan, all cloud levels) | `data/availability.csv` |
| Scenes processed | 21 accepted Feb-Apr scenes (3 per year) | `results/multiscene_per_scene.json` |
| Bands used | B04, B08, SCL (plus B02, B03 once per year for quicklooks) | `src/acquisition/multiscene_detect.py` |
| Cached 6-band scenes | 7 scenes, one per year 2019-2025 (least cloudy accepted scene, `rank_in_year` = 0; 2023-02-28 is the reference scene). `data/processed/s2_<date>.tif`: 7 uint16 bands (B02, B03, B04, B08, B11, B12, SCL), 1005 x 1010 px, deflate, 6.7-7.0 MB each, 48.2 MB in total. Offset removed for baseline >= 04.00. Git-ignored. | `src/acquisition/cache_scenes.py` |
| Country outlines | Natural Earth 110m admin-0 countries (public domain), cached in `data/cache/`, used only in `maps/study_area.png` | `src/temporal_analysis/overview.py` |
| Reference literature value | Lopez Valencia et al. 2020 (HESS), 5.56 BCM and 2494 km2 for Al Jawf 2015 | `docs/literature_review.md` |

## How the data were obtained

The scenes are read from the Planetary Computer STAC API by `src/acquisition/fetch.py`, `src/acquisition/multiscene_detect.py` and `src/acquisition/cache_scenes.py`; no archive is downloaded. The seven cached scenes are 6.7 to 7.0 MB each, 48.2 MB in total. Setting the environment variable `DOWNLOAD_LOG` makes `cache_scenes.py` append the size and SHA-256 checksum of each scene to a local file. Caching the seven scenes took 4.5 minutes and building the chips 1.4 seconds on the machine described in `docs/reproducibility.md`; no GPU was used.

## Optional downloads

| Item | Size | Licence | Manual steps |
|---|---|---|---|
| Public labelled center-pivot dataset, Zenodo record 10046320 | 9.1 GB | CC BY 4.0 | Size 9.1 GB, so it is fetched on request. Download the record files from <https://zenodo.org/records/10046320> with `src/common/download.py` (`download(url, dest, expected_size=..., md5=...)`) using the sizes and checksums listed on the record page. |

## Processing baselines and offsets
Baselines in the processed scenes range from 02.12 (2019-2021) to 05.11 (2025).
Baseline >= 04.00 (effective 2022-01-25) adds +1000 to reflectance DN. The code
subtracts 1000 and clips at 0 for those scenes (`src/preprocessing/s2_corrections.py`,
tested in `tests/test_corrections.py`). Offset applied: all 2022-2025 scenes,
none of 2019-2021 (`offset_applied` in `results/multiscene_per_scene.json`).

## Known issues
- The same acquisition can be listed under two baselines (2022-03-28: 04.00 and 05.10). Deduplicated, newest kept.
- 2025-03-19 is a partial acquisition (valid fraction 0.5824). Excluded by the rule valid fraction >= 0.95 (`results/multiscene_excluded.json`).
- Three scenes per year were processed, each used as a single scene (the 6-scene composite stalled at 97 % on a host with about 3 GB of free RAM, see `docs/reproducibility.md`).
- All polygons are candidate detector output. `results/review_2023.gpkg` packages the 175 polygons of 2023 for review in QGIS.
- Rasters, NDVI caches and checkpoints are not in git (`.gitignore`).
