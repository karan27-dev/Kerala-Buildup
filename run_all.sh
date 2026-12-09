#!/bin/bash
# Usage: GEE_PROJECT=<project> VILLAGES=627965,627964 bash run_all.sh     (or DISTRICT=Ernakulam)
set -e
cd "$(dirname "$0")/pipeline"
python p1_dw_rule.py
python p2_infill_rule.py
python p3_features.py dw
python p3_features.py infill
python p4_openbuildings.py
python p5_score_combine.py
echo "Done. See outputs/village_summary.csv and outputs/combined_patches.geojson"
