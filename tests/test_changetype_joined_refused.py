"""c3x-opusjudge 2026-11-28: change_type refuses an instance that is geometry-joined with another element (each names the other as a header
deletion parent). Revit-made twin (Autodesk Structural 2024, ChangeTypeId 671837 671821 -> 677653) also recomputes the joined wall foundation
670988 (Volume 282.375 -> 271.772); the strict VM judge FAILed our output on it. Fails without the guard (accepted). Sample; skipped when absent."""
import atexit, shutil as _sh, tempfile as _tf
_made = []
_mk0 = _tf.mkdtemp
def _mk(*a, **k):
    d = _mk0(*a, **k); _made.append(d); return d
_tf.mkdtemp = _mk; atexit.register(lambda: [_sh.rmtree(d, ignore_errors=True) for d in _made])
import os, sys
os.environ['RVTBALLET_CHANGETYPE_RESEARCH'] = '1'      # change_type is research-only since 2026-11-28 (stale geometry, VM); this test exercises the op's own guards/machinery
os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'; os.environ['RVTBALLET_ENABLE_CHANGETYPE'] = '1'
for k in ('RVTBALLET_CHANGETYPE_DERIVED_INST', 'RVTBALLET_CHANGETYPE_JOINED'): os.environ.pop(k, None)
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
sys.path[:0] = [os.path.expanduser(p) for p in ('~/rvt-research', '~/rvt-research/write-lab')]
D = os.path.expanduser('~/rvt-research/corpus/2024')
F = [os.path.join(D, n) for n in os.listdir(D) if n.endswith('Sample_Structural.rvt')] if os.path.isdir(D) else []
if not F: print('skip: sample absent'); sys.exit(0)
from rvtballet import edit
try:
    edit.apply_full(open(F[0], 'rb').read(), [edit.validate_op({'op': 'change_type', 'eid': 671837, 'type_eid': 677653})])
    raise SystemExit('FAIL: change_type accepted on 671837, which is joined with wall foundation 670988')
except edit.EditError as e:
    assert '670988' in str(e), str(e)
    print('OK refused:', str(e)[:120])
