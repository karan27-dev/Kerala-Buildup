"""Pilot 6 villages (Ernakulam): Branch A and Branch B reported SEPARATELY, then summed.
Plain black-and-white research-paper layout (no colour, no boxes). Headless Chrome -> PDF.
Branch A = Dynamic World rule + Branch A score (logistic, unit-held-out). Branch B = Sentinel-2 infill brightness rule.
Truth: human label from the review portal where present, else Claude visual check on Esri Wayback 2025 vs 2026.
Out: ernakulam/PDF_Reports/7_DW_Pilot/Pilot6_BranchA_BranchB_Report.pdf"""
import json, os, subprocess, datetime
from pathlib import Path
import numpy as np, pandas as pd
import matplotlib; matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Polygon as MPoly

ROOT = Path(os.environ.get('KERALA_ROOT', '.')); E = ROOT / 'district_run/ernakulam'; C = E / 'combined_plain'; P = E / 'dw_pilot'
OUT = E / 'PDF_Reports/7_DW_Pilot'; FIG = OUT / 'pilotAB_fig'; FIG.mkdir(parents=True, exist_ok=True)
CHROME = '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'
VIL = ['Karukutty', 'Parakkadavu', 'Kunnukara', 'Kizhakkambalam', 'Mookkannoor', 'Edavanakkad']
CODE = {k: str(v) for k, v in pd.read_csv(C / 'branchA_scored_v2.csv').query('set.str.startswith("Pilot")', engine='python').groupby('village').village_code.first().items()}
_OLD = {'Karukutty': '627965', 'Parakkadavu': '627964', 'Kunnukara': '627966', 'Kizhakkambalam': '627981',
        'Mookkannoor': '627951', 'Edavanakkad': '627995'}
POS = ['NEW', 'CLR']
H = {k: v['label'] for k, v in json.load(open(C / 'web/human_labels.json')).items()}

# ---------------- Branch A (pilot) ----------------
S = pd.read_csv(C / 'branchA_scored_v2.csv'); V = pd.read_csv(C / 'branchA_scored_v3.csv')
A = V.merge(S[['id', 'set', 'village']], on='id'); A = A[A.set.str.startswith('Pilot')].copy()
A['label'] = A.lab.fillna('UNSURE'); A['score'] = A.score_v3_oof; A['area'] = A.area_m2.astype(float)
# ---------------- Branch B (pilot) ----------------
B = pd.read_csv(P / 'infill/claude_labels_all.csv')
B['label'] = [H.get(i, l) for i, l in zip(B.id, B.claude_label)]
ga = {f['properties']['id']: f['properties']['area_m2'] for f in json.load(open(P / 'infill/infill_selected.geojson'))['features']}
B['area'] = B.id.map(ga).astype(float)
nB_h = sum(i in H for i in B.id); nA_h = int((A.src == 'human').sum())


def vtab(D):
    rows = []
    for v in VIL + ['Total']:
        g = D if v == 'Total' else D[D.village == v]; c = g.label.value_counts()
        pos = g.label.isin(POS); f = (lambda x: f'<b>{x}</b>') if v == 'Total' else (lambda x: x)
        rows.append([f(v)] + [f(x) for x in [len(g), f'{g.area.sum() / 1e4:.1f}', int(c.get('NEW', 0)), int(c.get('CLR', 0)),
                     int(pos.sum()), f'{g.area[pos].sum() / 1e4:.1f}', int(c.get('RENO', 0)), int(c.get('NC', 0)) + int(c.get('VEG', 0)),
                     int(c.get('UNSURE', 0)), f'{pos.sum() / max((g.label != "UNSURE").sum(), 1):.2f}']])
    return rows


VH = ['Village', 'Patches', 'Area (ha)', 'NEW', 'CLR', 'NEW + CLR', 'NEW + CLR area (ha)', 'RENO', 'NC / VEG', 'Unsure', 'Share NEW + CLR']
NUM = range(1, 11)

