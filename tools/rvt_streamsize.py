#!/usr/bin/env python3
"""rvt_streamsize.py BASE.rvt OUT.rvt: decompressed size change of Global/Latest and Global/ElemTable plus common prefix/suffix (offline pre-gate probe, read-only).
An ADD should grow both (or keep Latest); a shrink or a tail-less Latest is the anomaly seen in the known-corrupt HVAC fill-pattern add. Autodesk samples / synthetic only."""
import sys, olefile, zlib
def un(o, s): return zlib.decompressobj(-15).decompress(o.openstream(s).read()[18:])
a, b = olefile.OleFileIO(sys.argv[1]), olefile.OleFileIO(sys.argv[2])
for s in ('Global/Latest', 'Global/ElemTable'):
    x, y = un(a, s), un(b, s); n = min(len(x), len(y)); p = 0
    while p < n and x[p] == y[p]: p += 1
    q = 0
    while q < n - p and x[-1 - q] == y[-1 - q]: q += 1
    print('%-18s %9d -> %9d (%+d) prefix %d suffix %d' % (s, len(x), len(y), len(y) - len(x), p, q))
