#!/usr/bin/env python3
"""rvt_move_sweep.py FILE CLASS [N] [OFFSET: start index within the spread; one candidate per process bounds memory]: move N evenly spaced elements of CLASS by (0.5,0.25,0) in memory, run the product readback (save._readback) on each accepted result.
Prints accepted / refused (reasons grouped) / READBACK-FAIL counts. Autodesk samples only, nothing written."""
import os, sys, collections, gc
os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'; os.environ['RVTBALLET_ENABLE_LEVELMOVE'] = '1'
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from rvtballet import edit, save
import rvtballet.edit as E
sys.path.insert(0, E.WL); sys.path.insert(0, os.path.expanduser('~/rvt-research'))
import rvt_geometry as G
MV = tuple(float(v) for v in os.environ.get('MV', '0.5,0.25,0').split(','))      # move vector in ft, e.g. MV=0,0,1 for a level
F, CLS = sys.argv[1], sys.argv[2]; N = int(sys.argv[3]) if len(sys.argv) > 3 else 20
buf = open(F, 'rb').read(); ix = G.file_geometry_index(F)
ids = sorted(e for e, v in ix.items() if str(v) == CLS); step = max(1, len(ids) // N); OFF = int(sys.argv[4]) if len(sys.argv) > 4 else 0; ids = ids[OFF::step][:N]
acc = 0; ref = collections.Counter(); bad = []
for e in ids:
    try:
        op = edit.validate_op({'op': 'move', 'eid': e, 'dx': MV[0], 'dy': MV[1], 'dz': MV[2]}); out = edit.apply_full(buf, [op])[0]
    except Exception as x: ref[(type(x).__name__ + ': ' + str(x))[:90].replace('\n', ' ')] += 1; continue
    try: save._readback(buf, out, [op]); acc += 1; print('  ok', e, flush=True)
    except Exception as x: bad.append((e, str(x)[:100])); print('  READBACK FAIL', e, str(x)[:100], flush=True)
    finally: del out; gc.collect()
print('%s %s: tried %d accepted+readback-ok %d readback-FAIL %d refused %d' % (os.path.basename(F)[:12], CLS, len(ids), acc, len(bad), sum(ref.values())))
for k, v in ref.most_common(5): print('  refused x%d: %s' % (v, k))
for b in bad: print('  READBACK FAIL', b)
sys.exit(1 if bad else 0)
