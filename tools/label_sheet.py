"""usage: lab.py S01 'NEW NC CLR ...'  -> appends labels for the sheet's ids in order"""
import sys, json, csv, os
idx = json.load(open('sheet_index.json')); f = 'labels.csv'; new = not os.path.exists(f)
w = csv.writer(open(f, 'a'))
if new: w.writerow(['id', 'label'])
for s, labs in zip(sys.argv[1::2], sys.argv[2::2]):
    L = labs.split(); ids = idx[s]; assert len(L) == len(ids), (s, len(L), len(ids))
    for i, l in zip(ids, L): w.writerow([i, l])
print(sum(1 for _ in open(f)) - 1)
