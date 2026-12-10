"""New test village: score Branch A (L1 v3) and draw pixel-layer cards for every Branch A and Branch B patch.
Card = Wayback before (Dec 2024-Apr 2025) | Wayback after (Dec 2025-Apr 2026) | after + every 10 m change pixel filled by its value.
Out: new_village/scores_A.csv, cards/<id>.jpg, sheets/S###.jpg (8 cards per sheet), sheet_index.json"""
import sys, os, csv, json, math
from concurrent.futures import ThreadPoolExecutor
from PIL import Image, ImageDraw, ImageFont
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import wb, wayback_pick as K
D = os.environ['OUT_DIR']; CD = f'{D}/cards'; SD = f'{D}/sheets'
os.makedirs(CD, exist_ok=True); os.makedirs(SD, exist_ok=True)
HN = '/System/Library/Fonts/HelveticaNeue.ttc'; F1 = ImageFont.truetype(HN, 19, index=1); F2 = ImageFont.truetype(HN, 14)
P = 300

GA = json.load(open(f'{D}/dw_patches.geojson'))['features']; GB = json.load(open(f'{D}/infill_patches.geojson'))['features']
SC = {r['id']: float(r['score']) for r in csv.DictReader(open(f'{D}/scores_A.csv'))}  # Branch A score from L1 v3 (computed separately)

PX = {}
for br in 'AB':
    for r in csv.DictReader(open(f'{D}/pixels_{br}.csv')): PX.setdefault(r['id'], []).append((float(r['lon']), float(r['lat']), float(r['value'])))

# colour ramps: value -> (r,g,b); 5 classes, light yellow -> dark red
RAMP = [(255, 255, 178), (254, 204, 92), (253, 141, 60), (240, 59, 32), (189, 0, 38)]
BRK = {'A': [0.15, 0.25, 0.35, 0.45, 0.55], 'B': [2.5, 4, 6, 9, 13]}
def col(v, br):
    b = BRK[br]; i = sum(v >= t for t in b[1:]); return RAMP[i] if v >= b[0] else (200, 200, 200)


def base_chip(rel, lon, lat, z):
    if not rel: return Image.new('RGB', (P, P), (225, 225, 225)), None
    return wb.chip(rel[1], lon, lat, {'type': 'Polygon', 'coordinates': [[[lon, lat]] * 2]}, z, size=P), None


def card(f, br):
    pr = f['properties']; pid = pr['id']; fn = f'{CD}/{pid}.jpg'
    if os.path.exists(fn): return
    lon, lat = K.cen(f['geometry']); area = float(pr['area_m2']); z = 18 if area < 6000 else (17 if area < 25000 else 16)
    s25 = K.choose(lon, lat, '2025-02-15', '2024-12-01', '2025-04-30', K.C25); s26 = K.choose(lon, lat, '2026-02-15', '2025-12-01', '2026-04-30', K.C26)
    im = Image.new('RGB', (3 * P + 20, P + 60), 'white'); d = ImageDraw.Draw(im)
    cx, cy = wb.txy(lon, lat, z); x0, y0 = cx - P / 2, cy - P / 2
    toxy = lambda a, b: (wb.txy(a, b, z)[0] - x0, wb.txy(a, b, z)[1] - y0)
    polys = f['geometry']['coordinates'] if f['geometry']['type'] == 'MultiPolygon' else [f['geometry']['coordinates']]
    for k, ((rel, fb), yr) in enumerate(zip([s25, s25 if False else s26, s26], ['2025', '2026', '2026'])):
        if k == 1: rel, fb = s26
        try: ch = wb.chip(rel[1], lon, lat, {'type': 'Polygon', 'coordinates': [[[lon, lat], [lon, lat]]]}, z, size=P) if rel else Image.new('RGB', (P, P), (225, 225, 225))
        except Exception: ch = Image.new('RGB', (P, P), (225, 225, 225))
        ch = ch.convert('RGBA'); ov = Image.new('RGBA', ch.size, (0, 0, 0, 0)); od = ImageDraw.Draw(ov)
        if k == 2:
            dla = 5 / 111320; dlo = 5 / (111320 * math.cos(math.radians(lat)))
            for a, b, v in PX.get(pid, []):
                q = [toxy(a - dlo, b + dla), toxy(a + dlo, b + dla), toxy(a + dlo, b - dla), toxy(a - dlo, b - dla)]
                od.polygon(q, fill=col(v, br) + (170,), outline=(0, 0, 0, 120))
        for poly in polys:
            pts = [toxy(a, b) for a, b in poly[0]]; od.line(pts + [pts[0]], fill=(0, 255, 255, 255) if k < 2 else (0, 0, 0, 255), width=2)
        ch = Image.alpha_composite(ch, ov).convert('RGB'); im.paste(ch, (k * (P + 10), 30))
        lab = ['before', 'after', 'after + change pixels'][k]
        d.text((k * (P + 10) + 2, P + 34), f"{lab}: {rel[0] if rel else 'n/a'}{' *' if fb else ''}", font=F2, fill=(180, 0, 0) if fb or not rel else (0, 0, 0))
    extra = f"score {SC.get(pid, float('nan')):.2f}" if br == 'A' else 'Branch B'
    d.text((4, 4), pid, font=F1, fill=(0, 0, 0)); d.text((300, 8), f"{int(area)} m²  ·  {len(PX.get(pid, []))} px  ·  {extra}", font=F2, fill=(60, 60, 60))
    im.save(fn, quality=86)


todo = [(f, 'A') for f in GA] + [(f, 'B') for f in GB]
with ThreadPoolExecutor(10) as ex: list(ex.map(lambda t: card(*t), todo))
ids = [f['properties']['id'] for f, _ in todo]; idx = {}
cw, ch = 3 * P + 20, P + 60
for s in range(0, len(ids), 8):
    sh = Image.new('RGB', (cw, 8 * (ch + 6)), 'white')
    for k, i in enumerate(ids[s:s + 8]): sh.paste(Image.open(f'{CD}/{i}.jpg'), (0, k * (ch + 6)))
    n = f'S{s // 8 + 1:02d}'; sh.save(f'{SD}/{n}.jpg', quality=82); idx[n] = ids[s:s + 8]
json.dump(idx, open(f'{D}/sheet_index.json', 'w')); print('cards', len(ids), 'sheets', len(idx))
