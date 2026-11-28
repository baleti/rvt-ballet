"""c6x-rvtread 394b: change_type applied twice (same target) on Snowdon HVAC 2024: second apply on the output is refused (already that type) or byte-identical; never a second change."""
import atexit, shutil as _sh, tempfile as _tf
_made = []
_mk0 = _tf.mkdtemp
def _mk(*a, **k):
    d = _mk0(*a, **k); _made.append(d); return d
_tf.mkdtemp = _mk; atexit.register(lambda: [_sh.rmtree(d, ignore_errors=True) for d in _made])
import os, sys, tempfile
os.environ['RVTBALLET_CHANGETYPE_RESEARCH'] = '1'      # change_type is research-only since 2026-11-28 (stale geometry, VM); this test exercises the op's own guards/machinery
os.environ['RVTBALLET_TEST_ALLOW_DERIVED_TYPE'] = '1'      # these tests exercise save/readback machinery with derived sibling 1530089; Revit itself rejects that swap (see test_changetype_derived_symbol.py)
os.environ['RVTBALLET_CHANGETYPE_DERIVED_INST'] = '1'; os.environ['RVTBALLET_CHANGETYPE_JOINED'] = '1'      # same machinery pair (also joined-guard bypass): 1379181 draws from derived 1530089; the derived-instance guard (test_changetype_derived_instance_refused.py) would refuse it
os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
sys.path[:0] = [os.path.expanduser(p) for p in ('~/rvt-research', '~/rvt-research/write-lab')]
F = [os.path.join(os.path.expanduser('~/rvt-research/corpus/2024'), n) for n in os.listdir(os.path.expanduser('~/rvt-research/corpus/2024')) if n.endswith('HVAC.rvt')]
if not F: print('skip: sample absent'); sys.exit(0)
F = F[0]
import rvt_params
from rvtballet import edit
INST, T_OLD, T_SIB, T_OTHER = 1379181, 1379030, 1530089, 1365172      # instance, its type, a sibling type of the same family, a type of another family
buf = open(F, 'rb').read()
try: edit.validate_op({'op': 'change_type', 'eid': INST, 'type_eid': T_SIB}); raise SystemExit('FAIL: change_type accepted without the opt-in switch')
except edit.EditError as e: print('refused (default off):', str(e)[:60])
os.environ['RVTBALLET_ENABLE_CHANGETYPE'] = '1'; os.environ['RVTBALLET_CHANGETYPE_HOSTED'] = '1'      # these checks are about double apply, not about the host Volume/Area guard (c6x-rvtwrite 126)
op = edit.validate_op({'op': 'change_type', 'eid': INST, 'type_eid': T_SIB})
out, _ = edit.apply_full(buf, [op])
try: out2, _ = edit.apply_full(out, [edit.validate_op({'op': 'change_type', 'eid': INST, 'type_eid': T_SIB})]); r = 'identical' if out2 == out else 'DIFFERS'
except edit.EditError as e: r = 'refused'
assert r in ('identical', 'refused'), r
print('OK change_type second apply:', r)
