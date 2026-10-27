"""Row source for the picker query DSL (~/dsl-spec/query-dsl.md) over Revit extracts, run through the `docq` binary (Rust, pickerdsl).
One row per category / level / room / view / sheet / material / family / type / phase.
Types: file, version, row, name, id, number, class, level, kind, count, length, elevation, elevation-ft, scale, issue-date, drawn-by.
Units are normalised to millimetres (`length`, `elevation`); the original unit stays in `elevation-ft`. `//elevation <2m` or `<6ft` compare in mm.
Element rows (--elements) carry `reproduced`: the names of that element's parameters that are derived rather than read from stored parameter sets (e.g. `!//reproduced unconnected` keeps rows whose unconnected-height is stored)."""
import json, math, os, shutil, subprocess

TYPES = ['file', 'version', 'row', 'name', 'id', 'number', 'class', 'level', 'kind', 'count', 'length', 'elevation', 'elevation-ft', 'scale', 'issue-date', 'drawn-by']
DEFAULTS = ['file', 'row', 'name', 'count']
UNITS = {'length': 'mm', 'elevation': 'mm', 'elevation-ft': '', 'count': '', 'scale': '', 'id': ''}
EXACT = ['row', 'version']
FT = 304.8


def docq_bin():
    for c in (os.environ.get('DOCQ_BIN'), shutil.which('docq'), os.path.expanduser('~/bin/docq')):
        if c and os.access(c, os.X_OK): return c
    raise FileNotFoundError('docq binary not found (set DOCQ_BIN or put docq on PATH)')


def table_rows(res):
    f = os.path.basename(res['file']); base = dict(file=f, version=str(res.get('version')))
    rows = []
    for k, n in (res.get('category_counts') or {}).items(): rows.append(dict(base, row='category', name=k, count=n))
    er = res.get('entity_rows') or {}
    for l in er.get('levels', []):
        e = l.get('elevation_ft')
        rows.append(dict(base, row='level', name=l.get('name'), id=l.get('id'), elevation=None if e is None else round(e * FT, 1), **{'elevation-ft': e}))
    for r in er.get('rooms', []): rows.append(dict(base, row='room', kind=r.get('kind'), id=r.get('id'), number=r.get('number'), name=r.get('name'), level=r.get('level')))
    for v in er.get('views', []): rows.append(dict(base, row='view', id=v.get('id'), name=v.get('name'), **{'class': v.get('class'), 'scale': v.get('scale')}))
    for s in er.get('sheets', []): rows.append(dict(base, row='sheet', id=s.get('id'), number=s.get('number'), name=s.get('name'), **{'issue-date': s.get('issue_date'), 'drawn-by': s.get('drawn_by')}))
    for k, q in (er.get('quantities') or {}).items():
        rows.append(dict(base, row='quantity', name=k, count=q.get('count'), length=None if q.get('length_m') is None else round(q['length_m'] * 1000, 1)))
    for kind in ('materials', 'families', 'types', 'phases'):
        for n in er.get(kind, []): rows.append(dict(base, row=kind[:-1] if kind != 'phases' else 'phase', name=n if isinstance(n, str) else str(n)))
    return rows


# Length parameters stored in Revit's internal unit (feet); converted to mm. Other numeric parameters stay raw (areas ft2, volumes ft3, angles rad) with no unit.
LENGTH_PARAMS = {'unconnected-height', 'length', 'base-offset', 'top-offset', 'offset', 'width', 'height', 'thickness', 'elevation', 'sill-height', 'head-height',
                 'perimeter', 'base-extension-distance', 'top-extension-distance', 'rough-width', 'rough-height', 'elevation-from-level'}
# Internal feet^2 / feet^3 / radians parameters converted to m2 / m3 / degrees (only names whose value type is certain from the corpus)
AREA_PARAMS = {'area'}
VOLUME_PARAMS = {'volume'}
ANGLE_PARAMS = {'arrow-width-angle', 'hook-angle'}
ELEMENT_FIXED = ['id', 'class', 'category', 'reproduced']


