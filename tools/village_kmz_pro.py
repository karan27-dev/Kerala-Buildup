"""plain_model: detailed KMZ for ONE village.
- village boundary polygon
- Branch A / Branch B folders; every patch is its own folder containing:
    * 10 m change pixels as filled squares (colour = evaluation tag TP/FP/FN/TN)
    * patch outline + point with popup (label, meaning, tag, score, area, pixels, card image)
    * Wayback BEFORE and AFTER image as GroundOverlays (switched off; tick to see that patch's imagery)
- Tag at Branch A cut-off (default 0.48): TP kept+construction, FP kept+not, FN dropped+construction, TN dropped+not.
  Branch B keeps every patch: TP or FP.
Run inside OUT_DIR. Usage: python village_kmz_pro.py <village_code> [cutoff] [out_dir]"""
import os, sys, csv, json, math, zipfile, html, datetime, io
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import wb, wayback_pick as K
CODE = sys.argv[1]; CUT = float(sys.argv[2]) if len(sys.argv) > 2 else 0.48; OUT = sys.argv[3] if len(sys.argv) > 3 else 'kmz'
os.makedirs(OUT, exist_ok=True); E = html.escape; CHIP = 512
PKG = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

LAB = {'NEW': ('New built-up', 'New building / roof not there in 2025'), 'CLR': ('Construction / cleared plot', 'Land cleared or under construction'),
       'RENO': ('Renovation', 'Roof repaint / renovation of an existing building'), 'NC': ('No construction', 'No new building (bare soil, road, shadow, no change)'),
       'VEG': ('Vegetation / crop change', 'Trees cut or crop change'), 'NOIMG': ('No 2026 image', 'Not judged')}
TAG = {  # tag: (meaning, fill aabbggrr, line)
    'TP': ('True positive - kept by the model and real construction', 'c020c020', 'ff10a010'),
    'FP': ('False positive - kept by the model but not construction', 'c02020e0', 'ff1010c0'),
    'FN': ('False negative - real construction dropped by the Branch A score', 'c000c0ff', 'ff0090e0'),
    'TN': ('True negative - correctly dropped, not construction', 'a0a0a0a0', 'ff707070')}

lab = {r['id']: r['label'] for r in csv.DictReader(open('labels.csv'))}
sc = {r['id']: float(r['score']) for r in csv.DictReader(open('scores_A.csv'))}
px = {}
for b in 'AB':
    for r in csv.DictReader(open(f'pixels_{b}.csv')): px.setdefault(r['id'], []).append((float(r['lon']), float(r['lat']), float(r['value'])))
items = [(f, 'A') for f in json.load(open('dw_patches.geojson'))['features'] if str(f['properties']['village_code']) == CODE] + \
        [(f, 'B') for f in json.load(open('infill_patches.geojson'))['features'] if str(f['properties']['village_code']) == CODE]
VNAME = str(items[0][0]['properties']['village'])
vgeom = next(f['geometry'] for f in json.load(open(f'{PKG}/data/kerala_villages.geojson'))['features'] if f['properties']['VILLAGE_CODE'] == CODE)


def tag(pid, b):
    pos = lab.get(pid) in ('NEW', 'CLR')
    kept = True if b == 'B' else sc.get(pid, 0) >= CUT
    return ('TP' if pos else 'FP') if kept else ('FN' if pos else 'TN')
def rings(g): return [p[0] for p in (g['coordinates'] if g['type'] == 'MultiPolygon' else [g['coordinates']])]
def cen(g):
    P = [c for r in rings(g) for c in r]; return sum(x for x, _ in P) / len(P), sum(y for _, y in P) / len(P)
def crd(r): return ' '.join(f'{x:.7f},{y:.7f},0' for x, y in r)
def unproj(px_, py_, z):
    n = 256 * 2 ** z; lon = px_ / n * 360 - 180; lat = math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * py_ / n)))); return lon, lat


def chips(f):
    """Wayback before/after chips for one patch -> [(label, date, fallback, jpg bytes, (n,s,e,w))]."""
    pid = f['properties']['id']; lon, lat = cen(f['geometry']); a = float(f['properties']['area_m2']); z = 18 if a < 6000 else 17
    cx, cy = wb.txy(lon, lat, z); x0, y0 = cx - CHIP / 2, cy - CHIP / 2
    w, n = unproj(x0, y0, z); e, s = unproj(x0 + CHIP, y0 + CHIP, z)
    out = []
    for nm, args in [('before', ('2025-02-15', '2024-12-01', '2025-04-30', K.C25)), ('after', ('2026-02-15', '2025-12-01', '2026-04-30', K.C26))]:
        rel, fb = K.choose(lon, lat, *args)
        if not rel: continue
        try: im = wb.chip(rel[1], lon, lat, {'type': 'Polygon', 'coordinates': [[[lon, lat], [lon, lat]]]}, z, size=CHIP)
        except Exception: continue
        bio = io.BytesIO(); im.save(bio, 'JPEG', quality=82); out.append((nm, rel[0], fb, bio.getvalue(), (n, s, e, w)))
    return pid, out


