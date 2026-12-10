"""STEP 2 - Branch B: infill (missed buildings) brightness rule. Needs outputs/dw_patches.geojson from step 1.
Why: in dense villages DW P(built) is already ~0.6-0.7 in the before-year, so a new house between houses does not raise it
and Branch A cannot fire. Here we use Sentinel-2 brightness change directly, ONLY outside Branch-A patches (+20 m).

Stage 1 - candidates (pixel level, per village)
  bright   = mean(B2,B3,B4) of Jan-Mar cloud-free median (Cloud Score+ cs_cdf >= 0.6)
  d_bright = bright_after - bright_before
  z_bright = (d_bright - village median) / ((p84 - p16)/2)            >= 2.5   (unusual for THIS village)
  persist  : same-month brightness rise > village p95 in >= 2 of Jan/Feb/Mar   (one cloudy/hazy image cannot trigger)
  support  : d_ndvi <= -0.05  OR  z_vh >= 1.5                                    (greenery lost or radar up)
  masks    : DW water before < 0.5,  bright_before < 0.14 (not already a bright roof), outside Branch A
  objects  : >= 2 connected px
Stage 2 - 5-check selection (patch means)
  d_bright >= 0.04, bright_after >= 0.10, d_ndvi <= -0.05, d_vh >= 0, area >= 300 m2
Output: outputs/infill_candidates.geojson (stage 1), outputs/infill_patches.geojson (stage 2), outputs/infill_counts.csv"""
import ee, csv
from config import *
init()

CSP = ee.ImageCollection('GOOGLE/CLOUD_SCORE_PLUS/V1/S2_HARMONIZED')
DW = ee.ImageCollection('GOOGLE/DYNAMICWORLD/V1')


def s2(a, b):
    c = (ee.ImageCollection('COPERNICUS/S2_SR_HARMONIZED').filterDate(a, b).linkCollection(CSP, ['cs_cdf'])
         .map(lambda i: i.updateMask(i.select('cs_cdf').gte(0.6)))).median()
    x = c.select(['B2', 'B3', 'B4', 'B8']).divide(10000)
    return x.select(['B2', 'B3', 'B4']).reduce(ee.Reducer.mean()).rename('bright').addBands(x.normalizedDifference(['B8', 'B4']).rename('ndvi'))


def s1(y):
    return (ee.ImageCollection('COPERNICUS/S1_GRD').filterDate(f'{y}-01-01', f'{y}-04-01').filter(ee.Filter.eq('instrumentMode', 'IW'))
            .filter(ee.Filter.listContains('transmitterReceiverPolarisation', 'VH')).select('VH').mean())


def dwm(y, b):
    return DW.filterDate(f'{y}-01-01', f'{y}-04-01').select(b).mean()


def stats(img, g):
    return img.reduceRegion(ee.Reducer.percentile([16, 50, 84, INF_PCTL]), g, 10, crs=CRS, maxPixels=1e9, tileScale=4).getInfo()


def selected(p):
    return (p['d_bright'] >= SEL_D_BRIGHT and p['bright_after'] >= SEL_BRIGHT_AFTER and p['d_ndvi'] <= SEL_D_NDVI
            and p['d_vh'] >= SEL_D_VH and p['area_m2'] >= SEL_AREA_M2)


