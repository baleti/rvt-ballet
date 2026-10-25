"""Row source for the picker query DSL (~/dsl-spec/query-dsl.md) over Revit extracts, run through the `docq` binary (Rust, pickerdsl).
One row per category / level / room / view / sheet / material / family / type / phase.
Types: file, version, row, name, id, number, class, level, kind, count, length, elevation, elevation-ft, scale, issue-date, drawn-by.
Units are normalised to millimetres (`length`, `elevation`); the original unit stays in `elevation-ft`. `//elevation <2m` or `<6ft` compare in mm.
Every value is `stored` (parsed from the file); element-level parameters (e.g. wall height) are not rows yet."""
import json, os, shutil, subprocess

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


def build_table(paths, timeout=600, mem_mb=8192):
    from .api import extract_many
    rows = []
    for res, code in extract_many(paths, timeout=timeout, mem_mb=mem_mb):
        if res.get('lines') is not None: rows += table_rows(res)
    return dict(types=TYPES, defaults=DEFAULTS, exact=EXACT, units=UNITS, rows=rows)


def run(query, paths, jsonl=False, limit=None, **kw):
    tbl = build_table(paths, **kw)
    cmd = [docq_bin(), query] + (['--jsonl'] if jsonl else []) + (['--limit', str(limit)] if limit else [])
    r = subprocess.run(cmd, input=json.dumps(tbl, ensure_ascii=False), capture_output=True, text=True)
    return r.returncode, r.stdout, r.stderr