# ---------------- metrics ----------------
Aj = A[A.label != 'UNSURE']; yA = Aj.label.isin(POS)
Bj = B[B.label != 'UNSURE']; yB = Bj.label.isin(POS)
TPB, FPB = int(yB.sum()), int((~yB).sum()); TPB_area = Bj.area[yB].sum()
TOT = int(yA.sum()) + TPB  # all known construction patches found by either branch
TOT_area = Aj.area[yA].sum() + TPB_area
CUTS = [('Rule only', -1), ('&ge; 0.30', .30)] + [(f'&ge; {c:.2f}', c) for c in [round(.40 + i / 100, 2) for i in range(11)]] + [('&ge; 0.65', .65)]
arows, crows = [], []
for nm, c in CUTS:
    k = Aj.score >= c; tp, fp, fn, tn = int((k & yA).sum()), int((k & ~yA).sum()), int((~k & yA).sum()), int((~k & ~yA).sum())
    p, r = tp / max(tp + fp, 1), tp / max(tp + fn, 1)
    arows.append([nm, tp + fp, tp, fp, fn, tn, f'{p:.2f}', f'{r:.2f}', f'{2 * p * r / max(p + r, 1e-9):.2f}', f'{Aj.area[k & yA].sum() / 1e4:.1f}'])
    ctp = tp + TPB; ck = tp + fp + TPB + FPB
    crows.append([nm, tp + fp, TPB + FPB, ck, tp, TPB, ctp, fp + FPB, fn, tn, f'{ctp / ck:.2f}', f'{tp / TOT:.2f}', f'{ctp / TOT:.2f}', f'{(Aj.area[k & yA].sum() + TPB_area) / 1e4:.1f}'])
pB = TPB / (TPB + FPB)
brows = [['All Branch B patches', TPB + FPB, TPB, FPB, 0, 0, f'{pB:.2f}', f'{TPB_area / 1e4:.1f}'],
         ['of which NEW', int((Bj.label == 'NEW').sum()), '', '', '', '', '', f'{Bj.area[Bj.label == "NEW"].sum() / 1e4:.1f}'],
         ['of which CLR', int((Bj.label == 'CLR').sum()), '', '', '', '', '', f'{Bj.area[Bj.label == "CLR"].sum() / 1e4:.1f}']]
a50 = [r for r in arows if r[0] == '&ge; 0.50'][0]; c50 = [r for r in crows if r[0] == '&ge; 0.50'][0]
a0 = arows[0]; c0 = crows[0]

# per-village combined
comb = []
for v in VIL + ['Total']:
    ga_ = Aj if v == 'Total' else Aj[Aj.village == v]; gb = Bj if v == 'Total' else Bj[Bj.village == v]
    ya, yb = ga_.label.isin(POS), gb.label.isin(POS); ka = ga_.score >= .5
    f = (lambda x: f'<b>{x}</b>') if v == 'Total' else (lambda x: x)
    comb.append([f(v)] + [f(x) for x in [int(ya.sum()), int((ka & ya).sum()), int(yb.sum()), int((ka & ya).sum()) + int(yb.sum()),
                 int(ya.sum()) + int(yb.sum()), f'{(ga_.area[ka & ya].sum() + gb.area[yb].sum()) / 1e4:.1f}']])

# ---------------- figures (black and white) ----------------
plt.rcParams.update({'font.family': 'Times New Roman', 'font.size': 9, 'axes.edgecolor': 'black', 'axes.linewidth': .6,
                     'savefig.dpi': 220, 'savefig.bbox': 'tight'})