if __name__ == '__main__':
    pass
    MON = {(y, m): s2(f'{y}-{m:02d}-01', ee.Date(f'{y}-{m:02d}-01').advance(1, 'month')) for y in (Y0, Y1) for m in MONTHS}
    A0, A1 = s2(f'{Y0}-01-01', f'{Y0}-04-01'), s2(f'{Y1}-01-01', f'{Y1}-04-01')
    d_b = A1.select('bright').subtract(A0.select('bright'))
    d_n = A1.select('ndvi').subtract(A0.select('ndvi'))
    d_vh = s1(Y1).subtract(s1(Y0))
    old = read_geojson(f'{OUT}/dw_patches.geojson')
    cands, sel, counts = [], [], []
    for code, name in villages():
        g = geom(code)
        mine = [f for f in old if f['properties']['village_code'] == code]
        oldmask = ee.Image(1)
        if mine:
            OLD = ee.FeatureCollection([ee.Feature(ee.Geometry(f['geometry'])) for f in mine])
            oldmask = ee.Image(0).paint(OLD.map(lambda f: f.buffer(INF_BUFFER_M)), 1).eq(0)
        sb = stats(d_b.rename('x'), g); sv = stats(d_vh.rename('x'), g)
        zb = d_b.subtract(sb['x_p50']).divide(max((sb['x_p84'] - sb['x_p16']) / 2, 1e-4))
        zv = d_vh.subtract(sv['x_p50']).divide(max((sv['x_p84'] - sv['x_p16']) / 2, 1e-4))
        hold = ee.Image(0)
        for m in MONTHS:
            dm = MON[(Y1, m)].select('bright').subtract(MON[(Y0, m)].select('bright'))
            p = stats(dm.rename('x'), g)[f'x_p{INF_PCTL}']
            hold = hold.add(dm.gt(p).unmask(0))
        cand = (zb.gte(INF_Z).And(hold.gte(2)).And(d_n.lte(INF_SUPPORT_NDVI).Or(zv.gte(INF_SUPPORT_ZVH)))
                .And(dwm(Y0, 'water').lt(INF_WATER_MAX)).And(A0.select('bright').lt(INF_BRIGHT0_MAX)).And(oldmask)).unmask(0).clip(g)
        size = cand.selfMask().connectedPixelCount(64, True).unmask(0)
        cand = cand.And(size.gte(INF_MIN_PX))
        pid = cand.selfMask().connectedComponents(ee.Kernel.square(1), 64).select('labels')
        polys = pid.addBands(cand.selfMask()).reduceToVectors(geometry=g, scale=10, crs=CRS, geometryType='polygon', eightConnected=True,
                                                              labelProperty='pid', reducer=ee.Reducer.count(), maxPixels=1e9, tileScale=4)
        props = ee.Image.cat([d_b.rename('d_bright'), zb.rename('z_bright'), d_n.rename('d_ndvi'), d_vh.rename('d_vh'),
                              A0.select('bright').rename('bright_before'), A1.select('bright').rename('bright_after'),
                              dwm(Y0, 'built').rename('dw_built_before'), dwm(Y1, 'built').rename('dw_built_after')])
        pf = props.reduceRegions(polys, ee.Reducer.mean(), 10, crs=CRS, tileScale=4).getInfo()['features']
        pf = sorted(pf, key=lambda f: -(f['properties'].get('z_bright') or 0))
        ns = 0
        for i, f in enumerate(pf, 1):
            q = f['properties']
            pr = dict(id=f'INF-{code}-{i:03d}', branch='B_INFILL', village_code=code, village=name, area_m2=q['count'] * 100,
                      **{k: round(q.get(k) or 0, 3) for k in ('z_bright', 'd_bright', 'd_ndvi', 'd_vh', 'bright_before', 'bright_after',
                                                             'dw_built_before', 'dw_built_after')})
            ft = {'type': 'Feature', 'geometry': f['geometry'], 'properties': pr}
            cands.append(ft)
            if selected(pr):
                sel.append(ft); ns += 1
        counts.append(dict(village_code=code, village=name, candidates=len(pf), selected=ns))
        print(counts[-1], flush=True)
    write_geojson(f'{OUT}/infill_candidates.geojson', cands)
    write_geojson(f'{OUT}/infill_patches.geojson', sel)
    w = csv.DictWriter(open(f'{OUT}/infill_counts.csv', 'w'), fieldnames=list(counts[0])); w.writeheader(); w.writerows(counts)
    print('Branch B candidates', len(cands), 'selected', len(sel))
