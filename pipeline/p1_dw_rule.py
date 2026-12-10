"""STEP 1 - Branch A: Dynamic World rule -> candidate patches.
Per village (all thresholds in config.py):
  base  = median of monthly-mean DW P(built) for Jan, Feb, Mar of YEAR_BEFORE
  now   = same for YEAR_AFTER
  drift = village median of each change (removes whole-village shifts, e.g. a hazy year)
  keep pixel if  base < 0.30
             and (now - base - drift) >= 0.15
             and (Feb_after - Feb_before - driftFeb) >= 0.15
             and >= 2 of Jan/Feb/Mar have same-month rise (minus drift) >= 0.15     [persistence]
             and P(trees) falls (after - before - tree drift < 0)
  patch = 8-connected pixels, >= 4 px (400 m2)
No crops condition (tested 'crops must fall'; precision stayed <= 42 %, so not used).
Output: outputs/dw_patches.geojson, outputs/dw_funnel.csv
Run:  GEE_PROJECT=... VILLAGES=627965,627964 python p1_dw_rule.py"""
import ee, csv
from config import *
init()

DW = ee.ImageCollection('GOOGLE/DYNAMICWORLD/V1')


def mm(y, m, g, b='built'):
    s = ee.Date.fromYMD(y, m, 1)
    return DW.filterBounds(g).filterDate(s, s.advance(1, 'month')).select(b).mean()


def med(img, g):
    return ee.Number(img.reduceRegion(ee.Reducer.median(), g, 30, crs=CRS, maxPixels=1e9, tileScale=4).values().get(0))


def run(code):
    g = geom(code)
    M = {(y, m): mm(y, m, g) for y in (Y0, Y1) for m in MONTHS}
    T = {(y, m): mm(y, m, g, 'trees') for y in (Y0, Y1) for m in MONTHS}
    base = ee.ImageCollection([M[(Y0, m)] for m in MONTHS]).median()
    now = ee.ImageCollection([M[(Y1, m)] for m in MONTHS]).median()
    tb = ee.ImageCollection([T[(Y0, m)] for m in MONTHS]).median()
    tn = ee.ImageCollection([T[(Y1, m)] for m in MONTHS]).median()
    dm = {m: M[(Y1, m)].subtract(M[(Y0, m)]) for m in MONTHS}
    drift = ee.Dictionary({'all': med(now.subtract(base), g), 'tree': med(tn.subtract(tb), g),
                           **{str(m): med(dm[m], g) for m in MONTHS}}).getInfo()
    drift = {k: (v if v is not None else 0.0) for k, v in drift.items()}
    d = now.subtract(base).subtract(drift['all'])
    dc = {m: dm[m].subtract(drift[str(m)]) for m in MONTHS}
    hold = ee.Image(0)
    for m in MONTHS:
        hold = hold.add(dc[m].gte(DW_RISE_MIN).unmask(0))
    treefall = tn.subtract(tb).subtract(drift['tree']).lt(0)
    low = base.lt(DW_BASE_MAX)
    px = low.And(d.gte(DW_RISE_MIN)).And(dc[2].gte(DW_FEB_MIN)).And(hold.gte(DW_PERSIST_MONTHS)).And(treefall).unmask(0)
    size = px.selfMask().connectedPixelCount(256, True).unmask(0)
    conf = px.And(size.gte(DW_MIN_PX))
    steps = ee.Image.cat([low.rename('s1_base_lt_030'), low.And(d.gte(DW_RISE_MIN)).rename('s2_rise'),
                          low.And(d.gte(DW_RISE_MIN)).And(dc[2].gte(DW_FEB_MIN)).rename('s3_feb'),
                          low.And(d.gte(DW_RISE_MIN)).And(dc[2].gte(DW_FEB_MIN)).And(hold.gte(DW_PERSIST_MONTHS)).rename('s4_persist'),
                          px.rename('s5_trees_fall'), conf.rename('s6_patch_ge4')]).unmask(0)
    st = steps.reduceRegion(ee.Reducer.sum(), g, 10, crs=CRS, maxPixels=1e9, tileScale=4).getInfo()
    props = ee.Image.cat([base.rename('base'), now.rename('now'), d.rename('d'), dc[2].rename('dFeb'), tb.rename('t0'), tn.rename('t1')])
    pid = conf.selfMask().connectedComponents(ee.Kernel.square(1), 256).select('labels')
    polys = pid.addBands(conf.selfMask()).reduceToVectors(geometry=g, scale=10, crs=CRS, geometryType='polygon', eightConnected=True,
                                                          labelProperty='pid', reducer=ee.Reducer.count(), maxPixels=1e9, tileScale=4)
    pf = props.reduceRegions(polys, ee.Reducer.mean(), 10, crs=CRS, tileScale=4).getInfo()['features']
    return drift, st, pf


if __name__ == '__main__':
    pass
    feats, funnel = [], []
    for code, name in villages():
        drift, st, pf = run(code)
        ps = sorted([p for p in pf if p['properties']['count'] >= DW_MIN_PX], key=lambda p: -p['properties']['count'])
        for i, p in enumerate(ps, 1):
            q = p['properties']
            feats.append({'type': 'Feature', 'geometry': p['geometry'], 'properties': dict(
                id=f'DW-{code}-{i:03d}', branch='A_DW', village_code=code, village=name, area_m2=q['count'] * 100,
                base_before=round(q['base'], 3), now_after=round(q['now'], 3), rise=round(q['d'], 3), feb_rise=round(q['dFeb'], 3),
                trees_before=round(q['t0'], 3), trees_after=round(q['t1'], 3))})
        funnel.append(dict(village_code=code, village=name, patches=len(ps), **{k: round(v) for k, v in st.items()},
                           **{f'drift_{k}': round(v, 3) for k, v in drift.items()}))
        print(funnel[-1], flush=True)
    write_geojson(f'{OUT}/dw_patches.geojson', feats)
    w = csv.DictWriter(open(f'{OUT}/dw_funnel.csv', 'w'), fieldnames=list(funnel[0])); w.writeheader(); w.writerows(funnel)
    print('Branch A patches:', len(feats))
