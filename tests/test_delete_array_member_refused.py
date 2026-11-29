"""c7x-opusmoves 2026-11-29 (queue 58): deleting a direct member of an array (Pattern) must be refused, both with the delete
opt-in (class allowlist: ElementGroup / LinearDimString are not VM-verified delete classes) and in lab mode
RVTBALLET_DELETE_ANY=1 (the Pattern and sibling members still name the member; Revit would re-count / re-space the array).
Autodesk sample Snowdon Towers Facades 2024: array member group 737936, array dimension string 738042. Skips when absent."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
os.environ.update(RVTBALLET_EDIT_BACKEND='rvtedit', RVTBALLET_ENABLE_DELETE='1', RVT_CORE_NOCACHE='1')
os.environ.pop('RVTBALLET_DELETE_ANY', None)
from rvtballet import edit
S = os.path.expanduser('~/rvt-research/corpus/2024/46_Snowdon_Towers_Sample_Facades.rvt')
if not os.path.exists(S): print('skip: sample absent'); sys.exit(0)
src = open(S, 'rb').read()


def refused(eid, want):
    try:
        edit.apply_full(src, [edit.validate_op({'op': 'delete', 'eid': eid})])
    except edit.EditError as x:
        assert want in str(x), str(x)
        print(eid, 'refused:', str(x)[:120]); return
    raise SystemExit('FAIL: array member %d delete was accepted (ESCAPE)' % eid)


for eid in (737936, 738042): refused(eid, 'delete is only enabled for classes')
os.environ['RVTBALLET_DELETE_ANY'] = '1'
try:
    refused(737936, 'surviving record')
    refused(738042, 'surviving record')
finally:
    os.environ.pop('RVTBALLET_DELETE_ANY', None)
assert open(S, 'rb').read() == src
print('OK')