vil = {f['properties']['VILLAGE_CODE']: f['geometry'] for f in json.load(open(ROOT / 'combined_pipeline/data/kerala_villages.geojson'))['features']}
def rings(g): return [np.array(p[0]) for p in (g['coordinates'] if g['type'] == 'MultiPolygon' else [g['coordinates']])]
ga_geo = {f['properties']['id']: f['geometry'] for f in json.load(open(C / 'dw_patches.geojson'))['features']}
gb_geo = {f['properties']['id']: f['geometry'] for f in json.load(open(P / 'infill/infill_selected.geojson'))['features']}
la, lb = A.set_index('id').label.to_dict(), B.set_index('id').label.to_dict()
fig, axs = plt.subplots(2, 3, figsize=(7.2, 5.6))
for ax, v in zip(axs.flat, VIL):
    for r in rings(vil[CODE[v]]): ax.add_patch(MPoly(r, closed=True, fc='white', ec='black', lw=.6))
    for i in A[A.village == v].id:
        if i in ga_geo:
            pos = la[i] in POS
            for r in rings(ga_geo[i]): ax.add_patch(MPoly(r, closed=True, fc='#7f7f7f' if pos else 'white', ec='black', lw=.25))
    for i in B[B.village == v].id:
        if i in gb_geo:
            c = np.vstack(rings(gb_geo[i])).mean(0)
            ax.plot(*c, marker='^' if lb[i] in POS else 'x', ms=2.6 if lb[i] in POS else 2.2, mfc='black', mec='black', mew=.5, ls='')
    ax.autoscale_view(); ax.set_aspect(1 / np.cos(np.radians(10))); ax.set_xticks([]); ax.set_yticks([])
    ax.set_title(v, fontsize=9)
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
fig.legend(handles=[Patch(fc='#7f7f7f', ec='black', lw=.4, label='Branch A patch, NEW / CLR'), Patch(fc='white', ec='black', lw=.4, label='Branch A patch, other'),
                    Line2D([], [], marker='^', ls='', c='black', ms=4, label='Branch B patch, NEW / CLR'), Line2D([], [], marker='x', ls='', c='black', ms=4, label='Branch B patch, other')],
           loc='lower center', ncol=4, frameon=False, fontsize=8, bbox_to_anchor=(.5, -.01))
fig.tight_layout(rect=(0, .04, 1, 1)); fig.savefig(FIG / 'F1_maps.png'); plt.close(fig)

fig, ax = plt.subplots(figsize=(7, 2.8)); x = np.arange(len(VIL)); w = .38
na = [int(Aj[(Aj.village == v)].label.isin(POS).sum()) for v in VIL]; nb = [int(Bj[(Bj.village == v)].label.isin(POS).sum()) for v in VIL]
ax.bar(x - w / 2, na, w, color='white', edgecolor='black', hatch='////', lw=.6, label='Branch A (NEW + CLR)')
ax.bar(x + w / 2, nb, w, color='#404040', edgecolor='black', lw=.6, label='Branch B (NEW + CLR)')
for i in range(len(VIL)):
    ax.text(x[i] - w / 2, na[i] + 1.5, na[i], ha='center', fontsize=8); ax.text(x[i] + w / 2, nb[i] + 1.5, nb[i], ha='center', fontsize=8)
ax.set_xticks(x); ax.set_xticklabels(VIL); ax.set_ylabel('construction patches'); ax.spines[['top', 'right']].set_visible(False)
ax.legend(frameon=False, fontsize=8, loc='upper center', ncol=2, bbox_to_anchor=(.5, 1.14)); ax.set_ylim(0, max(na + nb) * 1.18); fig.savefig(FIG / 'F2_bars.png'); plt.close(fig)

fig, ax = plt.subplots(figsize=(7.2, 2.8)); plt.xticks(fontsize=7)
cl = [c for _, c in CUTS]; xs = ['rule'] + [f'{c:.2f}' for _, c in CUTS[1:]]
ra = [float(r[11]) for r in crows]; rc = [float(r[12]) for r in crows]; pc = [float(r[10]) for r in crows]
ax.plot(xs, ra, '--o', c='black', ms=3, lw=.9, label='recall, Branch A only')
ax.plot(xs, rc, '-o', c='black', ms=3, lw=1.2, label='recall, A + B')
ax.plot(xs, pc, ':s', c='black', ms=3, lw=.9, label='precision, A + B')
ax.set_ylim(0, 1.02); ax.set_xlabel('Branch A score cut-off'); ax.spines[['top', 'right']].set_visible(False)
ax.legend(frameon=False, fontsize=7.5, loc='lower left'); fig.savefig(FIG / 'F3_combined.png'); plt.close(fig)


