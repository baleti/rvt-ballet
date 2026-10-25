"""rvt2recoll: Recoll 'exec' filter. Prints an HTML document for one Revit file: rvt2recoll FILE.rvt
Exit code follows the extractor (0 ok, 2 unsupported, 3 partial, 4 corrupt)."""
import html, os, sys


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if not argv:
        print('usage: rvt2recoll FILE.rvt', file=sys.stderr); return 1
    from .api import extract_isolated
    res, code = extract_isolated(argv[0], timeout=float(os.environ.get('RVT2RECOLL_TIMEOUT', 300)),
                                 mem_mb=int(os.environ.get('RVT2RECOLL_MEM_MB', 8192)))
    body = '\n'.join('<p>%s</p>' % html.escape(l) for l in res.get('lines', []) if l.strip())
    print('<html><head><meta http-equiv="Content-Type" content="text/html; charset=utf-8"><title>%s</title></head><body>\n%s\n</body></html>'
          % (html.escape(os.path.basename(argv[0])), body))
    return code


if __name__ == '__main__':
    sys.exit(main())
