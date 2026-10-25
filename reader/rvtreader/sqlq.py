"""SQL adapter for Revit files (in-memory SQLite, read-only; second adapter, never on the DSL fast path).
Tables: files(file, version, format, build, status, size), categories(file, category, n), entities(file, kind, n), lines(file, line_no, text).
    python -m rvtreader.sqlq "select category, sum(n) from categories group by 1 order by 2 desc limit 5" FILE..."""
import argparse, sqlite3, sys

DDL = '''create table files(file, version, format, build, status, size); create table categories(file, category, n);
create table entities(file, kind, n); create table lines(file, line_no, text);'''


def load(paths, timeout=600, mem_mb=8192):
    from .api import extract_many
    c = sqlite3.connect(':memory:'); c.executescript(DDL)
    for res, code in extract_many(paths, timeout=timeout, mem_mb=mem_mb):
        f = res['file']
        c.execute('insert into files values(?,?,?,?,?,?)', (f, res.get('version'), res.get('format'), res.get('build'), res.get('status'), res.get('size')))
        c.executemany('insert into categories values(?,?,?)', [(f, k, v) for k, v in (res.get('category_counts') or {}).items()])
        c.executemany('insert into entities values(?,?,?)', [(f, k, v) for k, v in (res.get('entities') or {}).items()])
        c.executemany('insert into lines values(?,?,?)', [(f, i, l) for i, l in enumerate(res.get('lines') or [])])
    return c


def query(sql, paths, **kw):
    c = load(paths, **kw); c.execute('pragma query_only=1')
    cur = c.execute(sql)
    return [d[0] for d in cur.description], cur.fetchall()


def main(argv=None):
    ap = argparse.ArgumentParser(prog='rvtreader.sqlq'); ap.add_argument('sql'); ap.add_argument('files', nargs='+')
    a = ap.parse_args(argv)
    try: cols, rows = query(a.sql, a.files)
    except sqlite3.Error as e:
        print('sql error: %s' % e, file=sys.stderr); return 1
    print('\t'.join(cols))
    for r in rows: print('\t'.join('' if v is None else str(v) for v in r))
    return 0


if __name__ == '__main__':
    sys.exit(main())
