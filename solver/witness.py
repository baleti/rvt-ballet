"""Witness diff: decoded-tree, path-level differences between two saves of the same document.
usage: python3 -m solver.witness A.rvt B.rvt EID [EID...]   |  A.rvt B.rvt --from-json BASE_AFTER.json
Read-only; Autodesk samples and synthetic files only."""
import json, math, sys
from .model import Model


def _eq(a, b, tol=0.0):
    if isinstance(a, float) and isinstance(b, float):
        if math.isnan(a) and math.isnan(b): return True
        return abs(a - b) <= tol
    return a == b


def diff_flat(fa, fb, tol=0.0):
    out = []
    for k in sorted(set(fa) | set(fb)):
        a, b = fa.get(k, '<absent>'), fb.get(k, '<absent>')
        if not _eq(a, b, tol): out.append((k, a, b))
    return out


def diff_elems(ma, mb, eids, tol=0.0):
    res = {}
    for e in eids:
        a, b = ma.elem(e), mb.elem(e)
        if a is None or b is None:
            res[e] = [('<element>', a and a.cls, b and b.cls)]; continue
        d = diff_flat(a.flat(), b.flat(), tol)
        if d or a.cls != b.cls: res[e] = ([('<class>', a.cls, b.cls)] if a.cls != b.cls else []) + d
    return res


def summarize(d, maxrows=60):
    """Collapse list-index variants: path with [i] -> [*], count rows."""
    import re, collections
    c = collections.Counter(re.sub(r'\[\d+\]', '[*]', p) for p, _, _ in d)
    return c.most_common(maxrows)


def main(argv):
    a, b = argv[0], argv[1]
    if argv[2] == '--from-json':
        j = json.load(open(argv[3])); eids = [c['id'] for c in j['changed']]
    else:
        eids = [int(x) for x in argv[2:]]
    ma, mb = Model(a), Model(b)
    for e, d in diff_elems(ma, mb, eids).items():
        x = ma.elem(e)
        print('== %d %s  %d diffs' % (e, x.cls if x else '?', len(d)))
        if len(d) <= 40:
            for p, va, vb in d: print('   %s: %r -> %r' % (p, va, vb))
        else:
            for p, n in summarize(d): print('   %4d x %s' % (n, p))


if __name__ == '__main__':
    main(sys.argv[1:])
