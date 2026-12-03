#!/usr/bin/env python3
"""segedit: a session with no edit refuses to write (was an IndexError), no output and source unchanged. Autodesk sample families only."""
import os, sys, glob, hashlib, tempfile
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, R)
from rvtballet import segedit as SE
fs = sorted(glob.glob(os.path.expanduser('~/rvt-samples/racbasicsamplefamily-202[0-6].rfa')))
if not fs: print('skip'); sys.exit(0)
fails = 0
for f in fs:
    h = hashlib.sha256(open(f, 'rb').read()).hexdigest()
    with tempfile.TemporaryDirectory() as td:
        out = os.path.join(td, 'o.rfa')
        try: SE.Session(f).write(out, mode='auto'); ok = False; why = 'wrote'
        except SE.Refused as e: ok = 'no edit' in str(e); why = str(e)[:80]
        except Exception as e: ok = False; why = '%s %s' % (type(e).__name__, e)
        ok = ok and not os.listdir(td) and hashlib.sha256(open(f, 'rb').read()).hexdigest() == h
    print('PASS' if ok else 'FAIL', os.path.basename(f), why); fails += not ok
print('FAILS', fails); sys.exit(1 if fails else 0)