with ThreadPoolExecutor(8) as ex: CH = dict(ex.map(chips, [f for f, _ in items]))

sty = ''.join(f'<Style id="px_{t}"><LineStyle><color>90000000</color><width>0.6</width></LineStyle><PolyStyle><color>{fl}</color></PolyStyle></Style>'
              f'<Style id="ol_{t}"><LineStyle><color>{ln}</color><width>2.5</width></LineStyle><PolyStyle><fill>0</fill></PolyStyle>'
              f'<IconStyle><color>{ln}</color><scale>0.8</scale><Icon><href>http://maps.google.com/mapfiles/kml/shapes/placemark_circle.png</href></Icon></IconStyle>'
              f'<LabelStyle><scale>0.75</scale></LabelStyle></Style>' for t, (_, fl, ln) in TAG.items())
sty += '<Style id="vb"><LineStyle><color>ffffffff</color><width>3</width></LineStyle><PolyStyle><fill>0</fill></PolyStyle></Style>'


def patch_folder(f, b, files):
    p = f['properties']; pid = p['id']; L = lab.get(pid, 'NOIMG'); T = tag(pid, b); g = f['geometry']; lon, lat = cen(g); P = px.get(pid, [])
    score = f'{sc[pid]:.2f}' if b == 'A' else 'Branch B keeps every patch (no score)'
    kept = 'KEPT' if T in ('TP', 'FP') else f'DROPPED (score < {CUT})'
    caps = {c[0]: c for c in CH.get(pid, [])}
    rows = [('Patch ID', pid), ('Branch', 'A - open land (Dynamic World rule + score)' if b == 'A' else 'B - infill (Sentinel-2 brightness rule)'),
            ('Evaluation', f'<b>{T}</b> - {TAG[T][0]}'), ('Model decision', kept), ('Visual label', f'<b>{L} - {LAB[L][0]}</b>'), ('Meaning', LAB[L][1]),
            ('Branch A score', score), ('Area', f"{int(float(p['area_m2'])):,} m²"), ('10 m pixels', f'{len(P)} ({len(P) * 100:,} m²)'),
            ('Pixel value', f"{'DW P(built) rise' if b == 'A' else 'brightness z-score'}: {min(v for *_, v in P):.2f} - {max(v for *_, v in P):.2f}" if P else '-'),
            ('Wayback before', caps['before'][1] + (' (outside window)' if caps['before'][2] else '') if 'before' in caps else 'n/a'),
            ('Wayback after', caps['after'][1] + (' (outside window)' if caps['after'][2] else '') if 'after' in caps else 'n/a'),
            ('Location', f'{lat:.6f}, {lon:.6f}')]
    tbl = ''.join(f'<tr><td style="color:#555;padding:2px 10px 2px 0;white-space:nowrap">{k}</td><td>{v}</td></tr>' for k, v in rows)
    img = f'<br><img src="files/{pid}_card.jpg" width="640">' if os.path.exists(f'cards/{pid}.jpg') else ''
    if img: files.append((f'cards/{pid}.jpg', f'files/{pid}_card.jpg'))
    desc = f'<![CDATA[<div style="font-family:Arial;font-size:12px;width:640px"><table>{tbl}</table>{img}<br><small>Tick "Wayback before / after" in this patch folder to see the imagery on the map.</small></div>]]>'
    sq = ''
    for x, y, _ in P:
        dy = 5 / 111320; dx = 5 / (111320 * math.cos(math.radians(y)))
        sq += f'<Polygon><outerBoundaryIs><LinearRing><coordinates>{crd([(x - dx, y + dy), (x + dx, y + dy), (x + dx, y - dy), (x - dx, y - dy), (x - dx, y + dy)])}</coordinates></LinearRing></outerBoundaryIs></Polygon>'
    ol = ''.join(f'<Polygon><outerBoundaryIs><LinearRing><coordinates>{crd(r)}</coordinates></LinearRing></outerBoundaryIs></Polygon>' for r in rings(g))
    name = f'{T} · {pid} · {L}' + (f' · {sc[pid]:.2f}' if b == 'A' else '')
    ov = ''
    for nm, d, fb, data, (n, s, e, w) in CH.get(pid, []):
        fn = f'files/{pid}_{nm}.jpg'; files.append((data, fn))
        ov += (f'<GroundOverlay><name>Wayback {nm} {d}{" *" if fb else ""}</name><visibility>0</visibility><drawOrder>{1 if nm == "before" else 2}</drawOrder>'
               f'<Icon><href>{fn}</href></Icon><LatLonBox><north>{n:.8f}</north><south>{s:.8f}</south><east>{e:.8f}</east><west>{w:.8f}</west></LatLonBox></GroundOverlay>')
    return (f'<Folder><name>{name}</name><open>0</open><description>{desc}</description>'
            f'<Placemark><name>{name}</name><styleUrl>#ol_{T}</styleUrl><description>{desc}</description><MultiGeometry><Point><coordinates>{lon:.7f},{lat:.7f},0</coordinates></Point>{ol}</MultiGeometry></Placemark>'
            f'<Placemark><name>pixels ({len(P)})</name><styleUrl>#px_{T}</styleUrl><description>{desc}</description><MultiGeometry>{sq}</MultiGeometry></Placemark>{ov}</Folder>'), T


