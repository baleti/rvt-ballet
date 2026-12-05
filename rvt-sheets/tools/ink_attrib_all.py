"""ink_attrib_all.py CACHE_DIR ORACLE_ROOT OURS_ROOT M_ALL.tsv OUT_DIR [--only KEY,...]
tools/ink_attrib.py over every sheet of a pass: CACHE_DIR/<hash>/sheet_<id>.svg (meta.json path -> oracle key via M_ALL.tsv: year, path, name),
Revit oracle ORACLE_ROOT/<key>/S<id>.pdf|png, our PDF OURS_ROOT/<key>/S<id>.pdf. One model decode per file; OUT_DIR/<key>/S<id>.json.
Then: python3 tools/ink_attrib_all.py --sum OUT_DIR  -> extra / missing px totals by category over all sheets."""
import sys, os, json, glob, collections, contextlib, io
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); sys.path.insert(0, os.path.dirname(HERE))


def summary(out):
    E, M, S = collections.Counter(), collections.Counter(), collections.Counter()
    n = 0
    for f in glob.glob(os.path.join(out, '*', '*.json')):
        r = json.load(open(f)); n += 1; key = os.path.basename(os.path.dirname(f))
        for k, v in r['extra_by_cat']: E[k] += v
        for k, v in r['missing_by_nearcat']: M[k] += v
        S[(key, os.path.basename(f)[:-5])] = (r['extra_px'], r['missing_px'])
    print(n, 'sheets; extra px by category (top 30):')
    for k, v in E.most_common(30): print('  %9d %s' % (v, k))
    print('missing px by nearest category of ours (top 20):')
    for k, v in M.most_common(20): print('  %9d %s' % (v, k))


def main(argv):
    if argv[0] == '--sum': return summary(argv[1])
    import ink_attrib as I
    cache, oroot, ours, mall, out = argv[:5]
    only = set(argv[argv.index('--only') + 1].split(',')) if '--only' in argv else None
    keys = {}
    for l in open(mall):
        y, p, nm = l.rstrip('\n').split('\t')[:3]; keys[os.path.realpath(p)] = '%s_%s' % (y, nm)
    for d in sorted(glob.glob(os.path.join(cache, '*', 'meta.json'))):
        m = json.load(open(d)); key = keys.get(os.path.realpath(m['path']))
        if not key or (only and key not in only): continue
        look = None
        for svg in sorted(glob.glob(os.path.join(os.path.dirname(d), 'sheet_*.svg'))):
            sid = os.path.basename(svg)[6:-4]
            rv = [f for f in (os.path.join(oroot, key, 'S%s.%s' % (sid, e)) for e in ('pdf', 'png')) if os.path.exists(f)]
            op = os.path.join(ours, key, 'S%s.pdf' % sid); jf = os.path.join(out, key, 'S%s.json' % sid)
            if not rv or not os.path.exists(op) or os.path.exists(jf): continue
            if look is None:
                with contextlib.redirect_stdout(io.StringIO()): look = I.model_lookup(m['path'])
            os.makedirs(os.path.dirname(jf), exist_ok=True)
            try:
                with contextlib.redirect_stdout(io.StringIO()): I.main([rv[0], svg, '--ours', op, '--rvt', 'x', '--json', jf + '.tmp'], rvt_lookup=look)
                os.replace(jf + '.tmp', jf); print('OK', key, sid, flush=True)
            except Exception as e: print('ERR', key, sid, repr(e)[:200], flush=True)


if __name__ == '__main__':
    main(sys.argv[1:])
