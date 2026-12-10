# Kerala New Construction Detection: Combined Pipeline (A to Z)

> **Current approach: see [PLAIN_MODEL.md](PLAIN_MODEL.md)** — Branch A and Branch B on plain villages, reported separately then summed (`run_plain_model.sh`).

> **How to use this file:** paste the whole file to Claude on the new PC, or open this folder in Claude Code and say "read START_HERE_PROMPT.md and run the pipeline". Everything needed is in this zip.

---

## 0. Prompt for Claude (copy from here)

You are continuing a remote-sensing project that detects **new buildings and construction in Kerala villages between Jan–Mar 2025 and Jan–Mar 2026**. The output is used to rank villages for paint-market targeting. The pipeline is in `pipeline/` and has two branches that are merged into one output:

- **Branch A, DW rule + L1 logistic:** catches new construction on **open land, plots and fields**.
- **Branch B, infill brightness rule + 2023 building check:** catches **new buildings inside already-built areas**, which Branch A misses.

Your tasks:
1. Read sections 1–7 below.
2. Set up the environment (section 6).
3. Run steps p1 → p5 for the villages or district I name.
4. Report results as numbers first: patches per branch, final classes, and the village ranking.

Do not change thresholds unless I ask. All thresholds are in `pipeline/config.py`.

Style rules:
- Short, direct answers. Hinglish is fine.
- Reports and maps in black-and-white research-paper style.
- No company branding anywhere.

---

## 1. Problem and data

| Item | Value |
|---|---|
| Unit | Census village or census town polygon (`data/kerala_villages.geojson`, 1,542 polygons, field `VILLAGE_CODE`) |
| Period | Jan–Mar of the before-year vs Jan–Mar of the after-year (dry season, least cloud). Default 2025 → 2026 |
| Sources (all in Google Earth Engine) | Dynamic World V1 (10 m land-cover probabilities); Sentinel-2 SR Harmonized + Cloud Score+ (cs_cdf ≥ 0.6); Sentinel-1 GRD VH/VV; Google Open Buildings v3 polygons + Open Buildings Temporal v1 (2023) |
| CRS | EPSG:32643 (UTM 43N), 10 m pixels |
| Positive label | NEW (new building/roof) or CLR (land cleared/foundation for construction) |
| Negative labels | NC (no change), VEG (vegetation/season change), RENO (existing roof repainted/renovated) |

---

## 2. Branch A: Dynamic World rule + L1 logistic (`p1_dw_rule.py`, `p3_features.py dw`, `p5`)

### 2a. Rule (unchanged team rule)

A pixel is kept only if **all** of these hold:

| # | Check | Value | Meaning |
|---|---|---|---|
| 1 | P(built) before-year (Jan–Mar median) | < 0.30 | Was not built before |
| 2 | Rise after drift correction | ≥ +0.15 | Built probability clearly went up. Drift = village median change, which removes whole-village shifts |
| 3 | Feb-only rise | ≥ +0.15 | Same check on February alone |
| 4 | Persistence | ≥ 2 of Jan/Feb/Mar | Same-month rise ≥ 0.15 in at least two months |
| 5 | P(trees) | falls | Vegetation was removed |
| 6 | Patch size | ≥ 4 connected px (400 m²) | Removes noise |

**No crops condition.** "Crops must fall" was tested and precision stayed ≤ 42 %.

### 2b. L1 logistic (precision filter)

- 32 features per patch: DW probabilities and frequencies, Feb values, Sentinel-2 NDVI/NDBI/BSI/brightness/SWIR, Sentinel-1 VV/VH, and the 2 km built context.
- Model: StandardScaler + LogisticRegression(L1, C = 0.3), trained on **555 labelled Ernakulam patches** (238 construction). Exported to `model/model_L1.json`, so scoring needs only numpy.
- Strongest weights:

  | Feature | Weight |
  |---|---|
  | brightness 2026 | +1.30 |
  | log area | +0.59 |
  | 2 km built context | −0.33 |
  | d_built | +0.28 |
  | NDBI 2026 | +0.25 |
  | VH 2026 | +0.24 |

- Tiers:

  | Tier | Score |
  |---|---|
  | DROP | < 0.40 |
  | KEEP | 0.40–0.50 |
  | HIGH | 0.50–0.65 |
  | TOP | ≥ 0.65 |

