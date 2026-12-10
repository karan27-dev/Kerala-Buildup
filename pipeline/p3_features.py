"""STEP 3 - 32 per-patch features for the L1 logistic model (same definitions used to train it).
Run on both branches:  python p3_features.py dw      -> outputs/dw_features.csv
                       python p3_features.py infill  -> outputs/infill_features.csv
Column suffix _25 = YEAR_BEFORE, _26 = YEAR_AFTER (names kept so they match the trained model).
Features come from: Dynamic World class probabilities (Jan-Mar median, Feb only, label frequency), Sentinel-2
(NDVI, NDBI, BSI, brightness, SWIR; Cloud Score+ masked), Sentinel-1 (VV, VH), and 2 km built-up context."""
import ee, csv, sys
from config import *
init()

which = sys.argv[1] if len(sys.argv) > 1 else 'dw'
SRC = {'dw': 'dw_patches.geojson', 'infill': 'infill_patches.geojson'}[which]
CL = ['water', 'trees', 'grass', 'flooded_vegetation', 'crops', 'shrub_and_scrub', 'built', 'bare']
DW = ee.ImageCollection('GOOGLE/DYNAMICWORLD/V1')
CSP = ee.ImageCollection('GOOGLE/CLOUD_SCORE_PLUS/V1/S2_HARMONIZED')


def mm(y, m):
    s = ee.Date.fromYMD(y, m, 1); return DW.filterDate(s, s.advance(1, 'month')).select(CL).mean()


def win(y):
    return ee.Filter.date(f'{y}-01-01', f'{y}-04-01')


def dwfreq(y, t):
    c = DW.filter(win(y)).select('label'); n = c.count()
    return ee.Image.cat([c.map(lambda i: i.eq(k)).sum().divide(n).rename(f'{nm}_freq_{t}') for k, nm in ((6, 'built'), (1, 'trees'), (7, 'bare'), (4, 'crops'))])


def s2(y, t):
    c = (ee.ImageCollection('COPERNICUS/S2_SR_HARMONIZED').filter(win(y)).linkCollection(CSP, ['cs_cdf'])
         .map(lambda i: i.updateMask(i.select('cs_cdf').gte(0.6)))).median()
    b = c.select(['B2', 'B3', 'B4', 'B8', 'B11']).divide(10000)
    bsi = b.expression('((s+r)-(n+bl))/((s+r)+(n+bl))', {'s': b.select('B11'), 'r': b.select('B4'), 'n': b.select('B8'), 'bl': b.select('B2')})
    return ee.Image.cat([b.normalizedDifference(['B8', 'B4']).rename(f'ndvi_{t}'), b.normalizedDifference(['B11', 'B8']).rename(f'ndbi_{t}'),
                         bsi.rename(f'bsi_{t}'), b.select(['B2', 'B3', 'B4']).reduce(ee.Reducer.mean()).rename(f'bright_{t}'),
                         b.select('B11').rename(f'swir_{t}')])


def s1(y, t):
    c = (ee.ImageCollection('COPERNICUS/S1_GRD').filter(win(y)).filter(ee.Filter.eq('instrumentMode', 'IW'))
         .filter(ee.Filter.listContains('transmitterReceiverPolarisation', 'VH')).select(['VV', 'VH']))
    return c.mean().rename([f'vv_{t}', f'vh_{t}'])


if __name__ == '__main__':
    pass
    feats = read_geojson(f'{OUT}/{SRC}')
    b0 = ee.ImageCollection([mm(Y0, m) for m in MONTHS]).median()
    b1 = ee.ImageCollection([mm(Y1, m) for m in MONTHS]).median()
    ctx = DW.filter(win(Y0)).select('built').mean().gte(0.5).focal_mean(1000, 'circle', 'meters').rename('ctx_built_2km')
    img = ee.Image.cat([b0.rename([f'{c}_25' for c in CL]), b1.rename([f'{c}_26' for c in CL]),
                        mm(Y0, 2).select(['built', 'crops', 'trees']).rename(['built_f25', 'crops_f25', 'trees_f25']),
                        mm(Y1, 2).select(['built', 'crops', 'trees']).rename(['built_f26', 'crops_f26', 'trees_f26']),
                        dwfreq(Y0, 25), dwfreq(Y1, 26), s2(Y0, 25), s2(Y1, 26), s1(Y0, 25), s1(Y1, 26), ctx])
    red = ee.Reducer.mean().combine(ee.Reducer.max().unweighted(), '', True)
    fc = ee.FeatureCollection([ee.Feature(ee.Geometry(f['geometry']), {'id': f['properties']['id']}) for f in feats])
    res = []
    for i in range(0, len(feats), 60):
        res += img.reduceRegions(ee.FeatureCollection(fc.toList(60, i)), red, 10, crs=CRS, tileScale=4).getInfo()['features']
        print('features', i, '/', len(feats), flush=True)
    short = ('built_freq', 'trees_freq', 'bare_freq', 'crops_freq', 'ndvi', 'ndbi', 'bsi', 'bright', 'swir', 'vv', 'vh', 'ctx')
    rows = []
    for f in res:
        p = f['properties']; r = {'id': p['id']}
        for k, v in p.items():
            if k == 'id':
                continue
            k2 = k.replace('_mean', '') if k.startswith(short) else k
            if k2.endswith('_max') and k2 != 'built_26_max':
                continue
            r[k2] = round(v, 4) if isinstance(v, (int, float)) else v
        rows.append(r)
    keys = ['id'] + sorted({k for r in rows for k in r} - {'id'})
    w = csv.DictWriter(open(f'{OUT}/{which}_features.csv', 'w'), fieldnames=keys); w.writeheader(); w.writerows(rows)
    print(which, 'patches', len(feats), 'feature rows', len(rows))
