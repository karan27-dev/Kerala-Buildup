#!/bin/bash
# plain_model: Branch A and Branch B on PLAIN villages (median slope < 5 deg), reported separately then summed.
# Usage: GEE_PROJECT=<project> VILLAGES=627557,628149 OUT_DIR=/path/out bash run_plain_model.sh
set -e
export DW_MIN_PX=${DW_MIN_PX:-3}          # 300 m2 minimum patch (3 x 10 m pixels)
HERE="$(cd "$(dirname "$0")" && pwd)"; mkdir -p "$OUT_DIR"
cd "$HERE/pipeline"
python p1_dw_rule.py                 # Branch A rule  -> dw_patches.geojson, dw_funnel.csv
python p2_infill_rule.py             # Branch B rule  -> infill_patches.geojson, infill_counts.csv
python p3_features.py dw             # Branch A features
python "$HERE/tools/pixel_values.py" # per-pixel change values for both branches
python - <<'PY'
import os, json, pandas as pd, sys
sys.path.insert(0, '.'); from l1_model import prep, score, load
O = os.environ['OUT_DIR']
pa = pd.DataFrame([f['properties'] for f in json.load(open(f'{O}/dw_patches.geojson'))['features']])
x = prep(pd.read_csv(f'{O}/dw_features.csv').merge(pa[['id', 'area_m2']], on='id'))
x['score'] = score(x, load()); x[['id', 'area_m2', 'score']].round(3).to_csv(f'{O}/scores_A.csv', index=False)
print('Branch A scored', len(x))
PY
python "$HERE/tools/pixel_cards.py"  # Wayback before/after + pixel-layer cards and 8-card sheets for visual check
echo "Next: label sheets with tools/label_sheet.py, then run tools/metrics_ab.py inside $OUT_DIR"
echo "Done. Branch A: dw_patches.geojson + scores_A.csv ; Branch B: infill_patches.geojson ; cards/ sheets/ in $OUT_DIR"
