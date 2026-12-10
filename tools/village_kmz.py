"""plain_model: one KMZ per village with every Branch A and Branch B patch.
Each patch = its 10 m change pixels (filled, colour by visual label) + outline + popup (label meaning, branch, area,
pixel count, Branch A score, Wayback card). Folders: Branch A / Branch B, each split by label.
Run inside OUT_DIR (needs dw_patches.geojson, infill_patches.geojson, scores_A.csv, labels.csv, pixels_A.csv, pixels_B.csv, cards/).
Usage: python village_kmz.py [out_folder]   -> <out_folder>/<Village>_plain_model.kmz"""
import os, sys, csv, json, math, zipfile, html, datetime
OUT = sys.argv[1] if len(sys.argv) > 1 else 'kmz'; os.makedirs(OUT, exist_ok=True)
E = html.escape

LAB = {  # label: (title, meaning, KML colour aabbggrr fill, outline)
    'NEW': ('New built-up', 'New building / roof that was not there in 2025', 'c02020e0', 'ff1010b0'),
    'CLR': ('Construction / cleared plot', 'Land cleared or under construction for a building (CLR)', 'c000a5ff', 'ff0070c0'),
    'RENO': ('Renovation (existing building)', 'Roof repaint or renovation of a building already there in 2025 (RENO)', 'c0e0a030', 'ffa06010'),
    'NC': ('No construction', 'No new building: bare soil, road, shadow or no visible change (NC)', 'a0a0a0a0', 'ff606060'),
    'VEG': ('Vegetation / crop change', 'Trees cut or crop change, not construction (VEG)', 'b040b040', 'ff207020'),
    'NOIMG': ('No 2026 image', 'No usable 2026 Wayback image, not judged (NOIMG)', 'a0ffffff', 'ff909090'),
}
ORDER = ['NEW', 'CLR', 'RENO', 'NC', 'VEG', 'NOIMG']
BR = {'A': ('Branch A - open land (Dynamic World rule + Branch A score)', 'DW P(built) rise'),
      'B': ('Branch B - infill in built-up area (Sentinel-2 brightness rule)', 'brightness change z-score')}

lab = {r['id']: r['label'] for r in csv.DictReader(open('labels.csv'))}
sc = {r['id']: float(r['score']) for r in csv.DictReader(open('scores_A.csv'))}
px = {}
for b in 'AB':
    for r in csv.DictReader(open(f'pixels_{b}.csv')): px.setdefault(r['id'], []).append((float(r['lon']), float(r['lat']), float(r['value'])))
feats = [(f, 'A') for f in json.load(open('dw_patches.geojson'))['features']] + [(f, 'B') for f in json.load(open('infill_patches.geojson'))['features']]
vil = {}
for f, b in feats: vil.setdefault(str(f['properties']['village']), []).append((f, b))


def rings(g): return [p[0] for p in (g['coordinates'] if g['type'] == 'MultiPolygon' else [g['coordinates']])]
def cen(g):
    P = [c for r in rings(g) for c in r]; return sum(x for x, _ in P) / len(P), sum(y for _, y in P) / len(P)
def coords(r): return ' '.join(f'{x:.7f},{y:.7f},0' for x, y in r)


def styles():
    s = ''
    for k, (_, _, fill, line) in LAB.items():
        s += f'<Style id="px_{k}"><LineStyle><color>80000000</color><width>0.5</width></LineStyle><PolyStyle><color>{fill}</color></PolyStyle></Style>'
        s += f'<Style id="ol_{k}"><LineStyle><color>{line}</color><width>2.5</width></LineStyle><PolyStyle><fill>0</fill></PolyStyle>' \
             f'<IconStyle><scale>0</scale></IconStyle><LabelStyle><scale>0.7</scale></LabelStyle></Style>'
    return s


