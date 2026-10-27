"""Tiny catalog DB for Revit files (SQLite): hash, version, entity and per-category element counts, to prune files before opening.
    python -m rvtreader.catalog DB add FILE...        (unchanged size/mtime files are skipped)
    python -m rvtreader.catalog DB find --version 2024 --category Walls --min-count 100"""
import argparse, hashlib, json, os, re, sqlite3, sys, time

SCHEMA = '''create table if not exists files(path text primary key, size int, mtime real, sha1 text, version text, format text, build text, status text, code int,
  entities text, categories text, n_elements int, seen real);
create index if not exists files_sha on files(sha1);'''


def sha1_of(path, head=1 << 20):
    h = hashlib.sha1(); st = os.stat(path); h.update(str(st.st_size).encode())
    with open(path, 'rb') as fh:
        h.update(fh.read(head))
        if st.st_size > head:
            fh.seek(max(head, st.st_size - head)); h.update(fh.read(head))
    return h.hexdigest()


def parse_counts(lines):
    ent, cats = {}, {}
    for l in lines:
        if l.startswith('Entities: '):
            for m in re.finditer(r'(\d+) ([^,]+)', l[10:]): ent[m.group(2).strip()] = int(m.group(1))
        elif l.startswith('Elements by category: '):
            for part in re.split(r', (?=[^,]*? \d+(?:,|$))', l[22:]):
                m = re.match(r'(.*) (\d+)$', part.strip())
                if m: cats[m.group(1)] = int(m.group(2))
    return ent, cats


def connect(db):
    c = sqlite3.connect(db); c.executescript(SCHEMA); return c


def record(c, p, res, code):
    """Store one already-extracted result (no commit); lets rvt2recoll fill the catalog without a second extraction."""
    st = os.stat(p)
    ent, cats = parse_counts(res.get('lines') or [])
    cats = res.get('category_counts') or cats   # full table when the extractor provides it
    c.execute('insert or replace into files values(?,?,?,?,?,?,?,?,?,?,?,?,?)',
              (p, st.st_size, st.st_mtime, sha1_of(p), str(res.get('version')), str(res.get('format')), str(res.get('build')), res.get('status'), code,
               json.dumps(ent), json.dumps(cats), sum(cats.values()), time.time()))


def add(db, paths, timeout=600, mem_mb=8192, force=False):
    from .api import extract_isolated
    c = connect(db); n = 0
    for p in paths:
        p = os.path.abspath(p)
        st = os.stat(p)
        row = c.execute('select size, mtime from files where path=?', (p,)).fetchone()
        if row and not force and row == (st.st_size, st.st_mtime): continue
        res, code = extract_isolated(p, timeout=timeout, mem_mb=mem_mb)
        record(c, p, res, code)
        n += 1
    c.commit(); c.close(); return n


def find(db, version=None, category=None, min_count=0, status=None):
    c = connect(db); q = 'select path, categories from files where 1=1'; a = []
    if version: q += ' and version=?'; a.append(str(version))
    if status: q += ' and status=?'; a.append(status)
    out = []
    for p, cats in c.execute(q + ' order by path', a):
        if category and json.loads(cats).get(category, 0) < max(1, min_count): continue
        out.append(p)
    c.close(); return out


def main(argv=None):
    ap = argparse.ArgumentParser(prog='rvtreader.catalog'); ap.add_argument('db'); sub = ap.add_subparsers(dest='cmd', required=True)
    a_ = sub.add_parser('add'); a_.add_argument('files', nargs='+'); a_.add_argument('--force', action='store_true')
    f_ = sub.add_parser('find')
    for k in ('version', 'category', 'status'): f_.add_argument('--' + k)
    f_.add_argument('--min-count', type=int, default=0)
    a = ap.parse_args(argv)
    if a.cmd == 'add': print(add(a.db, a.files, force=a.force), 'added'); return 0
    for p in find(a.db, a.version, a.category, a.min_count, a.status): print(p)
    return 0


if __name__ == '__main__':
    sys.exit(main())
