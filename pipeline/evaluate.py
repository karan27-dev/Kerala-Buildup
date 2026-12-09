"""Evaluate against visual labels. labels CSV: id,label  (label in NEW, CLR, NC, VEG, RENO, UNSURE)
Positive = NEW or CLR (real new construction / land cleared for it). UNSURE is excluded.
Branch A: TP/FP/FN/TN and precision/recall at cut-offs 0.40/0.50/0.65/0.80 (+ rule only).
Branch B: precision of the rule, and after the Open Buildings existing-building removal.
Run: python evaluate.py my_labels.csv"""
import sys, pandas as pd
from config import OUT

L = pd.read_csv(sys.argv[1])[['id', 'label']]
P = pd.read_csv(f'{OUT}/combined_patches.csv').merge(L, on='id')
P = P[P.label != 'UNSURE']
P['pos'] = P.label.isin(['NEW', 'CLR'])
A = P[P.branch == 'A_DW']
if len(A):
    print(f'Branch A judged {len(A)}, construction {int(A.pos.sum())}, rule-only precision {A.pos.mean():.2f}')
    for c in (0.40, 0.50, 0.65, 0.80):
        k = A.score.fillna(1) >= c
        tp, fp, fn, tn = int((k & A.pos).sum()), int((k & ~A.pos).sum()), int((~k & A.pos).sum()), int((~k & ~A.pos).sum())
        print(f'  cut {c:.2f}: TP {tp} FP {fp} FN {fn} TN {tn} | precision {tp / max(tp + fp, 1):.2f} recall {tp / max(tp + fn, 1):.2f}')
B = P[P.branch == 'B_INFILL']
if len(B):
    k = B.final_class == 'NEW_INFILL'
    tp = int((k & B.pos).sum())
    print(f'Branch B judged {len(B)}: rule precision {B.pos.mean():.2f} | after 2023-building removal precision '
          f'{B[k].pos.mean():.2f}, kept {int(k.sum())}, true-new recall {tp / max(int(B.pos.sum()), 1):.2f}')
    print('  labels in REPAINT list:', B[~k].label.value_counts().to_dict())
