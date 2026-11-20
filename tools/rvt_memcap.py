#!/usr/bin/env python3
"""rvt_memcap.py FILE.rvt [...]: offline pre-gate probe. Prints the largest inflated member (isize) of every Partitions/N stream; flags OVER when it exceeds 131088 (0x20010),
the cap seen in every Revit-made and every VM-accepted file checked (17 local files, 2026-11-20). The known-corrupt HVAC fill-pattern ADD output has one member of 261029. Read-only; Autodesk samples / synthetic only."""
import sys, os, olefile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from rvtballet import segedit as S
CAP = 131088
rc = 0
for f in sys.argv[1:]:
    o = olefile.OleFileIO(f); mx = n = 0
    for s in o.listdir():
        if s[0] != 'Partitions': continue
        try: P = S.SegPart(f, '/'.join(s), o)
        except Exception: continue
        mx = max([mx] + [m[2] for m in P.mem]); n += len(P.mem)
    bad = mx > CAP; rc |= bad
    print('%s members %d max_isize %d %s' % (os.path.basename(f), n, mx, 'OVER' if bad else 'ok'))
sys.exit(1 if rc else 0)
