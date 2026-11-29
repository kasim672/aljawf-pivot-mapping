# Literature Review — Al-Jawf Center-Pivot Mapping

Numbers below were read directly from the source (HESS 2020 full article) unless marked
**UNVERIFIED** or **ASSUMPTION**. For every quantity the section or figure is given so that the
comparison with the counts and areas of this repository is explicit. See `references.bib`.

---

## 1. López Valencia et al. (2020), HESS — the primary prior work

- **Final published version (VERIFIED, full text fetched).**
  López Valencia, O. M.; Johansen, K.; Aragón Solorio, B. J. L.; Li, T.; Houborg, R.;
  Malbeteau, Y.; AlMashharawi, S.; Altaf, M. U.; Fallatah, E. M.; Dasari, H. P.; Hoteit, I.;
  McCabe, M. F. "Mapping groundwater abstractions from irrigated agriculture: big data,
  inverse modeling, and a satellite–model fusion approach."
  *Hydrology and Earth System Sciences (HESS)*, **24, 5251–5277, 2020**,
  DOI **10.5194/hess-24-5251-2020**. Received 02 Feb 2020; published 12 Nov 2020.
  (Preprint: hess-2020-50, https://hess.copernicus.org/preprints/hess-2020-50/.) The preprint
  and the final article are the **same study**; the final article is the authoritative version.

### Study area, sensors, methods (VERIFIED from full text)
- **Two study regions** (Sect. 2): (i) the **Tawdeehiya experimental farm** in Al Kharj
  (~200 km SE of Riyadh), ~40 center-pivot fields each ~50 ha; and (ii) the **Al Jawf**
  agricultural region in the north of Saudi Arabia (29°–32° N, 36°–41° E), "one of the top five
  agricultural regions" (Sect. 2.2).
- **Sensor:** **Landsat 8** (30 m, 16-day revisit). Al Jawf spans two Landsat tiles,
  path/row **172/39** and **171/39**; 95% of fields fall within tile 172/39 (Sect. 2.2, 3.1).
- **Delineation method (Sect. 3.2):** GEOBIA in eCognition on two annual composite layers —
  a **maximum-NDVI** layer and a **minimum-panchromatic** layer over the 2015 time series
  (20–22 images per tile). Objects classified as center pivots if object **length ≤ 1200 m**,
  **length/width ratio ≤ 1.1**, and **elliptic fit ≥ 0.90**, with a **max-NDVI threshold
  > 0.20** for "vegetation." ~85% auto-classified; remaining half/"Pac-man" fields manually
  delineated.
- **Activity / crop detection (Sect. 3.3):** LAI time series + DWT (haar, level-1) + k-means
  (K=2) to split two-crop fields; an **LAI threshold tLAI = 0.3 m² m⁻²** defines active
  seasons; seasons < 30 d discarded. Fields classified **seasonal** vs **perennial**.
- **Water-use method:** TSEB (two-source energy balance) for evaporation + CABLE land-surface
  model; irrigation inferred by brute-force inverse modeling; groundwater abstraction = irrigation
  × 1.25 (assuming 20% loss, Closs = 0.2) (Sect. 3).

### Their definition of an active / center-pivot field (VERIFIED)
- A **field** = "the area covered by a single center-pivot rotating arm" (Sect. 1/3.2).
  A field is **active** when its mean LAI exceeds **0.3 m² m⁻²** for a season of **≥ 30 days**
  (Sect. 3.3). **Perennial** = long/near year-round activity with cut/re-growth cycles (e.g.
  alfalfa/grass); **seasonal** = defined growing cycles separated by inactive periods.

### Reported counts / areas — comparability table for Al Jawf (VERIFIED, with location)

| Quantity | Value | Where in paper |
|---|---|---|
| Delineated center-pivot fields, Al Jawf, 2015 | **5567** individually delineated fields | Sect. 4.2 |
| Total delineated field area, Al Jawf, 2015 | **2494 km²** (≈ "more than 2500 km²" elsewhere) | Sect. 4.2 / Abstract |
| Fields classified perennial | **81%** of fields (4509 perennial fields) | Sect. 4.2 / Fig. 10 caption |
| Fields classified seasonal | 974 seasonal fields | Fig. 10 caption |
| Fields recognized inactive (LAI-based) | **< 1.5%** | Sect. 4.2 |
| Mean field size | **45 ha (0.45 km²)**; Q1 = 25.54 ha, Q3 = 66.05 ha | Sect. 4.2 / Fig. 7 |
| Size clusters (standard pivot sizes) | ~**82, 67, 50 ha** | Sect. 4.2 (Fig. 7 inset) |
| Largest fields location | central zone ~**30° N, 38.25° E** | Sect. 4.2 |
| Tawdeehiya farm | ~**40 fields**, each ~**50 ha** | Sect. 2.1 |
| Al Jawf total groundwater abstraction, 2015 | **5.56 BCM** (≈ 5.5 BCM) | Abstract / Sect. 4.3 |
| Share of kingdom's agricultural GWA | ~**one-quarter** of 20.8 BCM (MEWA 2019) | Sect. 5.2 / Conclusions |
| Kingdom center-pivot irrigation capacity | ~**10 029 km²** (FAO 2008a) | Conclusions |
| Non-pivot irrigated area found in Al Jawf | ~**31 km²** (~1.22% of irrigated area) | Sect. 5.3 |

**Prior/third-party figures the paper cites (for context, not their own measurement):**
- Al Jawf irrigated area "> 1500 km² by 2005" (FAO 2013); SSYB (2010) reported a decline from
  **1600 km² (2007) to 1200 km² (2009)** (Sect. 2.2). Their 2494 km² is "> 60% higher than
  previous reporting (FAO 2013)" (Sect. 4.2).
- > 90% of Al Jawf agriculture irrigated by groundwater via center pivots (Al-Rhumikhani &
  Din 2004) (Sect. 2.2).

> **Comparability note:** When this repository reports its own 2015 (or other-year) field counts and
> areas for Al Jawf, the directly comparable López 2020 numbers are **5567 fields / 2494 km²**
> for 2015, with field definition = one center-pivot arm, active if mean LAI > 0.3 for ≥ 30 d.
> Any methodology differences (Sentinel-2 vs Landsat 8, 10 m vs 30 m, different activity
> threshold, different year) MUST be stated when comparing.

## 2. Li, López Valencia, Johansen & McCabe (2023), Remote Sensing — national retrospective

- **Paper (VERIFIED authors + citation via MDPI "notes").**
  Li, T.; López Valencia, O. M.; Johansen, K.; McCabe, M. F. "A Retrospective Analysis of
  National-Scale Agricultural Development in Saudi Arabia from 1990 to 2021."
  *Remote Sensing* **2023, 15(3), 731**, https://www.mdpi.com/2072-4292/15/3/731.
  (Exact DOI 10.3390/rs15030731 is the MDPI standard pattern — **VERIFIED as 15(3):731**;
  DOI string itself **UNVERIFIED by direct fetch**.)
- **Scope (VERIFIED from search snippets / abstract):** national scale, 1990–2021. Agricultural
  development described in **four stages**: initialization before 1990, **contraction 1990–2010**,
  **expansion 2010–2016**, and **ongoing contraction since 2016** (abstract, via EGU companion
  abstract 2023EGUGA..2511293L and MDPI snippet: "A small decreasing trend in field acreage was
  observed for the period 1990–2010"). There is "recent evidence of a potential increase in
  agricultural land in 2021 and 2022" (EGU23 presentation).
- **Sensors/methods and the per-year national/Al-Jawf counts and areas:** the full paper lists
  national field counts and areas by year; **The per-year table values were not read.** **UNVERIFIED:** the per-year national (and, if reported, Al-Jawf regional) counts and areas must be transcribed from the MDPI HTML/PDF, with their figure and table numbers, before quoting. Do not quote any per-year number as fact until read.

## 3. Al-Jawf crop calendar (which months pivots are green)

- **From López 2020 (VERIFIED, Sect. 4.2 "Monthly field use" / Fig. 9 / Sect. 4.3):**
  - **Perennial** fields (grass/alfalfa) are active **most of the year** (monthly field use
    > 80%); the most inactive months are **January (958 inactive perennial fields)** and
    **December (913)**, fewest inactive in **March (353)**.
  - **Seasonal** fields: most irrigated **February–May** (>46% of fields with monthly use > 50%),
    a second peak in **July–August** (>33%). Lowest activity in **January, June, Sept–Dec**.
    → Pattern = one spring season (Feb–May) or two seasons (Feb–May + Jul–Aug) (Sect. 4.2).
  - Monthly irrigation (Sect. 4.3): perennial highest **Apr–Sep (210–234 mm)**, lower
    **Jan/Feb and Oct–Dec (122–152 mm)**; seasonal highest **Mar–Apr (165–171 mm)**, second peak
    **Jul (145 mm)/Aug (131 mm)**, lowest **Nov–Dec (50–58 mm)**.
- **Crops grown (VERIFIED, López 2020 Sect. 2.2, citing SSYB 2010 for 2009):** cereals **60%**
  (mostly **wheat**), fruits **24%** (dates, grapes, citrus), fodder **11%** (mostly **clover/
  alfalfa**), vegetables **4%** (potatoes, tomatoes). Note: "cereal production is no longer
  supported to any significant extent" (Sect. 2.2). Tawdeehiya 2015 crops: vegetables, **alfalfa**,
  Rhodes grass, maize (Sect. 2.1).
- **Winter wheat timing:** Saudi/Al-Jawf winter wheat is typically sown **Nov–Dec** and
  harvested **Apr–May** — consistent with the Feb–May seasonal green peak above. The specific
  Nov-sow/Apr–May-harvest window is **ASSUMPTION / general agronomic knowledge**, not read from a
  cited source. **UNVERIFIED:** a crop-calendar source (e.g. FAO/GIEWS or
  MEWA) is needed if this window is stated in the README.

## 4. Typical center-pivot radius / area in Saudi Arabia (VERIFIED)

- López 2020 (Sect. 1): "Typical center-pivot fields with dimensions approaching **50 ha
  (800 m diameter)**." Delineation accepted objects up to **1200 m length** (Sect. 3.2).
- Al Jawf measured field sizes (Sect. 4.2): mean **45 ha**, clusters at **~50, 67, 82 ha**,
  Q1 **25.5 ha**, Q3 **66 ha**. An 800 m-diameter pivot ⇒ **400 m radius ⇒ ~50 ha**; a
  1200 m-long object ⇒ up to ~**600 m radius ⇒ ~113 ha** upper bound. These bound the expected
  pivot geometry.

## 5. Deep-learning center-pivot detection papers

- López 2020 and Li 2023 use **object-based (GEOBIA) / multi-temporal statistical** methods,
  **not** deep learning — this leaves room for a CNN, segmentation or detection model.
- Deep-learning pivot detection exists in the broader literature (e.g. CNN/U-Net or object
  detectors applied to Sentinel-2/PlanetScope for circular-field detection, and Saraiva et al.
  2020 "Automatic Mapping of Center Pivot Irrigation Systems from Satellite Images Using Deep
  Learning," *Remote Sensing* 12(3):558). **PARTIALLY VERIFIED:** Saraiva et al. 2020 is a
  well-known deep-learning center-pivot mapping paper; exact citation details **UNVERIFIED** (title, authors and DOI to be confirmed before citing). Add any additional DL pivot-detection
  references only after verification.

## 6. Relation of this repository to the prior work

López 2020 delineated **5567 pivots / 2494 km²** in Al Jawf for **2015** using **Landsat 8 (30 m)**
and a **GEOBIA** pipeline, and Li 2023 placed Al-Jawf/national agriculture in a **1990–2021**
trajectory (contraction → expansion 2010–2016 → contraction since 2016). This repository differs by
(1) using **Sentinel-2 (10 m, higher revisit)** instead of Landsat 8 for finer and more frequent
delineation; (2) building a **reproducible, open** mapping pipeline (and/or a deep-learning
detector) rather than proprietary eCognition GEOBIA; and (3) producing **multi-year active-pivot
counts/areas for Al-Jawf** that can be placed directly against the López-2020 2015 benchmark
(5567 / 2494 km²) and the Li-2023 national trajectory — stating explicitly which sensor, resolution,
year and activity definition each number uses so comparisons are honest.
