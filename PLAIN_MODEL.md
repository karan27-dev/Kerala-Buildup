# plain_model — Branch A + Branch B for plain villages

This is the approach we use from now on: **two independent branches, reported separately, then summed**.
Only plain villages are processed (median slope < 5°, Copernicus GLO-30 DEM). No branding.

| | Branch A — open land | Branch B — infill in built-up areas |
|---|---|---|
| Input | Dynamic World P(built), P(trees), Jan–Mar 2025 vs 2026 | Sentinel-2 brightness / NDVI, Sentinel-1 VH, Jan–Mar 2025 vs 2026 |
| Finds | new buildings and cleared building plots on open land | new roofs between existing houses (DW is already "built" there) |
| Filters | A1 base P(built) < 0.30 · A2 rise ≥ 0.15 after village drift · A3 Feb rise ≥ 0.15 · A4 rise in ≥ 2 of Jan/Feb/Mar · A5 P(trees) falls · A6 ≥ 3 px (300 m²) · A7 Branch A score ≥ cut-off | B1 outside Branch A + 20 m · B2 brightness z ≥ 2.5 · B3 rise > village p95 in ≥ 2 months · B4 ΔNDVI ≤ −0.05 or VH z ≥ 1.5 · B5 water < 0.5, bright₂₀₂₅ < 0.14 · B6 Δbright ≥ 0.04, bright₂₀₂₆ ≥ 0.10, ΔNDVI ≤ −0.05, ΔVH ≥ 0, ≥ 300 m² |
| Score | `model/model_L1.json` = **v3**, L1 logistic, 32 features, trained on 1,345 judged Ernakulam plain patches (unit-held-out AUC 0.822). v1 kept in `model/archive/`. | none (L1 does not help Branch B, AUC 0.46) |
| Main error | crop beds / plantation clearing (NC, VEG) | roof repaint of an existing house (RENO) |

Labels: NEW (new building), CLR (cleared / under construction), RENO, NC, VEG, NOIMG (no usable 2026 Wayback). Construction = NEW + CLR.

## Run
```bash
export GEE_PROJECT=<your-project> VILLAGES=627557,628149 OUT_DIR=$PWD/out
bash run_plain_model.sh
```
Outputs in `OUT_DIR`: `dw_patches.geojson`, `scores_A.csv` (Branch A), `infill_patches.geojson` (Branch B), `pixels_A.csv`, `pixels_B.csv`,
`cards/` (before | after | after + every 10 m change pixel coloured by value) and `sheets/` for the visual check.
Label a sheet: `python tools/label_sheet.py S01 "NEW NC CLR ..."` (run inside `OUT_DIR`).

## Step by step
| Step | Command | What it does | Output |
|---|---|---|---|
| 0 | `pip install -r requirements.txt` · `earthengine authenticate` | setup | – |
| 1 | pick villages: plain only (median slope < 5°) with Wayback 2025 + 2026 captures | `data/kerala_villages.geojson` has every census code | `VILLAGES=code1,code2` |
| 2 | `python pipeline/p1_dw_rule.py` | **Branch A rule** A1–A6 per village (DW, 300 m² min with `DW_MIN_PX=3`) | `dw_patches.geojson`, `dw_funnel.csv` (pixels left after each filter) |
| 3 | `python pipeline/p2_infill_rule.py` | **Branch B rule** B1–B6, searched only outside Branch A + 20 m | `infill_candidates.geojson`, `infill_patches.geojson`, `infill_counts.csv` |
| 4 | `python pipeline/p3_features.py dw` | 32 S1 / S2 / DW features for every Branch A patch | `dw_features.csv` |
| 5 | scoring block in `run_plain_model.sh` | **Branch A score** (A7) with `model/model_L1.json` v3 | `scores_A.csv` |
| 6 | `python tools/pixel_values.py` | value of every 10 m change pixel (A: DW rise, B: brightness z) | `pixels_A.csv`, `pixels_B.csv` |
| 7 | `python tools/pixel_cards.py` | Wayback before / after / after + coloured change pixels, 8 cards per sheet | `cards/`, `sheets/S##.jpg`, `sheet_index.json` |
| 8 | `python tools/label_sheet.py S01 "NEW NC ..."` | visual label of every patch (NEW, CLR, RENO, NC, VEG, NOIMG) | `labels.csv` |
| 9 | `python tools/metrics_ab.py` (inside OUT_DIR) | Branch A TP/FP/FN/TN, precision, recall per cut-off; Branch B precision; A + B combined | `metrics.csv` |
| 9b | `python tools/village_kmz.py kmz` (inside OUT_DIR) | one KMZ per village: Branch A / Branch B folders, every 10 m pixel coloured by label, score + Wayback card popup | `kmz/<Village>_plain_model.kmz` |
| 9c | `python tools/village_kmz_pro.py <village_code> 0.48 kmz` | one-village evaluation KMZ: boundary, TP/FP/FN/TN tags, square pixels, score popups, Wayback before/after overlays per patch | `kmz/<Village>_plain_model_eval.kmz` |
| 10 | optional `python tools/retrain_all_labels.py` | retrain Branch A score on all labels (`LABEL_DIR`) | new `model_L1.json` |
| 11 | optional `python tools/report_pilot6.py` | research-style PDF, Branch A and Branch B tables + eval page | PDF |

Steps 2–7 run together with `bash run_plain_model.sh`.

## Results
**Pilot 6 villages, Ernakulam** (`evaluation/pilot6_ernakulam/`, full report PDF):

| | Patches | NEW | CLR | NEW+CLR | Precision |
|---|---|---|---|---|---|
| Branch A (rule) | 416 | 97 | 61 | 158 | 0.38 (0.71 at score ≥ 0.50, recall 0.68) |
| Branch B | 329 | 264 | 4 | 268 | 0.83 |
| A (≥ 0.50) + B | 476 kept | | | 376 of 426 | 0.79, recall 0.88 |

**All 59 Ernakulam plain units** (`evaluation/plain59_ernakulam/`): Branch A, 1,345 judged — score ≥ 0.50: P 0.74, R 0.66; ≥ 0.40: P 0.67, R 0.75.

**5 new villages, never used before** (`evaluation/five_villages_2026/`: Tavanur, Nannamukku, Purameri, Kodakkad, Thalayazham; all 444 patches visually checked):

| Branch A cut-off | TP | FP | FN | TN | P (A) | R (A) | P (A+B) | R (A+B) |
|---|---|---|---|---|---|---|---|---|
| rule | 117 | 161 | 0 | 0 | 0.42 | 1.00 | 0.45 | 1.00 |
| 0.40 | 98 | 38 | 19 | 123 | 0.72 | 0.84 | 0.60 | 0.90 |
| 0.50 | 86 | 25 | 31 | 136 | 0.77 | 0.74 | 0.61 | 0.84 |
| 0.65 | 52 | 11 | 65 | 150 | 0.83 | 0.44 | 0.59 | 0.67 |

Branch B: 166 patches, 82 NEW, 80 RENO → precision 0.49. A+B recall is measured against all construction found by either branch (117 + 82 = 199).

**Recommended setting to maximise construction found:** keep every Branch B patch, Branch A score ≥ 0.40.

## Notes
- Visual truth needs Wayback captures in Dec 2024–Apr 2025 and Dec 2025–Apr 2026; many Alappuzha/Palakkad villages have no 2026 capture.
- Branch B in dense towns is mostly RENO; the Open Buildings 2023 filter (`pipeline/p4_openbuildings.py`) helps there.
- Restricted Earth Engine projects: `config.init()` sets `ee.data.setMaxRetries(10)`; run villages sequentially.
