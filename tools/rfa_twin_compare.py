#!/usr/bin/env python3
"""rfa_twin_compare.py OURS.rfa REVIT.rfa [OURS2 REVIT2 ...]

Twin proof helper (c6x-opusfams 2026-12-02 item 76): compares every known element of our edited file with Revit's own twin at three levels:
element header (incl. ElementParents lists, bounding Outline), zone item, and record (without its 4-byte previous-record-size prefix, which
Revit re-orders in neighbours). A record-only compare missed Revit's first label edit adding regen parents to an extrusion header.
Exit 0 when every pair is equal, 1 otherwise."""
import sys, os, struct
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from rvtballet import segedit as SE


def parts(path):
    s = SE.Session(path); out = {}
    for e in sorted(s.known_ids()):
        try: i, r, l, q = s.trace(e); rec = s.J.get(i + 4, q - i - 4)
        except Exception as x: out[e] = ('untraced', type(x).__name__); continue
        try: T = s.template(e); out[e] = (T['hdr'], T['item'], rec)
        except Exception: out[e] = (None, None, rec)      # elements without header/zone item: record only
    return out


def compare(ours, revit):
    A, B = parts(ours), parts(revit); d = []
    for e in sorted(set(A) | set(B)):
        a, b = A.get(e), B.get(e)
        if a == b: continue
        if a is None or b is None: d.append((e, ['missing in ' + ('ours' if a is None else 'revit')])); continue
        d.append((e, [n for n, x, y in zip(('hdr', 'item', 'rec'), a, b) if x != y] or ['?']))
    return d


def _ulps(x, y):
    a, b = struct.unpack('<q', x)[0], struct.unpack('<q', y)[0]
    return abs(a - b) if (a < 0) == (b < 0) else 1 << 62


def _residue(x, y, maxulp, stamp):
    """byte positions of x != y not explained by a double within maxulp ulp or by the 4-byte content stamp at offset `stamp` (record/item)"""
    if len(x) != len(y): return ['len %d/%d' % (len(x), len(y))]
    diff = [k for k in range(len(x)) if x[k] != y[k]]; dset = set(diff); left = []
    for p in diff:
        if stamp is not None and stamp <= p < stamp + 4: continue
        if not any(_ulps(x[k:k + 8], y[k:k + 8]) <= maxulp for k in range(max(0, p - 7), min(p, len(x) - 8) + 1)): left.append(p)
    return left


def compare_ulp(ours, revit, maxulp=4, perm_hdr_ok=('AutoJoinTracker',)):
    """c6x-opusfams 2026-12-02 (item 83): twin compare for edits whose values Revit derives with its constraint SOLVER (offset-base label edits: the new
    plane height is 1-3 ulp off every closed form). Allowed: doubles within maxulp ulp, the 4-byte content stamp (right after the element id in record and zone item: offset W;
    it follows the content), and a header of a perm_hdr_ok class whose bytes are a permutation (Revit re-orders AutoJoinTracker regen wildcards per session).
    Everything else must be byte-equal. Returns [(eid, part, residue)]."""
    sa = SE.Session(revit); A, B = parts(ours), parts(revit); d = []
    for e in sorted(set(A) | set(B)):
        a, b = A.get(e), B.get(e)
        if a == b: continue
        if a is None or b is None: d.append((e, 'missing', None)); continue
        for n, x, y in zip(('hdr', 'item', 'rec'), a, b):
            if x == y or x is None or y is None: 
                if x != y: d.append((e, n, 'none'))
                continue
            if n == 'hdr' and sorted(x) == sorted(y) and len(x) == len(y):
                try: c = sa.template(e)['cls']
                except Exception: c = '?'
                if c in perm_hdr_ok: continue
            r = _residue(x, y, maxulp, None if n == 'hdr' else sa.ctx.W)      # stamp follows the element id: offset 8 (2024+), 4 (4-byte ids, 2020-2023)
            if r: d.append((e, n, r[:8]))
    return d


def main(a):
    if not a or len(a) % 2: print(__doc__); return 2
    bad = 0
    for o, r in zip(a[0::2], a[1::2]):
        d = compare(o, r); bad += bool(d)
        print('EQUAL' if not d else 'DIFF', os.path.basename(o), 'vs', os.path.basename(r), '' if not d else d[:20], flush=True)
    return 1 if bad else 0


if __name__ == '__main__': sys.exit(main(sys.argv[1:]))