def placemark(f, b, has_card):
    p = f['properties']; pid = p['id']; L = lab.get(pid, 'NOIMG'); t, meaning = LAB[L][:2]
    g = f['geometry']; lon, lat = cen(g); P = px.get(pid, [])
    score = f'{sc[pid]:.2f}' if b == 'A' and pid in sc else ('n/a (Branch B has no score)' if b == 'B' else 'n/a')
    rows = [('Patch ID', pid), ('Branch', BR[b][0]), ('Visual label', f'<b>{L} - {t}</b>'), ('Meaning', meaning),
            ('Construction (NEW + CLR)', 'YES' if L in ('NEW', 'CLR') else 'NO'), ('Patch area', f"{int(float(p['area_m2'])):,} m²"),
            ('10 m change pixels', f'{len(P)} ({len(P) * 100:,} m²)'), ('Branch A score', score),
            ('Pixel value', f'{BR[b][1]}: min {min(v for *_, v in P):.2f}, max {max(v for *_, v in P):.2f}' if P else '-'),
            ('Location', f'{lat:.6f}, {lon:.6f}'), ('Village', E(str(p['village']))), ('Period', 'Jan-Mar 2025 vs Jan-Mar 2026')]
    tbl = ''.join(f'<tr><td style="color:#555;padding:2px 8px 2px 0">{k}</td><td>{v}</td></tr>' for k, v in rows)
    img = f'<br><img src="files/{pid}.jpg" width="620"><br><small>Esri Wayback: before | after | after + change pixels</small>' if has_card else ''
    desc = f'<![CDATA[<div style="font-family:Arial;font-size:12px"><table>{tbl}</table>{img}</div>]]>'
    pix = ''.join(f'<Polygon><outerBoundaryIs><LinearRing><coordinates>{coords(sq)}</coordinates></LinearRing></outerBoundaryIs></Polygon>'
                  for sq in [[(x - 5 / (111320 * math.cos(math.radians(y))), y + 5 / 111320), (x + 5 / (111320 * math.cos(math.radians(y))), y + 5 / 111320),
                              (x + 5 / (111320 * math.cos(math.radians(y))), y - 5 / 111320), (x - 5 / (111320 * math.cos(math.radians(y))), y - 5 / 111320),
                              (x - 5 / (111320 * math.cos(math.radians(y))), y + 5 / 111320)] for x, y, _ in P])
    ol = ''.join(f'<Polygon><outerBoundaryIs><LinearRing><coordinates>{coords(r)}</coordinates></LinearRing></outerBoundaryIs></Polygon>' for r in rings(g))
    name = f'{pid} · {L}' + (f' · {sc[pid]:.2f}' if b == 'A' and pid in sc else '')
    return (f'<Placemark><name>{name}</name><styleUrl>#ol_{L}</styleUrl><description>{desc}</description>'
            f'<MultiGeometry><Point><coordinates>{lon:.7f},{lat:.7f},0</coordinates></Point>{ol}</MultiGeometry></Placemark>'
            f'<Placemark><name>{pid} pixels</name><styleUrl>#px_{L}</styleUrl><description>{desc}</description><MultiGeometry>{pix}</MultiGeometry></Placemark>')


def legend():
    r = ''.join(f'<tr><td style="background:#{c[6:8]}{c[4:6]}{c[2:4]};width:18px"></td><td><b>{k}</b> {t}</td><td>{m}</td></tr>'
                for k, (t, m, c, _) in LAB.items())
    return f'<![CDATA[<div style="font-family:Arial;font-size:12px"><b>Legend - pixel colour = visual label</b><table>{r}</table>' \
           '<p>Each filled square = one 10 m Sentinel-2 / Dynamic World change pixel. Minimum patch size 300 m² (3 pixels).<br>' \
           'Branch A score: L1 logistic (v3), 0-1; recommended keep score ≥ 0.40.</p></div>]]>'


for v, items in vil.items():
    stat = lambda b, ks: sum(1 for f, bb in items if bb == b and lab.get(f['properties']['id']) in ks)
    nA = sum(1 for _, b in items if b == 'A'); nB = len(items) - nA
    summ = (f'Branch A: {nA} patches - NEW {stat("A", ["NEW"])}, CLR {stat("A", ["CLR"])}, RENO {stat("A", ["RENO"])}, NC/VEG {stat("A", ["NC", "VEG"])}\n'
            f'Branch B: {nB} patches - NEW {stat("B", ["NEW"])}, CLR {stat("B", ["CLR"])}, RENO {stat("B", ["RENO"])}, NC/VEG {stat("B", ["NC", "VEG"])}\n'
            f'Total construction (NEW + CLR): {stat("A", ["NEW", "CLR"]) + stat("B", ["NEW", "CLR"])} of {len(items)} patches')
    body = ''; cards = []
    for b in 'AB':
        sub = ''
        for L in ORDER:
            grp = [f for f, bb in items if bb == b and lab.get(f['properties']['id'], 'NOIMG') == L]
            if not grp: continue
            pms = ''
            for f in sorted(grp, key=lambda f: -sc.get(f['properties']['id'], 0)):
                pid = f['properties']['id']; hc = os.path.exists(f'cards/{pid}.jpg'); cards += [pid] if hc else []
                pms += placemark(f, b, hc)
            sub += f'<Folder><name>{L} - {LAB[L][0]} ({len(grp)})</name><open>0</open>{pms}</Folder>'
        n = sum(1 for _, bb in items if bb == b)
        body += f'<Folder><name>{BR[b][0]} ({n})</name><open>1</open>{sub}</Folder>'
    doc = (f'<?xml version="1.0" encoding="UTF-8"?><kml xmlns="http://www.opengis.net/kml/2.2"><Document>'
           f'<name>{E(v)} - plain_model new construction 2025-26</name><open>1</open>'
           f'<description><![CDATA[<pre style="font-family:Arial">{E(summ)}</pre>Generated {datetime.date.today()}]]></description>{styles()}'
           f'<Folder><name>Legend and summary</name><description>{legend()}</description></Folder>{body}</Document></kml>')
    fn = f"{OUT}/{v.replace(' ', '_').replace('(', '').replace(')', '')}_plain_model.kmz"
    with zipfile.ZipFile(fn, 'w', zipfile.ZIP_DEFLATED) as z:
        z.writestr('doc.kml', doc)
        for pid in cards: z.write(f'cards/{pid}.jpg', f'files/{pid}.jpg')
    print(fn, len(items), 'patches;', summ.replace('\n', ' | '))
