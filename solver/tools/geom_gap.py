#!/usr/bin/env python3
"""geom_gap (c5x-opussolvergeom): per-element NAMED field gap between our output and Revit's after file for the same edit.
usage: geom_gap.py OURS.rvt REVIT_AFTER.rvt ID[,ID...]
Fields are aligned by (part, decoded name, occurrence) so a layout change shows up as added/removed names instead of a byte shift.
Every line printed is a derived field the solver (or a Revit-in-the-loop lift, Daniel level 3) still has to supply. Read-only;
Autodesk samples / synthetic only. Exit 0 when no gap."""
import os, sys, struct, collections
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
import spatial_learn as L


def named(g, e):
    cls, fl = L.fields(g, e); c = collections.Counter(); out = {}
    for p, n, b in fl: out[(p, n, c[(p, n)])] = b; c[(p, n)] += 1
    return cls, out


def show(b):
    if b is None: return '-'
    if len(b) % 8 == 0 and 0 < len(b) <= 96:
        v = struct.unpack('<%dd' % (len(b) // 8), b)
        if all(x == x and abs(x) < 1e7 for x in v): return '[' + ', '.join('%.9g' % x for x in v) + ']'
    return b.hex()[:48]


def ulps(x, y):
    """'ulp<=N' when both are equal-length float arrays differing by at most N units in the last place, else 'DIFF'"""
    if x is None or y is None or len(x) != len(y) or len(x) % 8: return 'DIFF'
    n = len(x) // 8; a = struct.unpack('<%dq' % n, x); b = struct.unpack('<%dq' % n, y)
    fa = struct.unpack('<%dd' % n, x)
    if any(v != v for v in fa): return 'DIFF'
    m = max(abs(i - j) for i, j in zip(a, b))
    return 'ulp<=%d' % m if m < 1000 else 'DIFF'


def gap(ours, revit, ids):
    import rvtgen
    gO, gR = rvtgen.Gen(ours), rvtgen.Gen(revit); n = 0
    for e in ids:
        cO, a = named(gO, e); cR, b = named(gR, e)
        for k in sorted(set(a) | set(b), key=str):
            if a.get(k) != b.get(k): n += 1; print(e, cR, k, ulps(a.get(k), b.get(k)), show(a.get(k)), '| revit', show(b.get(k)))
    return n


if __name__ == '__main__':
    sys.exit(1 if gap(sys.argv[1], sys.argv[2], [int(x) for x in sys.argv[3].split(',')]) else 0)
