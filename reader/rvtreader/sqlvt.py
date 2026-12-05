"""Real SQLite virtual tables (apsw) for Revit files: one file decoded at a time as SQLite asks for rows; `file = name` (basename or path)
selects which files are opened; LIMIT stops early. Tables as rvtreader.sqlq plus elements(file, id, class, category, params) with params as JSON
(kebab-case names, lengths in mm; use json_extract(params, '$.\"unconnected-height\"')). Requires apsw (optional); rvtreader.sqlq is the fallback.
    python -m rvtreader.sqlvt "select class, count(*) from elements group by 1" FILE..."""
import argparse, json, os, sys

COLS = {'files': ('file', 'version', 'format', 'build', 'status', 'size'), 'categories': ('file', 'category', 'n'),
        'entities': ('file', 'kind', 'n'), 'lines': ('file', 'line_no', 'text'), 'elements': ('file', 'id', 'class', 'category', 'params')}


def rows_of(table, res, path):
    f = res['file']
    if table == 'files': yield (f, res.get('version'), res.get('format'), res.get('build'), res.get('status'), res.get('size'))
    elif table == 'categories':
        for k, v in (res.get('category_counts') or {}).items(): yield (f, k, v)
    elif table == 'entities':
        for k, v in (res.get('entities') or {}).items(): yield (f, k, v)
    elif table == 'lines':
        for i, l in enumerate(res.get('lines') or []): yield (f, i, l)
    elif table == 'elements':
        from .rows import element_rows
        for r in element_rows(path, {}):
            p = {k: v for k, v in r.items() if k not in ('id', 'class', 'category', 'row')}
            yield (f, r['id'], r.get('class'), r.get('category'), json.dumps(p, ensure_ascii=False, default=str))


def register(conn, paths, timeout=600, mem_mb=8192):
    import apsw
    from .api import extract_many
    paths = list(paths)
    cache = {}

    def extract(p):
        if p not in cache: cache.clear(); cache[p] = next(iter(extract_many([p], timeout=timeout, mem_mb=mem_mb)))[0]
        return cache[p]

    class Mod:
        def Create(self, db, modname, dbname, tablename, *args):
            return 'create table x(%s)' % ','.join(COLS[args[0]]), Tab(args[0])
        Connect = Create

    class Tab:
        def __init__(self, name): self.name = name
        def BestIndex(self, constraints, orderbys):
            for n, (col, op) in enumerate(constraints):
                if col == 0 and op == apsw.SQLITE_INDEX_CONSTRAINT_EQ:
                    use = [None] * len(constraints); use[n] = (0, True)
                    return (use, 1, None, False, 5.0 if len(paths) > 1 else 1.0)
            return None
        def Open(self): return Cur(self.name)
        def Disconnect(self): pass
        Destroy = Disconnect

    class Cur:
        def __init__(self, name): self.name = name
        def Filter(self, idxnum, idxname, args):
            sel = paths
            if idxnum == 1: sel = [p for p in paths if p == args[0] or os.path.basename(p) == args[0]]
            self.it = self._gen(sel); self.n = 0; self._next()
        def _gen(self, sel):
            for p in sel:
                res = extract(p) if self.name != 'elements' or True else None
                yield from rows_of(self.name, res, p)
        def _next(self):
            try: self.row = next(self.it); self.eof = False; self.n += 1
            except StopIteration: self.row = None; self.eof = True
        def Eof(self): return self.eof
        def Next(self): self._next()
        def Column(self, i): return self.row[i]
        def Rowid(self): return self.n
        def Close(self): pass

    conn.createmodule('rvt', Mod())
    for t in COLS: conn.execute('create virtual table %s using rvt(%s)' % (t, t))
    return conn


def query(sql, paths, **kw):
    import apsw
    cur = register(apsw.Connection(':memory:'), paths, **kw).execute(sql)
    cols = [d[0] for d in cur.description]
    return cols, cur.fetchall()


def main(argv=None):
    ap = argparse.ArgumentParser(prog='rvtreader.sqlvt'); ap.add_argument('sql'); ap.add_argument('files', nargs='+')
    a = ap.parse_args(argv)
    cols, rows = query(a.sql, a.files)
    print('\t'.join(cols))
    for r in rows: print('\t'.join('' if v is None else str(v) for v in r))
    return 0


if __name__ == '__main__':
    sys.exit(main())
