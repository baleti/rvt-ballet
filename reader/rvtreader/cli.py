"""rvt2text console script: FILE... [--json|--jsonl] [--batch LIST|-] [--timeout S] [--mem-mb M] [--max-strings N]"""
import argparse, json, sys


def _results(files, a, extract_many):
    if a.jobs <= 1 or len(files) < 2:
        yield from extract_many(files, max_strings=a.max_strings, timeout=a.timeout, mem_mb=a.mem_mb)
        return
    import collections, subprocess
    from concurrent.futures import ThreadPoolExecutor
    flags = ['--jsonl'] + (['--max-strings', str(a.max_strings)])
    if a.timeout: flags += ['--timeout', str(a.timeout)]
    if a.mem_mb: flags += ['--mem-mb', str(a.mem_mb)]
    code = 'import sys; from rvtreader.cli import main; sys.exit(main(sys.argv[1:]))'

    def one(p):
        import os
        env = dict(os.environ, PYTHONPATH=os.pathsep.join(x for x in sys.path if x))   # also finds modules inside a zipapp
        r = subprocess.run([sys.executable, '-c', code, p] + flags, capture_output=True, text=True, env=env)
        try:
            return json.loads(r.stdout.split('\n')[0], object_pairs_hook=collections.OrderedDict), r.returncode
        except Exception:
            return collections.OrderedDict(file=p, schema_version=1, status='error', errors=['worker failed: ' + r.stderr[-200:]]), 4
    with ThreadPoolExecutor(a.jobs) as ex:
        yield from ex.map(one, files)


def main(argv=None):
    if argv is None and hasattr(__import__('signal'), 'SIGPIPE'): __import__('signal').signal(__import__('signal').SIGPIPE, __import__('signal').SIG_DFL)      # `rvt2text ... | head` ends quietly
    ap = argparse.ArgumentParser(prog='rvt2text', description='Revit text/metadata extraction for indexing. Exit: 0 ok, 2 unsupported, 3 partial, 4 corrupt; several files: maximum.')
    ap.add_argument('files', nargs='*')
    ap.add_argument('--json', action='store_true', help='pretty JSON per file')
    ap.add_argument('--jsonl', action='store_true', help='one JSON object per file per line')
    ap.add_argument('--batch', metavar='LIST', help='file with one path per line ("-" = stdin); implies --jsonl unless --json')
    ap.add_argument('--timeout', type=float, metavar='S', help='per-file wall-clock limit (hard kill)')
    ap.add_argument('--mem-mb', type=int, metavar='M', help='per-file address-space cap in MB')
    ap.add_argument('--max-strings', type=int, default=30000)
    ap.add_argument('--jobs', type=int, default=1, metavar='N', help='parallel worker processes for several files (output order is kept)')
    a = ap.parse_args(argv)
    files = list(a.files)
    if a.batch:
        fh = sys.stdin if a.batch == '-' else open(a.batch)
        files += [l.rstrip('\n') for l in fh if l.strip()]
    if not files:
        ap.print_usage(sys.stderr); return 1
    from .api import extract_many
    mode = 'json' if a.json else ('jsonl' if (a.jsonl or a.batch) else 'text')
    worst = 0
    for res, code in _results(files, a, extract_many):
        worst = max(worst, code)
        if mode == 'jsonl': print(json.dumps(res, ensure_ascii=False, separators=(',', ':')))
        elif mode == 'json': print(json.dumps(res, ensure_ascii=False, indent=1))
        else:
            for l in res.get('lines', []): print(l)
            for e in res.get('errors', []):
                if res.get('status') == 'error': print('! ' + e, file=sys.stderr)
        sys.stdout.flush()
    return worst
