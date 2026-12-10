"""Branch A / Branch B per-pixel values (VILLAGES, OUT_DIR env): per-pixel (10 m) change values inside every Branch A and Branch B patch.
Branch A pixel value = DW P(built) rise Jan-Mar 2026 vs 2025 minus village drift (same as rule A2).
Branch B pixel value = Sentinel-2 brightness change z-score vs village (same as rule B2).
Out: OUT_DIR/pixels_A.csv, pixels_B.csv (id, lon, lat, value)"""
import sys, csv, json, ee
import os
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'pipeline'))
import os; pass
from config import *
import p2_infill_rule as P2
D = os.environ['OUT_DIR']
for code, _ in villages():
    g = geom(code)
    DW = ee.ImageCollection('GOOGLE/DYNAMICWORLD/V1')
    mm = lambda y, m: DW.filterBounds(g).filterDate(ee.Date.fromYMD(y, m, 1), ee.Date.fromYMD(y, m, 1).advance(1, 'month')).select('built').mean()
    base = ee.ImageCollection([mm(Y0, m) for m in MONTHS]).median(); now = ee.ImageCollection([mm(Y1, m) for m in MONTHS]).median()
    drift = {r['village_code']: float(r['drift_all']) for r in csv.DictReader(open(f'{D}/dw_funnel.csv'))}[str(code)]
    rise = now.subtract(base).subtract(drift).rename('v')
    A0, A1 = P2.s2(f'{Y0}-01-01', f'{Y0}-04-01'), P2.s2(f'{Y1}-01-01', f'{Y1}-04-01')
    d_b = A1.select('bright').subtract(A0.select('bright')); sb = P2.stats(d_b.rename('x'), g)
    zb = d_b.subtract(sb['x_p50']).divide(max((sb['x_p84'] - sb['x_p16']) / 2, 1e-4)).rename('v')
    for img, gj, br in [(rise, 'dw_patches.geojson', 'A'), (zb, 'infill_patches.geojson', 'B')]:
        F = [f for f in json.load(open(f'{D}/{gj}'))['features'] if int(f['properties']['village_code']) == code]
        rows = []
        for i in range(0, len(F), 40):
            fc = ee.FeatureCollection([ee.Feature(ee.Geometry(f['geometry']), {'id': f['properties']['id']}) for f in F[i:i + 40]])
            rows += img.sampleRegions(fc, ['id'], 10, projection=ee.Projection(CRS).atScale(10), geometries=True).getInfo()['features']
        out = f'{D}/pixels_{br}.csv'; new = not os.path.exists(out)
        w = csv.writer(open(out, 'a'))
        if new: w.writerow(['id', 'lon', 'lat', 'value'])
        for x in rows: w.writerow([x['properties']['id'], *x['geometry']['coordinates'], round(x['properties']['v'], 4)])
        print(code, br, len(rows), flush=True)
