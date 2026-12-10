"""Step 9: Branch A / Branch B metrics from labels.csv (run inside OUT_DIR after labelling).
Construction = NEW + CLR; NOIMG / UNSURE excluded. A+B recall is against all construction found by either branch.
Out: metrics.csv, summary_by_village.csv"""
import json, pandas as pd
P = ['NEW', 'CLR']
L = pd.read_csv('labels.csv').drop_duplicates('id', keep='last'); L = L[~L.label.isin(['NOIMG', 'UNSURE'])]
A = pd.read_csv('scores_A.csv').merge(L, on='id')
B = pd.DataFrame([f['properties'] for f in json.load(open('infill_patches.geojson'))['features']]).merge(L, on='id')
A['village_code'] = A.id.str.split('-').str[1]; B['village_code'] = B.village_code.astype(str)
rows = []
for br, T in [('A', A), ('B', B)]:
    for v, d in list(T.groupby('village_code')) + [('Total', T)]:
        rows.append(dict(branch=br, village_code=v, patches=len(d), NEW=int((d.label == 'NEW').sum()), CLR=int((d.label == 'CLR').sum()),
                         RENO=int((d.label == 'RENO').sum()), NC_VEG=int(d.label.isin(['NC', 'VEG']).sum()),
                         precision=round(d.label.isin(P).mean(), 3) if len(d) else None))
pd.DataFrame(rows).to_csv('summary_by_village.csv', index=False)
y = A.label.isin(P); TPB = int(B.label.isin(P).sum()); FPB = len(B) - TPB; TOT = int(y.sum()) + TPB
out = []
for c in [-1, .30] + [round(.40 + i / 100, 2) for i in range(11)] + [.60, .65]:
    k = A.score >= c; tp, fp, fn, tn = int((k & y).sum()), int((k & ~y).sum()), int((~k & y).sum()), int((~k & ~y).sum())
    out.append(dict(cutoff='rule' if c < 0 else c, TP=tp, FP=fp, FN=fn, TN=tn, precision_A=round(tp / max(tp + fp, 1), 3), recall_A=round(tp / max(tp + fn, 1), 3),
                    TP_B=TPB, FP_B=FPB, precision_AB=round((tp + TPB) / max(tp + fp + TPB + FPB, 1), 3), recall_AB=round((tp + TPB) / max(TOT, 1), 3)))
M = pd.DataFrame(out); M.to_csv('metrics.csv', index=False); print(M.to_string(index=False))
print(f'Branch B precision {TPB / max(len(B), 1):.3f} ({TPB} of {len(B)})')