def norm(name):
    import re
    return re.sub(r'[^a-z0-9]+', '-', name.lower()).strip('-')


def element_rows(path, base):
    """One row per element from rvt_params.params (stored + reproduced parameter values). Parameter names are normalised to kebab-case
    (`Unconnected Height` -> `unconnected-height`); `X|Double` / `X|ElementId` duplicates are dropped; known length parameters are in mm."""
    import rvt_params
    cats = json.load(open(os.path.join(os.path.dirname(os.path.abspath(rvt_params.__file__)), 'category_names.json')))
    out = []
    allp = rvt_params.params(path)
    stored = getattr(rvt_params, 'STORED', {})
    for eid, e in allp.items():
        pr = e.get('params') or {}
        row = dict(base, row='element', id=eid, **{'class': e.get('class')})
        row['category'] = cats.get(str(pr.get('Category|ElementId')), '')
        for k, v in pr.items():
            if '|' in k: continue
            n = norm(k)
            if n in row or n in ('uniqueid', 'ifcguid') and False: continue
            if isinstance(v, float) and n in LENGTH_PARAMS: v = round(v * FT, 1)
            elif isinstance(v, float) and n in AREA_PARAMS: v = round(v * 0.09290304, 6)
            elif isinstance(v, float) and n in VOLUME_PARAMS: v = round(v * 0.028316846592, 6)
            elif isinstance(v, float) and n in ANGLE_PARAMS: v = round(math.degrees(v), 4)
            row[n] = v
        st = stored.get(eid)
        if st is not None:   # names of parameters that are NOT read from stored parameter sets (derived/learned rules: ~96% exact against Revit)
            row['reproduced'] = [norm(k) for k in pr if '|' not in k and k not in st and norm(k) in row]
        out.append(row)
    return out


def cached_element_rows(path, base, cache):
    """element_rows through the sidecar cache (key: content hash + reader version; slot text_only=True is the element table)."""
    if cache is None: return element_rows(path, base)
    hit = cache.get(path, True)
    if hit: return [dict(r, **base) for r in hit[0]]
    out = element_rows(path, base)
    cache.put(path, out, 0, True)
    return out


def build_table(paths, timeout=600, mem_mb=8192, elements=False, cache_dir=None, cache_mb=500, jobs=1):
    from .api import extract_many
    from .cli import _results
    from types import SimpleNamespace
    a = SimpleNamespace(jobs=jobs, max_strings=30000, timeout=timeout, mem_mb=mem_mb)
    rows = []
    cache = None
    if cache_dir:
        from .cache import Cache
        cache = Cache(cache_dir, cache_mb)
    for res, code in _results(list(paths), a, extract_many):
        if res.get('lines') is not None:
            rows += table_rows(res)
            if elements:
                try: rows += cached_element_rows(res['file'], dict(file=os.path.basename(res['file']), version=str(res.get('version'))), cache)
                except Exception as ex: import sys; print('rvtq: element rows failed for one file: %r' % ex, file=sys.stderr)
    types = list(TYPES)
    units = dict(UNITS)
    for r in rows:
        for k in r:
            if k not in types: types.append(k)
    for n in LENGTH_PARAMS: units[n] = 'mm'
    for n in AREA_PARAMS: units[n] = 'm2'
    for n in VOLUME_PARAMS: units[n] = 'm3'
    for n in ANGLE_PARAMS: units[n] = 'deg'
    return dict(types=types, defaults=DEFAULTS, exact=EXACT, units=units, rows=rows)


def run(query, paths, jsonl=False, limit=None, **kw):
    tbl = build_table(paths, **kw)  # elements=True adds one row per element (slow: reads all parameters)
    cmd = [docq_bin(), query] + (['--jsonl'] if jsonl else []) + (['--limit', str(limit)] if limit else [])
    r = subprocess.run(cmd, input=json.dumps(tbl, ensure_ascii=False), capture_output=True, text=True)
    return r.returncode, r.stdout, r.stderr
