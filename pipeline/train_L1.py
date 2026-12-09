"""(Optional) Re-train the L1 logistic and re-export model/model_L1.json.
Training data: training_data/training_patches.csv = 560 Branch-A patches (Ernakulam: 6 pilot villages + 5 batch-2 villages),
labels NEW / CLR (construction, positive) vs NC / VEG (not construction); UNSURE rows are dropped -> 555 used.
Model: StandardScaler + LogisticRegression(penalty='l1', C=0.3, solver='liblinear') on the 32 features in l1_model.F.
Needs scikit-learn. Run: python train_L1.py"""
import json, os, warnings
import numpy as np, pandas as pd
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import StratifiedKFold, cross_val_predict
from sklearn.metrics import roc_auc_score
from l1_model import F, prep
warnings.filterwarnings('ignore')
PKG = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

d = prep(pd.read_csv(f'{PKG}/training_data/training_patches.csv'))
d = d[d.label != 'UNSURE'].dropna(subset=F)
y = d.label.isin(['NEW', 'CLR']).astype(int).values
pipe = make_pipeline(StandardScaler(), LogisticRegression(C=0.3, penalty='l1', solver='liblinear'))
oof = cross_val_predict(pipe, d[F].values, y, cv=StratifiedKFold(5, shuffle=True, random_state=0), method='predict_proba')[:, 1]
print('rows', len(y), 'positives', int(y.sum()), '5-fold OOF AUC', round(roc_auc_score(y, oof), 3))
for c in (0.40, 0.50, 0.65, 0.80):
    p = oof >= c; tp = int((p & (y == 1)).sum()); fp = int((p & (y == 0)).sum()); fn = int((~p & (y == 1)).sum())
    print(f'  cut {c:.2f}: precision {tp / max(tp + fp, 1):.2f} recall {tp / (tp + fn):.2f}')
pipe.fit(d[F].values, y)
sc, lr = pipe[0], pipe[1]
out = dict(features=F, scaler_mean=sc.mean_.tolist(), scaler_scale=sc.scale_.tolist(), coef=lr.coef_[0].tolist(),
           intercept=float(lr.intercept_[0]), C=0.3, penalty='l1', n_train=int(len(y)), positives=int(y.sum()),
           tiers=dict(DROP='<0.40', KEEP='0.40-0.50', HIGH='0.50-0.65', TOP='>=0.65'))
json.dump(out, open(f'{PKG}/model/model_L1.json', 'w'), indent=1)
print('non-zero weights:')
for f, w in sorted(zip(F, lr.coef_[0]), key=lambda t: -abs(t[1])):
    if abs(w) > 1e-6:
        print(f'  {f:20s} {w:+.3f}')
