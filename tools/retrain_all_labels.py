"""Retrain L1 on all Branch A plain labels: human > Claude-extra > Claude v2. Unit-held-out CV, export model_L1_v3.json."""
import json, sys, numpy as np, pandas as pd, warnings
warnings.filterwarnings('ignore')
import os
PKG = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, f'{PKG}/pipeline')
from l1_model import F, prep
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import GroupKFold, cross_val_predict
from sklearn.metrics import roc_auc_score
D = os.environ.get('LABEL_DIR', '.')   # folder with branchA_scored_v2.csv, branchA_features_all.csv, web/human_labels.json, A_verify/
S = pd.read_csv(f'{D}/branchA_scored_v2.csv')
H = json.load(open(f'{D}/web/human_labels.json'))
X = pd.read_csv(f'{D}/A_verify/claude_extra_labels.csv').set_index('id').label.to_dict()
def lab(r):
    if r.id in H: return H[r.id]['label'], 'human'
    if r.id in X: return X[r.id], 'claude_new'
    if isinstance(r.label_v2, str) and r.judged: return r.label_v2, 'claude'
    return None, None
S[['lab', 'src']] = S.apply(lambda r: pd.Series(lab(r)), axis=1)
print('label source:', S.src.value_counts(dropna=False).to_dict())
f = pd.read_csv(f'{D}/branchA_features_all.csv').merge(S[['id', 'village_code', 'lab', 'src', 'score']].rename(columns={'score':'old_score'}), suffixes=('_f',''), on='id')
f = prep(f)
d = f[f.lab.notna() & (f.lab != 'UNSURE')].dropna(subset=F)
y = d.lab.isin(['NEW', 'CLR']).astype(int).values
print('train rows', len(d), 'positives', y.sum(), f'({y.mean():.0%})')
g = d.village_code.values
pipe = lambda: make_pipeline(StandardScaler(), LogisticRegression(C=0.3, penalty='l1', solver='liblinear'))
oof = cross_val_predict(pipe(), d[F].values, y, cv=GroupKFold(5), groups=g, method='predict_proba')[:, 1]
old = d.old_score.values
print(f'AUC unit-held-out: new {roc_auc_score(y, oof):.3f} | old model {roc_auc_score(y, old):.3f}')
rows = []
for name, s in (('old', old), ('new', oof)):
    for c in (0.3, 0.4, 0.5, 0.6, 0.65):
        k = s >= c; tp = int((k & (y == 1)).sum()); fp = int((k & (y == 0)).sum()); fn = int((~k & (y == 1)).sum()); tn = int((~k & (y == 0)).sum())
        rows.append(dict(model=name, cut=c, TP=tp, FP=fp, FN=fn, TN=tn, precision=round(tp / max(tp + fp, 1), 3), recall=round(tp / max(tp + fn, 1), 3), F1=round(2 * tp / max(2 * tp + fp + fn, 1), 3)))
R = pd.DataFrame(rows); print(R.to_string(index=False)); R.to_csv(f'{D}/branchA_metrics_v3.csv', index=False)
m = pipe().fit(d[F].values, y); sc, lr = m[0], m[1]
json.dump(dict(features=F, scaler_mean=sc.mean_.tolist(), scaler_scale=sc.scale_.tolist(), coef=lr.coef_[0].tolist(), intercept=float(lr.intercept_[0]),
               C=0.3, penalty='l1', n_train=int(len(y)), positives=int(y.sum())), open(f'{D}/model_L1_v3.json', 'w'), indent=1)
f['score_v3'] = m.predict_proba(f[F].fillna(f[F].median()).values)[:, 1]
f.loc[f.id.isin(d.id), 'score_v3_oof'] = oof
f[['id', 'village_code', 'area_m2', 'lab', 'src', 'old_score', 'score_v3', 'score_v3_oof']].to_csv(f'{D}/branchA_scored_v3.csv', index=False)
print('top weights:', ', '.join(f'{a} {w:+.2f}' for a, w in sorted(zip(F, lr.coef_[0]), key=lambda t: -abs(t[1]))[:8]))
for c in (0.4, 0.5, 0.65):
    print(f'all 1626 patches, cut {c}: construction count {(f.score_v3 >= c).sum()}')
