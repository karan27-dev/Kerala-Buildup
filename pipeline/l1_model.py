"""L1 logistic model: feature prep + scoring from model/model_L1.json (numpy only, no sklearn needed to score)."""
import json, os
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
F = ['built_25_mean', 'built_26_mean', 'd_built', 'd_feb', 'built_26_max', 'd_trees', 'd_crops', 'd_bare', 'd_grass', 'd_shrub_and_scrub',
     'bare_26_mean', 'crops_25_mean', 'log_area', 'built_freq_25', 'built_freq_26', 'd_built_freq', 'd_trees_freq', 'd_bare_freq',
     'ctx_built_2km', 'ndvi_26', 'd_ndvi', 'ndbi_26', 'd_ndbi', 'bsi_26', 'd_bsi', 'bright_26', 'd_bright', 'd_swir', 'vv_26', 'd_vv', 'vh_26', 'd_vh']


def prep(d):
    """d: DataFrame of p3 features + area_m2 -> adds the derived (difference) features."""
    for c in ['trees', 'grass', 'crops', 'shrub_and_scrub', 'built', 'bare', 'water']:
        d[f'd_{c}'] = d[f'{c}_26_mean'] - d[f'{c}_25_mean']
    d['d_feb'] = d.built_f26_mean - d.built_f25_mean
    d['log_area'] = np.log10(d.area_m2.astype(float))
    for k in ('built', 'trees', 'bare', 'crops'):
        d[f'd_{k}_freq'] = d[f'{k}_freq_26'] - d[f'{k}_freq_25']
    for k in ('ndvi', 'ndbi', 'bsi', 'bright', 'swir', 'vv', 'vh'):
        d[f'd_{k}'] = d[f'{k}_26'] - d[f'{k}_25']
    return d


def load(path=None):
    return json.load(open(path or f'{os.path.dirname(HERE)}/model/model_L1.json'))


def score(d, m=None):
    """Return P(construction) for each row (NaN where a feature is missing)."""
    m = m or load()
    X = d[m['features']].values.astype(float)
    z = (X - np.array(m['scaler_mean'])) / np.array(m['scaler_scale'])
    s = 1 / (1 + np.exp(-(z @ np.array(m['coef']) + m['intercept'])))
    s[np.isnan(X).any(axis=1)] = np.nan
    return s


def tier(s, keep=0.40, high=0.50, top=0.65):
    return np.where(np.isnan(s), 'NA', np.where(s >= top, 'TOP', np.where(s >= high, 'HIGH', np.where(s >= keep, 'KEEP', 'DROP'))))
