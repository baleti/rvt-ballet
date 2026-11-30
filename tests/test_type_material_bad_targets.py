"""c1x-rvttype item 57: set_type_material bad-target sweep on the Autodesk 2025 Structural sample (SysMullionFamSym 378).
Self, nonexistent, a non-material element (type 235367), 0, -1, 2**40 must all be refused; any accepted = sev-1 ESCAPE. Slow (one full apply per target). Skips if the sample is absent."""
import os, sys
H = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
P = os.path.expanduser('~/rvt-research/corpus/2025/49_Snowdon_Towers_Sample_Structural.rvt')
if not os.path.exists(P): print('skip: sample absent'); sys.exit(0)
os.environ.update(RVTBALLET_EDIT_BACKEND='rvtedit', RVTBALLET_ENABLE_TYPEEID='1', RVT_GEOM='1', RVT_CORE_NOCACHE='1')
sys.path[:0] = [H, os.path.expanduser('~/rvt-research/write-lab'), os.path.expanduser('~/rvt-research')]
from rvtballet import edit
buf = open(P, 'rb').read(); bad = []
for tgt in (378, 99999999, 235367, 0, -1, 2 ** 40):
    try: edit.apply_full(buf, [edit.validate_op({'op': 'set_type_material', 'eid': 378, 'target': tgt})]); bad.append(tgt); print('APPLIED', tgt, flush=True)
    except edit.EditError as x: print('REFUSED', tgt, str(x)[:100], flush=True)
assert not bad, 'ESCAPE: accepted bad targets %r' % bad
print('ok: all bad material targets refused')
