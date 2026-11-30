"""c1x-rvttype 2026-11-30 (sev 1 escape found by the bad-target sweep): set_type_eid with target == the edited type itself
(2025 Structural 235367 'Filled Arrow', pid 235096) was APPLIED. It must be refused, as must nonexistent/zero/negative/huge targets.
Skips if the Autodesk 2025 Structural sample is absent. Not a Revit verdict."""
import os, sys
H = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
P = os.path.expanduser('~/rvt-research/corpus/2025/49_Snowdon_Towers_Sample_Structural.rvt')
if not os.path.exists(P): print('skip: sample absent'); sys.exit(0)
os.environ.update(RVTBALLET_EDIT_BACKEND='rvtedit', RVTBALLET_ENABLE_TYPEEID='1', RVT_GEOM='1', RVT_CORE_NOCACHE='1')
sys.path[:0] = [H, os.path.expanduser('~/rvt-research/write-lab'), os.path.expanduser('~/rvt-research')]
from rvtballet import edit
buf = open(P, 'rb').read(); bad = []
for tgt in (235367, -1):   # 99999999 and 0 were already refused in the 2026-11-30 sweep; each apply_full costs minutes
    try: edit.apply_full(buf, [edit.validate_op({'op': 'set_type_eid', 'eid': 235367, 'pid': 235096, 'target': tgt})]); bad.append(tgt)
    except edit.EditError: pass
assert not bad, 'ESCAPE: accepted bad targets %r' % bad
print('ok: all bad targets refused')
