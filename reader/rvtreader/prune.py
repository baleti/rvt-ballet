"""File-level predicate pushdown for rvtq: skip files the catalog (rvtreader.catalog) proves cannot match. Positive single-type substring terms only:
  //category X -> file kept when some category in its full category table contains X (element rows carry `category`)
  //version V  -> exact version string
Files missing from the catalog or changed since (size/mtime) are always kept; negated and comparison terms never prune."""
import json, os, subprocess

from . import rows
from .catalog import bloom_may_contain


def terms(query):
    tbl = dict(types=rows.TYPES + ['category'], defaults=rows.DEFAULTS, exact=rows.EXACT, units=rows.UNITS, rows=[])
    r = subprocess.run([rows.docq_bin(), query, '--terms'], input=json.dumps(tbl), capture_output=True, text=True)
    return json.loads(r.stdout or '[]')


def candidates(query, paths, db, elements=False):
    import sqlite3
    ts = [t for t in terms(query) if not t['neg'] and t['op'] == 'sub' and len(t['types']) == 1 and t['types'][0] in ('category', 'version', 'name')]
    if not ts: return list(paths), 0
    c = sqlite3.connect(db); keep = []; skipped = 0
    for p in paths:
        ap = os.path.abspath(p)
        try: st = os.stat(ap)
        except OSError: keep.append(p); continue
        row = c.execute('select size, mtime, version, categories, names from files where path=?', (ap,)).fetchone()
        if not row or (row[0], row[1]) != (st.st_size, st.st_mtime): keep.append(p); continue
        ok = True
        for t in ts:
            v = t['value'].lower()
            if t['types'][0] == 'category': ok = any(v in k.lower() for k in json.loads(row[3] or '{}'))
            elif t['types'][0] == 'name':
                if row[4] is not None and not elements: ok = bloom_may_contain(row[4], v)        # element rows (--elements) carry names the catalog does not hold
            else: ok = (row[2] or '').lower() == v
            if not ok: break
        if ok: keep.append(p)
        else: skipped += 1
    c.close(); return keep, skipped
