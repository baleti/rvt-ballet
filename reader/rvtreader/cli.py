"""rvt2text console script: FILE... [--json|--jsonl] [--batch LIST|-] [--timeout S] [--mem-mb M] [--max-strings N]"""
import argparse, json, sys


def main(argv=None):
    ap = argparse.ArgumentParser(prog='rvt2text', description='Revit text/metadata extraction for indexing. Exit: 0 ok, 2 unsupported, 3 partial, 4 corrupt; several files: maximum.')
    ap.add_argument('files', nargs='*')
    ap.add_argument('--json', action='store_true', help='pretty JSON per file')
    ap.add_argument('--jsonl', action='store_true', help='one JSON object per file per line')
    ap.add_argument('--batch', metavar='LIST', help='file with one path per line ("-" = stdin); implies --jsonl unless --json')
    ap.add_argument('--timeout', type=float, metavar='S', help='per-file wall-clock limit (hard kill)')
    ap.add_argument('--mem-mb', type=int, metavar='M', help='per-file address-space cap in MB')
    ap.add_argument('--max-strings', type=int, default=30000)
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
    for res, code in extract_many(files, max_strings=a.max_strings, timeout=a.timeout, mem_mb=a.mem_mb):
        worst = max(worst, code)
        if mode == 'jsonl': print(json.dumps(res, ensure_ascii=False, separators=(',', ':')))
        elif mode == 'json': print(json.dumps(res, ensure_ascii=False, indent=1))
        else:
            for l in res.get('lines', []): print(l)
            for e in res.get('errors', []):
                if res.get('status') == 'error': print('! ' + e, file=sys.stderr)
        sys.stdout.flush()
    return worst
