"""Esri Wayback helpers (copied from s27_tier_cards.py)."""
import io, re, math, datetime, requests
from PIL import Image, ImageDraw
S = requests.Session(); S.headers['User-Agent'] = 'geo-research-client/1.0'
S.mount('https://', requests.adapters.HTTPAdapter(pool_connections=32, pool_maxsize=128))
CFG = S.get('https://s3-us-west-2.amazonaws.com/config.maptiles.arcgis.com/waybackconfig.json', timeout=60).json()
REL = sorted([(re.search(r'\d{4}-\d{2}-\d{2}', v['itemTitle']).group(), int(k), v) for k, v in CFG.items() if re.search(r'\d{4}-\d{2}-\d{2}', v['itemTitle'])])
RID = {r[1]: r for r in REL}
PROBE = [r for r in REL if r[0] >= '2023-01-01']
TM = 'https://wayback.maptiles.arcgis.com/arcgis/rest/services/World_Imagery/MapServer/tilemap'
def dms(v, p, n):
    h = p if v >= 0 else n; v = abs(v); d = int(v); m = int((v - d) * 60); s = (v - d - m / 60) * 3600; return f"{d}°{m:02d}'{s:04.1f}\"{h}"
def txy(lon, lat, z):
    n = 2 ** z; return ((lon + 180) / 360 * n * 256, (1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n * 256)
def capture(rel, lon, lat):
    base = rel[2]['metadataLayerUrl'].rstrip('/')
    for lyr in (4, 5, 6, 3):
        try:
            q = S.get(f'{base}/{lyr}/query', params=dict(geometry=f'{lon},{lat}', geometryType='esriGeometryPoint', inSR=4326, spatialRel='esriSpatialRelIntersects', outFields='SRC_DATE2', returnGeometry='false', f='json'), timeout=30).json()
            if q.get('features'): return datetime.datetime.fromtimestamp(q['features'][0]['attributes']['SRC_DATE2'] / 1000, datetime.UTC).strftime('%Y-%m-%d')
        except Exception: pass
def timeline(lon, lat):
    """Distinct Wayback imagery at the site: probe every release since 2023, keep the release that actually serves the tile."""
    fx, fy = txy(lon, lat, 17); x, y = int(fx // 256), int(fy // 256)
    def probe(r):
        try:
            t = S.get(f'{TM}/{r[1]}/17/{y}/{x}', timeout=20).json()
            return (t.get('select') or [r[1]])[0] if t.get('data', [0])[0] else None
        except Exception: return None
    ids = {i for i in map(probe, PROBE) if i in RID}
    caps = {}
    for i in ids:
        d = capture(RID[i], lon, lat)
        if d and d >= '2022-06-01' and d not in caps: caps[d] = RID[i]
    return sorted(caps.items())
def chip(rel, lon, lat, geom, z, size=228):
    cx, cy = txy(lon, lat, z); x0, y0 = int(cx - size / 2), int(cy - size / 2)
    tx0, ty0, tx1, ty1 = x0 // 256, y0 // 256, (x0 + size) // 256, (y0 + size) // 256
    im = Image.new('RGB', ((tx1 - tx0 + 1) * 256, (ty1 - ty0 + 1) * 256), (30, 30, 30)); url = rel[2]['itemURL']
    for i in range(tx0, tx1 + 1):
        for j in range(ty0, ty1 + 1):
            try: im.paste(Image.open(io.BytesIO(S.get(url.replace('{level}', str(z)).replace('{row}', str(j)).replace('{col}', str(i)), timeout=40).content)).convert('RGB'), ((i - tx0) * 256, (j - ty0) * 256))
            except Exception: pass
    im = im.crop((x0 - tx0 * 256, y0 - ty0 * 256, x0 - tx0 * 256 + size, y0 - ty0 * 256 + size)); d = ImageDraw.Draw(im)
    ps = geom['coordinates'] if geom['type'] == 'MultiPolygon' else [geom['coordinates']]
    for poly in ps:
        pts = [(txy(p, q, z)[0] - x0, txy(p, q, z)[1] - y0) for p, q in poly[0]]; d.line(pts + [pts[0]], fill=(255, 230, 0), width=2)
    return im
