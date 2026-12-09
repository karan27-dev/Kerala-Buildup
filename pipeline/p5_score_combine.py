"""STEP 5 - Score both branches with the L1 logistic and build the ONE combined output.
Branch A (DW rule): L1 score decides. final = score >= CUTOFF (default 0.50; 0.40 = more recall, 0.65 = more precision).
Branch B (infill) : the 5-check rule decides (L1 gave no extra lift on infill: precision 0.83 at every cut-off, so the score is
                    reported for information only). Then the Open Buildings 2023 check:
                      existing = 1 -> class REPAINT (building already there, roof only brightened) -> removed from new list,
                                      kept in a separate repaint list (useful for paint targeting)
                      existing = 0 -> class NEW_INFILL
Final classes:
  NEW_OPEN    Branch A, score >= CUTOFF       new construction on open land / plots
  NEW_INFILL  Branch B, not existing in 2023  new building inside already-built area
  REPAINT     Branch B, existing in 2023      roof repaint / renovation (separate list)
  DROPPED     Branch A, score < CUTOFF        (kept in file for audit, not counted)
Outputs: outputs/combined_patches.geojson / .csv, outputs/village_summary.csv"""
import json, numpy as np, pandas as pd
from config import *
from l1_model import prep, score, tier, load

m = load()


def branch(name, gj, fe):
    feats = read_geojson(f'{OUT}/{gj}')
    props = pd.DataFrame([f['properties'] for f in feats])
    if not len(props):
        return feats, props
    x = pd.read_csv(f'{OUT}/{fe}').merge(props[['id', 'area_m2']], on='id', how='right')
    x = prep(x)
    x['score'] = score(x, m)
    props = props.merge(x[['id', 'score']], on='id', how='left')
    props['tier'] = tier(props.score.values, CUT_KEEP, CUT_HIGH, CUT_TOP)
    return feats, props


fa, A = branch('A', 'dw_patches.geojson', 'dw_features.csv')
fb, B = branch('B', 'infill_patches.geojson', 'infill_features.csv')
if len(A):
    A['final_class'] = np.where(A.score.fillna(1) >= CUTOFF, 'NEW_OPEN', 'DROPPED')   # missing features -> keep (rare)
if len(B):
    ob = pd.read_csv(f'{OUT}/infill_openbuildings.csv')
    B = B.merge(ob, on='id', how='left')
    B['final_class'] = np.where(B.existing.fillna(0) == 1, 'REPAINT', 'NEW_INFILL')
P = pd.concat([A, B], ignore_index=True)
P['score'] = P.score.round(3)
P.to_csv(f'{OUT}/combined_patches.csv', index=False)
geo = {f['properties']['id']: f['geometry'] for f in fa + fb}
rows = P.replace({np.nan: None}).to_dict('records')
write_geojson(f'{OUT}/combined_patches.geojson', [{'type': 'Feature', 'geometry': geo[r['id']], 'properties': r} for r in rows])

g = P.groupby(['village_code', 'village'])
S = pd.DataFrame({
    'A_rule_patches': g.apply(lambda d: (d.branch == 'A_DW').sum()),
    'NEW_OPEN': g.apply(lambda d: (d.final_class == 'NEW_OPEN').sum()),
    'NEW_INFILL': g.apply(lambda d: (d.final_class == 'NEW_INFILL').sum()),
    'REPAINT': g.apply(lambda d: (d.final_class == 'REPAINT').sum()),
    'new_area_m2': g.apply(lambda d: d.loc[d.final_class.isin(['NEW_OPEN', 'NEW_INFILL']), 'area_m2'].sum()),
}).reset_index()
S['NEW_TOTAL'] = S.NEW_OPEN + S.NEW_INFILL
S = S.sort_values('NEW_TOTAL', ascending=False)
S.to_csv(f'{OUT}/village_summary.csv', index=False)
print(P.final_class.value_counts().to_string())
print('cut-off', CUTOFF, '| villages', len(S), '| new total', int(S.NEW_TOTAL.sum()))
