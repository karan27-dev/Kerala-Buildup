"""Shared settings for the combined pipeline (Branch A: DW rule + L1 logistic, Branch B: infill brightness rule).

Environment variables
  GEE_PROJECT   Google Earth Engine cloud project id (required)
  VILLAGES      comma list of census VILLAGE_CODEs, e.g. "627965,627964"   (or use DISTRICT)
  DISTRICT      district name as in data/kerala_villages.geojson, e.g. "Ernakulam" (all named villages + towns of it)
  YEAR_BEFORE   default 2025      YEAR_AFTER  default 2026   (window = Jan-Mar of each year, dry season)
  OUT_DIR       default <package>/outputs
"""
import os, json, ee

PROJECT = os.environ.get('GEE_PROJECT')
HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.dirname(HERE)
OUT = os.environ.get('OUT_DIR', f'{PKG}/outputs')
os.makedirs(OUT, exist_ok=True)
Y0 = int(os.environ.get('YEAR_BEFORE', 2025))
Y1 = int(os.environ.get('YEAR_AFTER', 2026))
CRS = 'EPSG:32643'                      # UTM 43N (Kerala)
MONTHS = (1, 2, 3)                      # Jan-Mar, least cloud in Kerala

# ---------------- Branch A: Dynamic World rule (unchanged team rule) ----------------
DW_BASE_MAX = 0.30      # P(built) Jan-Mar before-year median must be below this (was not built)
DW_RISE_MIN = 0.15      # after-year minus before-year, minus village drift
DW_FEB_MIN = 0.15       # same check on February only
DW_PERSIST_MONTHS = 2   # >= 2 of Jan/Feb/Mar hold the +0.15 same-month rise
DW_MIN_PX = int(os.environ.get("DW_MIN_PX", 4))   # >= 4 connected 10 m pixels (400 m2); set 3 for 300 m2

# ---------------- L1 logistic tiers (applied to Branch A) ----------------
CUT_KEEP, CUT_HIGH, CUT_TOP = 0.40, 0.50, 0.65
CUTOFF = float(os.environ.get('CUTOFF', 0.50))   # final keep cut-off for Branch A (trade-off: 0.40 recall / 0.65 precision)

# ---------------- Branch B: infill brightness rule ----------------
INF_BUFFER_M = 20       # search only outside Branch-A patches buffered 20 m
INF_Z = 2.5             # robust z of brightness change vs village
INF_PCTL = 95           # monthly persistence: same-month rise above village p95 in >= 2 of 3 months
INF_SUPPORT_NDVI = -0.05
INF_SUPPORT_ZVH = 1.5
INF_WATER_MAX = 0.5
INF_BRIGHT0_MAX = 0.14  # not already very bright in before-year
INF_MIN_PX = 2
# final 5-check selection
SEL_D_BRIGHT = 0.04
SEL_BRIGHT_AFTER = 0.10
SEL_D_NDVI = -0.05
SEL_D_VH = 0.0
SEL_AREA_M2 = 300
# Open Buildings existing-building flag (roof repaint vs new)
OB_YEAR = 2023
OB_PRESENCE_EXISTING = 0.30


def init():
    if not PROJECT:
        raise SystemExit('Set GEE_PROJECT=<your earth engine cloud project>')
    ee.Initialize(project=PROJECT)
    ee.data.setMaxRetries(10)   # back off on "Too Many Requests" (restricted / busy projects)


_GJ = None
def _gj():
    global _GJ
    if _GJ is None:
        _GJ = json.load(open(f'{PKG}/data/kerala_villages.geojson'))
    return _GJ


def villages():
    """Return list of (code:int, name:str). Uses VILLAGES or DISTRICT env."""
    feats = _gj()['features']
    if os.environ.get('VILLAGES'):
        want = {int(x) for x in os.environ['VILLAGES'].split(',') if x.strip()}
        sel = [f for f in feats if int(f['properties']['VILLAGE_CODE']) in want]
    elif os.environ.get('DISTRICT'):
        d = os.environ['DISTRICT'].strip().lower()
        sel = [f for f in feats if (f['properties'].get('DISTRICT_NAME') or '').lower() == d]
    else:
        raise SystemExit('Set VILLAGES=code1,code2 or DISTRICT=<name>')
    out, seen = [], set()
    for f in sel:
        c = int(f['properties']['VILLAGE_CODE'])
        if c in seen:
            continue
        seen.add(c)
        out.append((c, f['properties'].get('VILLAGE_NAME') or f'town {c}'))
    return out


def geom(code):
    for f in _gj()['features']:
        if int(f['properties']['VILLAGE_CODE']) == int(code):
            return ee.Geometry(f['geometry'])
    raise KeyError(code)


def write_geojson(path, feats):
    json.dump({'type': 'FeatureCollection', 'features': feats}, open(path, 'w'))


def read_geojson(path):
    return json.load(open(path))['features']