# ---------------- HTML (plain research paper) ----------------
def table(head, rows, num=(), cap=''):
    h = ''.join(f'<th class="{"n" if i in num else ""}">{x}</th>' for i, x in enumerate(head))
    b = ''.join('<tr>' + ''.join(f'<td class="{"n" if i in num else ""}">{x}</td>' for i, x in enumerate(r)) + '</tr>' for r in rows)
    return f'<div style="break-inside:avoid"><p class="cap">{cap}</p><table><thead><tr>{h}</tr></thead><tbody>{b}</tbody></table></div>'
def fig(src, cap, w=100): return f'<figure><img src="pilotAB_fig/{src}" style="width:{w}%"><figcaption>{cap}</figcaption></figure>'


CSS = '''@page{size:A4;margin:22mm 20mm 20mm 20mm;@bottom-center{content:counter(page)}}
body{font-family:"Times New Roman",Times,serif;font-size:10.5pt;line-height:1.42;color:#000;margin:0}
h1{font-size:17pt;text-align:center;margin:0 0 6px;font-weight:bold;line-height:1.25}
.auth{text-align:center;font-size:10pt;margin-bottom:14px}
h2{font-size:12pt;margin:18px 0 6px;font-weight:bold} h3{font-size:10.5pt;margin:12px 0 4px;font-style:italic;font-weight:bold}
p{text-align:justify;margin:0 0 7px} .abs{margin:0 28px 10px;font-size:9.8pt} .abs b{font-variant:small-caps}
table{break-inside:avoid;border-collapse:collapse;width:100%;font-size:8.8pt;margin:2px 0 12px;border-top:1.4px solid #000;border-bottom:1.4px solid #000}
th{border-bottom:.8px solid #000;padding:3px 5px;text-align:left;font-weight:bold;vertical-align:bottom} td{padding:2.5px 5px;vertical-align:top}
.n{text-align:right} tr:last-child td{border-top:0} .cap{font-size:9pt;margin:8px 0 2px;text-align:left}
figure{break-inside:avoid;margin:8px 0 12px;text-align:center} figcaption{font-size:9pt;text-align:left;margin-top:3px}
.pb{page-break-before:always} ul{margin:0 0 7px 18px;padding:0} li{margin-bottom:3px;text-align:justify}
.eq{font-family:"Times New Roman",serif;margin:6px 24px;font-size:10pt}'''