- Final keep cut-off is `CUTOFF`, default **0.50**. This is the precision/recall trade-off we chose: use 0.40 for more recall, 0.65 for more precision.

### 2c. Branch A results (visually checked)

| Set | Cut-off | Precision | Recall |
|---|---|---|---|
| 6 pilot villages (411 judged, 186 construction) | rule only | 0.45 | 1.00 |
| | 0.40 | 0.71 | 0.79 |
| | **0.50** | **0.73** | **0.62** |
| | 0.65 | 0.81 | 0.46 |
| | 0.80 | 0.83 | 0.28 |
| All Ernakulam plain units | rule only | 0.52 | – |
| | 0.40 | 0.79 | 0.72 |
| | **0.50** | **0.82** | **0.60** |
| | 0.65 | 0.88 | 0.43 |

Training cross-validation (5-fold out-of-fold) gives AUC 0.82.

The rule works well on **plain terrain** (slope < 5°). On **rolling (5–10°) and hilly (> 10°)** terrain precision is lower, because seasonal vegetation is confused with clearing. That has not been fixed yet.

---

## 3. Why Branch A misses buildings (the reason for Branch B)

On Google Earth we saw many new houses **between existing houses** that Branch A never flagged. The reason is that in dense areas Dynamic World already gives P(built) ≈ 0.6–0.7 in the before-year. When a new house is built, the value stays around 0.68, so there is no rise and rule check 1 fails (base must be < 0.30). **DW saturates in built-up areas.** We therefore read the raw Sentinel-2 brightness change instead of DW probability.

---

## 4. Branch B: infill brightness rule + 2023 building check (`p2_infill_rule.py`, `p4_openbuildings.py`, `p5`)

Branch B searches **only outside Branch A patches (+20 m buffer)**, so nothing is double counted and Branch A outputs are not touched.

### Stage 1: candidates (pixel level, thresholds relative to each village)

| Check | Value | Meaning |
|---|---|---|
| brightness | mean(B2, B3, B4) | Brightness of the Jan–Mar cloud-free median |
| z_bright = (Δbright − village median) / ((p84 − p16) / 2) | ≥ 2.5 | The rise is unusual for this village |
| Persistence | ≥ 2 of Jan/Feb/Mar | The same-month rise exceeds the village 95th percentile, so one hazy image cannot trigger it |
| Support | ΔNDVI ≤ −0.05 **or** z(ΔVH) ≥ 1.5 | Greenery was lost or the radar return went up |
| Masks | DW water < 0.5; bright_before < 0.14 | Not water, and not already a bright roof |
| Size | ≥ 2 px | Removes noise |

### Stage 2: five checks (patch means)

| Check | Value | Simple meaning |
|---|---|---|
| Δbrightness | ≥ 0.04 | The spot became clearly brighter (new roof or concrete) |
| Brightness after | ≥ 0.10 | Bright enough to be a roof, not just pale soil |
| ΔNDVI | ≤ −0.05 | Greenery was lost because the plot was cleared |
| ΔVH (radar) | ≥ 0 | Radar did not drop. New structures keep it steady or raise it |
| Area | ≥ 300 m² | Big enough to be a real building |

### Stage 3: 2023 building check (removes roof repaints)

- `t_presence` = mean of Open Buildings Temporal 2023 `building_presence` inside the patch.
- If **t_presence ≥ 0.30**, a building was already there in 2023, so the patch is a roof repaint or renovation, not new construction.
- These patches are **removed from the new list** and placed in a separate **REPAINT** list. That list is still useful for paint targeting.

### Branch B results (6 pilot villages)

| Stage | Patches | Real new (NEW + CLR) | Precision |
|---|---|---|---|
| Stage 1 candidates | 4,588 | – | – |
| Stage 2, five checks | 329 (324 judged) | **269** | **0.83** |
| Stage 3, after removing 2023 buildings | 231 kept | 205 | **0.89** |

- Stage 3 removed 93 patches: 23 of the 34 repaints, 6 no-change, and **64 real new buildings**. Kept recall is 0.76.
  - Those 64 are mostly new buildings next to old ones or on old footprints.
  - That is why the REPAINT list is kept as a separate output and not deleted.
- **L1 logistic on Branch B gives no lift:** precision is 0.83 at every cut-off, and all repaints score TOP.
  - The score is reported for information only.
  - Branch B is decided by its rule plus the 2023 check.