files = []; body = ''; cnt = {}
for b in 'AB':
    grp = {t: [] for t in TAG}
    for f, bb in items:
        if bb != b: continue
        xml, T = patch_folder(f, b, files); grp[T].append((sc.get(f['properties']['id'], 0), xml)); cnt[(b, T)] = cnt.get((b, T), 0) + 1
    sub = ''.join(f'<Folder><name>{t} ({len(v)}) - {TAG[t][0]}</name>{"".join(x for _, x in sorted(v, reverse=True))}</Folder>' for t, v in grp.items() if v)
    nb = sum(1 for _, bb in items if bb == b)
    body += f'<Folder><name>Branch {b} - {"open land" if b == "A" else "infill"} ({nb} patches)</name><open>1</open>{sub}</Folder>'

g = lambda b, t: cnt.get((b, t), 0)
TP, FP, FN, TN = (g('A', t) + g('B', t) for t in ('TP', 'FP', 'FN', 'TN'))
tpA, fpA, fnA, tnA = (g('A', t) for t in ('TP', 'FP', 'FN', 'TN'))
mt = lambda tp, fp, fn: (tp / max(tp + fp, 1), tp / max(tp + fn, 1))
pA, rA = mt(tpA, fpA, fnA); pB = g('B', 'TP') / max(g('B', 'TP') + g('B', 'FP'), 1); P_, R_ = mt(TP, FP, FN)
summary = (f'<table style="font-family:Arial;font-size:12px;border-collapse:collapse" border="1" cellpadding="4">'
           f'<tr><th></th><th>Patches</th><th>TP</th><th>FP</th><th>FN</th><th>TN</th><th>Precision</th><th>Recall</th></tr>'
           f'<tr><td>Branch A (score &ge; {CUT})</td><td>{tpA + fpA + fnA + tnA}</td><td>{tpA}</td><td>{fpA}</td><td>{fnA}</td><td>{tnA}</td><td>{pA:.2f}</td><td>{rA:.2f}</td></tr>'
           f'<tr><td>Branch B (all kept)</td><td>{g("B", "TP") + g("B", "FP")}</td><td>{g("B", "TP")}</td><td>{g("B", "FP")}</td><td>0</td><td>0</td><td>{pB:.2f}</td><td>-</td></tr>'
           f'<tr><td><b>A + B combined</b></td><td>{len(items)}</td><td><b>{TP}</b></td><td><b>{FP}</b></td><td><b>{FN}</b></td><td><b>{TN}</b></td><td><b>{P_:.2f}</b></td><td><b>{R_:.2f}</b></td></tr></table>')
legend = ''.join(f'<tr><td style="background:#{fl[6:8]}{fl[4:6]}{fl[2:4]};width:18px"></td><td><b>{t}</b></td><td>{m}</td></tr>' for t, (m, fl, _) in TAG.items())
info = (f'<![CDATA[<div style="font-family:Arial;font-size:12px;width:620px"><h3 style="margin:0">{E(VNAME)} - plain_model 2025-26</h3>'
        f'Construction = NEW + CLR (visual check on Esri Wayback). Pixel squares = 10 m change pixels, colour = evaluation tag.<br><br>{summary}<br>'
        f'<table>{legend}</table><br>Each patch folder holds its Wayback before / after image (switched off). Generated {datetime.date.today()}.</div>]]>')
vb = ''.join(f'<Polygon><outerBoundaryIs><LinearRing><coordinates>{crd(r)}</coordinates></LinearRing></outerBoundaryIs></Polygon>' for r in rings(vgeom))
doc = (f'<?xml version="1.0" encoding="UTF-8"?><kml xmlns="http://www.opengis.net/kml/2.2"><Document><name>{E(VNAME)} - plain_model (A + B, cut-off {CUT})</name>'
       f'<open>1</open><description>{info}</description>{sty}'
       f'<Placemark><name>{E(VNAME)} village boundary</name><styleUrl>#vb</styleUrl><description>{info}</description><MultiGeometry>{vb}</MultiGeometry></Placemark>{body}</Document></kml>')
fn = f"{OUT}/{VNAME.replace(' ', '_')}_plain_model_eval.kmz"
with zipfile.ZipFile(fn, 'w', zipfile.ZIP_DEFLATED) as z:
    z.writestr('doc.kml', doc)
    for src, dst in files:
        if isinstance(src, bytes): z.writestr(dst, src)
        else: z.write(src, dst)
print(fn, f'{os.path.getsize(fn) / 1e6:.1f} MB', '| A+B TP', TP, 'FP', FP, 'FN', FN, 'TN', TN, f'P {P_:.2f} R {R_:.2f}')
