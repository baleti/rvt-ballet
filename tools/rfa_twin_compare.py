#!/usr/bin/env python3
"""rfa_twin_compare.py OURS.rfa REVIT.rfa [OURS2 REVIT2 ...]

Twin proof helper (c6x-opusfams 2026-12-02 item 76): compares every known element of our edited file with Revit's own twin at three levels:
element header (incl. ElementParents lists, bounding Outline), zone item, and record (without its 4-byte previous-record-size prefix, which
Revit re-orders in neighbours). A record-only compare missed Revit's first label edit adding regen parents to an extrusion header.
Exit 0 when every pair is equal, 1 otherwise."""
import sys, os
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


def main(a):
    if not a or len(a) % 2: print(__doc__); return 2
    bad = 0
    for o, r in zip(a[0::2], a[1::2]):
        d = compare(o, r); bad += bool(d)
        print('EQUAL' if not d else 'DIFF', os.path.basename(o), 'vs', os.path.basename(r), '' if not d else d[:20], flush=True)
    return 1 if bad else 0


if __name__ == '__main__': sys.exit(main(sys.argv[1:]))