**In short:** Branch B added **269 real new buildings** that Branch A had missed.

---

## 5. Combined output (`p5_score_combine.py`)

| final_class | From | Meaning |
|---|---|---|
| NEW_OPEN | Branch A, score ≥ CUTOFF | New construction on open land |
| NEW_INFILL | Branch B, not a building in 2023 | New building inside a built-up area |
| REPAINT | Branch B, building existed in 2023 | Roof repaint or renovation (separate list) |
| DROPPED | Branch A, score < CUTOFF | Kept for audit only |

Files written to `outputs/`:

| File | Contents |
|---|---|
| `dw_patches.geojson` | Branch A patches |
| `dw_funnel.csv` | Pixels surviving each Branch A rule step |
| `infill_candidates.geojson` | Branch B Stage 1 candidates |
| `infill_patches.geojson` | Branch B patches after the five checks |
| `*_features.csv` | 32 features per patch |
| `infill_openbuildings.csv` | 2023 building check results |
| `combined_patches.geojson/.csv` | Every patch with id, branch, village, area, score, tier, final_class |
| `village_summary.csv` | Per village: NEW_OPEN, NEW_INFILL, REPAINT, NEW_TOTAL, new area. Sorted, this is the village ranking |

---

## 6. How to run

```bash
pip install -r requirements.txt            # earthengine-api, pandas, numpy (+ scikit-learn only for train_L1.py)
earthengine authenticate                   # Google account with Earth Engine access
export GEE_PROJECT=<your-ee-cloud-project>
cd pipeline
export VILLAGES=627965,627964,627981,627951,627966,627995   # 6 pilot villages (Ernakulam). Or: export DISTRICT=Ernakulam
python p1_dw_rule.py          # Branch A rule            -> dw_patches.geojson
python p2_infill_rule.py      # Branch B rule (needs p1) -> infill_patches.geojson
python p3_features.py dw      # features for Branch A
python p3_features.py infill  # features for Branch B
python p4_openbuildings.py    # 2023 building check for Branch B
python p5_score_combine.py    # scoring + merge          -> combined_patches + village_summary
python evaluate.py labels.csv # optional: needs id,label columns
```

Or run `bash run_all.sh`.

Options:
- Change the cut-off with `CUTOFF=0.65 python p5_score_combine.py`.
- Change the years with `YEAR_BEFORE` and `YEAR_AFTER`.

**Check after a run:** on the 6 pilot villages, p2 should give about 4,588 candidates and 329 selected. Small differences are possible because Earth Engine collections get reprocessed.

Pilot village codes:

| Code | Village |
|---|---|
| 627965 | Karukutty |
| 627964 | Parakkadavu |
| 627981 | Kunnukara |
| 627951 | Kizhakkambalam |
| 627966 | Mookkannoor |
| 627995 | Edavanakkad |

Practical notes:
- A whole district is about 117 units. Run in batches of about 6 to 10 villages through `VILLAGES`, since Earth Engine quota and time limits apply.
- A non-commercial (student) Earth Engine project can hit its quota and switch to restricted mode. Use a paid or company project for district runs.

---

## 7. Known limits and next steps

1. **Rolling and hilly terrain:** Branch A precision is lower. A terrain-specific model or extra seasonal checks are needed.
2. **REPAINT list:** contains some real new buildings (64 of 93 in the pilot). Review it visually, or add a height or footprint-change check.
3. **Branch B so far:** validated only on the 6 pilot villages. Test on new villages before using district-wide numbers.
4. **Labels:** visual checks used 2025 vs 2026 high-resolution imagery (Esri Wayback / Google Earth historical). Label definitions are in section 1.
5. **Model:** retrain with `python train_L1.py` whenever new labelled patches are added to `training_data/training_patches.csv`.

## 8. Reference files (`reference_results/`)

| File | Contents |
|---|---|
| `infill_329_labels.csv` | Visual labels of the 329 Branch B patches (pilot) |
| `infill_329_openbuildings.csv` | Open Buildings overlap (`t23` = 2023 presence) |
| `infill_329_L1_scores.csv` | L1 scores of the Branch B patches |
| `ernakulam_plain_DW_patches_scored_labelled.csv` | Branch A plain-terrain patches with score, label and sample weight |
| `label_revisions_pilot.csv` | Label corrections made after the high-resolution recheck |
