"""c3x-opusjudge 2026-11-27: change_type on an instance whose m_symbolId is a DERIVED symbol (!= m_masterSymbolId) must be refused.
Revit-made twin (Snowdon Structural 2024, ChangeTypeId 588559: 588556 -> 589760) sets m_symbolId to a NEW derived symbol 1028040 of the
new type; rewriting only m_masterSymbolId left m_symbolId = 984678 (derived symbol of the OLD type), i.e. old geometry under the new
type name. Fails without the guard (the op is accepted). Autodesk sample; skipped when absent."""
import atexit, shutil as _sh, tempfile as _tf
_made = []
_mk0 = _tf.mkdtemp
def _mk(*a, **k):
    d = _mk0(*a, **k); _made.append(d); return d
_tf.mkdtemp = _mk; atexit.register(lambda: [_sh.rmtree(d, ignore_errors=True) for d in _made])
import os, sys
os.environ['RVTBALLET_CHANGETYPE_RESEARCH'] = '1'      # change_type is research-only since 2026-11-28 (stale geometry, VM); this test exercises the op's own guards/machinery
os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'
os.environ['RVTBALLET_ENABLE_CHANGETYPE'] = '1'; os.environ['RVTBALLET_CHANGETYPE_HOSTED'] = '1'
os.environ.pop('RVTBALLET_CHANGETYPE_DERIVED_INST', None)
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
sys.path[:0] = [os.path.expanduser(p) for p in ('~/rvt-research', '~/rvt-research/write-lab')]
D = os.path.expanduser('~/rvt-research/corpus/2024')
F = [os.path.join(D, n) for n in os.listdir(D) if n.endswith('Sample_Structural.rvt')] if os.path.isdir(D) else []
if not F: print('skip: sample absent'); sys.exit(0)
from rvtballet import edit
buf = open(F[0], 'rb').read()
op = edit.validate_op({'op': 'change_type', 'eid': 588559, 'type_eid': 589760})
try:
    edit.apply_full(buf, [op]); raise SystemExit('FAIL: change_type accepted on an instance with a derived symbol (588559 -> 984678)')
except edit.EditError as e:
    assert 'derived symbol 984678' in str(e), str(e)
    print('refused:', str(e)[:110])
os.environ['RVTBALLET_CHANGETYPE_DERIVED_INST'] = '1'; os.environ['RVTBALLET_CHANGETYPE_JOINED'] = '1'      # bypass reproduces the old behaviour (accepted); 588559 is also joined with wall 586191
out, _ = edit.apply_full(buf, [edit.validate_op({'op': 'change_type', 'eid': 588559, 'type_eid': 589760})])
assert out != buf
print('OK derived-instance change_type refused by default; bypass accepted (old behaviour)')
