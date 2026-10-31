"""rvtq: query CLI over the picker query DSL (~/dsl-spec/query-dsl.md) or SQL.
    rvtq '//row level //elevation <2m /s/elevation/asc' FILE...     DSL (needs the docq binary: DOCQ_BIN, PATH or ~/bin/docq)
    rvtq --sql "select ..." FILE...                                 SQL over the same extract (in-memory SQLite)
Options: --jobs N, --catalog DB (prune files first), --elements (one row per element: `rvtq --elements '//row element //category walls //unconnected-height <2000' FILE`), --jsonl, --limit N."""
import argparse, sys


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if '--sql' in argv:
        argv.remove('--sql')
        from .sqlq import main as sql_main
        return sql_main(argv)
    ap = argparse.ArgumentParser(prog='rvtq'); ap.add_argument('query'); ap.add_argument('files', nargs='+')
    ap.add_argument('--jsonl', action='store_true'); ap.add_argument('--limit', type=int)
    ap.add_argument('--jobs', type=int, default=1, help='parallel extraction workers for several files')
    ap.add_argument('--catalog', metavar='DB', help='catalog DB (rvtreader.catalog): skip files that cannot match before opening them')
    ap.add_argument('--cache', metavar='DIR', help='sidecar cache dir for element rows (capped LRU, 500 MB), keyed by file content hash')
    ap.add_argument('--elements', action='store_true', help='add one row per element with its parameters (row=element; slower)')
    a = ap.parse_args(argv)
    from . import rows
    files = a.files
    try:
        if a.catalog:
            from .prune import candidates
            files, skipped = candidates(a.query, a.files, a.catalog, elements=a.elements)
            print('rvtq: catalog skipped %d of %d files' % (skipped, len(a.files)), file=sys.stderr)
        if not files: return 0
        code, out, err = rows.run(a.query, files, jsonl=a.jsonl, limit=a.limit, elements=a.elements, cache_dir=a.cache, jobs=a.jobs)
    except FileNotFoundError as e:
        print('rvtq: %s' % e, file=sys.stderr); return 2
    sys.stdout.write(out); sys.stderr.write(err)
    return code


if __name__ == "__main__":
    sys.exit(main())