doc = f'''<!doctype html><html><head><meta charset="utf-8"><title>Pilot 6 villages: Branch A and Branch B</title><style>{CSS}</style></head><body>
<h1>Detecting new buildings and construction in six plain villages of Ernakulam:<br>Branch A and Branch B results, separately and combined</h1>
<div class="auth">Kerala village built-up monitoring · January–March 2025 vs January–March 2026 · {datetime.date.today():%d %B %Y}</div>
<p class="abs"><b>Abstract.</b> We detect new construction with two independent branches. <i>Branch A</i> finds change on open land with the Dynamic World built probability and ranks each patch with the Branch A score. <i>Branch B</i> finds new roofs inside areas that were already built up, using a Sentinel-2 brightness rule. In six pilot villages Branch A produced {len(A)} patches, of which {int(yA.sum())} are new buildings or cleared construction sites (NEW + CLR). Branch B produced {len(B)} patches, of which {TPB} are NEW + CLR. The two branches do not overlap, so together they find {TOT} construction patches ({TOT_area / 1e4:.1f} ha). Branch B alone adds {TPB / TOT:.0%} of all construction found. Keeping every Branch A patch and every Branch B patch finds all {TOT} with precision {c0[10]}; applying the Branch A score at 0.50 keeps precision at {c50[10]} and still finds {c50[12]} of them.</p>

<h2>1. Introduction</h2>
<p>The aim is to find as many new buildings and construction sites as possible. One method cannot do this alone. Dynamic World sees a change when trees or open ground are replaced by built surface, but it does not see a new house added between existing houses, because the pixel was already "built". We therefore run two branches with different inputs and report each one on its own before adding them up.</p>

<h2>2. Study area</h2>
<p>Six villages in the plain terrain group of Ernakulam district (median slope below 5°): {', '.join(VIL)}. They cover inland Aluva and Kunnathunad, the Periyar side of Paravur, and the coastal island of Edavanakkad, from low to high building activity.</p>

<h2>3. Methods</h2>
<h3>3.1 Branch A: open land</h3>
{table(['Step', 'Filter', 'Threshold'], [
 ['A1', 'Not built in 2025', 'median Dynamic World P(built), Jan–Mar 2025 &lt; 0.30'],
 ['A2', 'Large rise', 'Jan–Mar 2026 minus 2025, minus village drift &ge; 0.15'],
 ['A3', 'February check', 'February 2026 minus February 2025, minus drift &ge; 0.15'],
 ['A4', 'Persistence', 'same-month rise &ge; 0.15 in at least 2 of January, February, March'],
 ['A5', 'Trees replaced', 'P(trees) falls from 2025 to 2026'],
 ['A6', 'Size', 'at least 4 connected 10 m pixels (400 m²)'],
 ['A7', 'Branch A score', 'logistic score from 32 Sentinel-1, Sentinel-2 and Dynamic World features; keep if &ge; cut-off']], cap='Table 1. Branch A filters.')}
<h3>3.2 Branch B: infill inside built-up areas</h3>
{table(['Step', 'Filter', 'Threshold'], [
 ['B1', 'Search area', 'only outside Branch A patches plus a 20 m buffer'],
 ['B2', 'Brightness jump', 'Sentinel-2 brightness change, robust z-score against the village &ge; 2.5'],
 ['B3', 'Persistence', 'same-month rise above the village 95th percentile in at least 2 of 3 months'],
 ['B4', 'Support', 'NDVI change &le; −0.05 or Sentinel-1 VH z-score &ge; 1.5'],
 ['B5', 'Exclusions', 'water probability &lt; 0.5; 2025 brightness &lt; 0.14; at least 2 pixels'],
 ['B6', 'Selection', 'Δbrightness &ge; 0.04, brightness 2026 &ge; 0.10, ΔNDVI &le; −0.05, ΔVH &ge; 0, area &ge; 300 m²']], cap='Table 2. Branch B filters.')}
<h3>3.3 Ground truth</h3>
<p>Every patch of both branches was checked on Esri Wayback imagery (0.3–0.5 m), one capture between December 2024 and April 2025 and one between December 2025 and April 2026. Labels: NEW (new building), CLR (land cleared or under construction), RENO (existing roof renovated), NC (no change), VEG (vegetation or crop change), Unsure (no usable 2026 image). {nA_h} Branch A and {nB_h} Branch B patches carry a human label; the rest were labelled by Claude. Construction = NEW + CLR.</p>

<h2>4. Results: Branch A</h2>
{table(VH, vtab(A), NUM, cap=f'Table 3. Branch A patches by village (all {len(A)} rule patches, before the score filter).')}
<p>Only {yA.mean():.0%} of the Branch A rule patches are construction; most of the rest are trees cut for crops or plantation (NC, VEG). The Branch A score removes these (Section 6).</p>

<h2>5. Results: Branch B</h2>
{table(VH, vtab(B), NUM, cap=f'Table 4. Branch B patches by village (all {len(B)} selected patches).')}
<p>Branch B patches are mostly real new buildings ({pB:.0%}); the main error is the renovation of an existing roof (RENO).</p>

<h2 class="pb">6. Combined result</h2>
{table(['Village', 'A: NEW + CLR (all)', 'A: NEW + CLR (score &ge; 0.50)', 'B: NEW + CLR', 'A (&ge; 0.50) + B', 'A (all) + B', 'Area A (&ge; 0.50) + B (ha)'], comb, range(1, 7), cap='Table 5. Construction patches found by each branch and by both together.')}
{fig('F1_maps.png', 'Figure 1. Branch A patches (polygons) and Branch B patches (triangles and crosses) in the six villages. Filled = NEW or CLR.')}
{fig('F2_bars.png', 'Figure 2. Construction patches (NEW + CLR) found by Branch A and by Branch B in each village.', 92)}

<h2 class="pb">7. Evaluation metrics</h2>
<h3>7.1 Branch A</h3>
{table(['Score cut-off', 'Kept', 'TP', 'FP', 'FN', 'TN', 'Precision', 'Recall', 'F1', 'TP area (ha)'], arows, range(1, 10), cap=f'Table 6. Branch A (cut-offs 0.40 to 0.50 in steps of 0.01), {len(Aj)} judged patches ({int(yA.sum())} construction). Recall is within the Branch A rule patches. Scores are unit-held-out.')}
<h3>7.2 Branch B</h3>
{table(['', 'Judged', 'TP (NEW + CLR)', 'FP', 'FN', 'TN', 'Precision', 'TP area (ha)'], brows, range(1, 8), cap=f'Table 7. Branch B, {len(Bj)} judged patches ({len(B) - len(Bj)} unsure excluded). Branch B has no score filter: every patch is kept, so FN = 0 and TN = 0 inside Branch B and recall cannot be measured inside Branch B alone.')}
<h3>7.3 Branch A and Branch B combined</h3>
<p>Because the two branches search different places, their results add up. We measure the share of construction found against all {TOT} construction patches known from either branch:</p>
<p class="eq">recall = (TP<sub>A</sub> + TP<sub>B</sub>) / (TP<sub>A</sub> + TP<sub>B</sub> + FN) = (TP<sub>A</sub> + TP<sub>B</sub>) / ({int(yA.sum())} + {TPB}),&nbsp;&nbsp;&nbsp;&nbsp;precision = (TP<sub>A</sub> + TP<sub>B</sub>) / (kept<sub>A</sub> + kept<sub>B</sub>)</p>
{table(['Branch A cut-off', 'Kept A', 'Kept B', 'Kept A + B', 'TP A', 'TP B', 'TP A + B', 'FP A + B', 'FN', 'TN', 'Precision A + B', 'Recall A only', 'Recall A + B', 'TP area A + B (ha)'], crows, range(1, 14), cap='Table 8. Combined evaluation. FN and TN come from Branch A only (patches dropped by the score); Branch B keeps every patch.')}
{fig('F3_combined.png', 'Figure 3. Share of all known construction found by Branch A alone and by Branch A + B, and the combined precision, at each Branch A cut-off.', 85)}

<h2>8. Conclusions</h2>
<ul><li>Branch A and Branch B find different buildings: Branch A finds construction on open land, Branch B finds new houses between existing ones. They are kept and reported separately and then summed.</li>
<li>Branch B contributes {TPB} of {TOT} construction patches ({TPB / TOT:.0%}); without it most new infill houses would be missed.</li>
<li>To maximise construction found, keep every Branch B patch and use a low Branch A cut-off. With the rule only, A + B finds all {TOT} known construction patches at precision {c0[10]}. At 0.40 the share found is {crows[2][12]} at precision {crows[2][10]}. At 0.50 it is {c50[12]} at {c50[10]}.</li>
<li>Remaining errors are crop and plantation clearing in Branch A and roof renovation in Branch B.</li></ul>
<h2>Limitations</h2>
<p>The truth is visual, from one Wayback image per year, and comes from two labellers (human and Claude). Recall is measured against construction found by either branch, so buildings missed by both are not counted. Counts are patches, not buildings.</p>
</body></html>'''
h = OUT / 'Pilot6_BranchA_BranchB_Report.html'; h.write_text(doc); pdf = OUT / 'Pilot6_BranchA_BranchB_Report.pdf'
subprocess.run([CHROME, '--headless=new', '--disable-gpu', '--no-pdf-header-footer', '--virtual-time-budget=8000', f'--print-to-pdf={pdf}', h.as_uri()], check=True, capture_output=True)
print(pdf); print('A', len(A), int(yA.sum()), 'B', len(B), TPB, 'TOT', TOT); print(pd.DataFrame(crows))
