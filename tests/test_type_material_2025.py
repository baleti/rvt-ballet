"""c1x-rvttype: set_type_material on a Revit 2025 Autodesk sample (Snowdon Structural, SysMullionFamSym 378 Material 1075 -> 751, the pair Revit made on 2024).
Opt-in year bypass RVTBALLET_TYPEMAT_ANY_YEAR=1 (default refuses 2025). Reads Symbol.m_renderStyleId before/after; asserts 1075 -> 751, default refusal, no other class of element changes is checked here (Revit 2025 VM verdict pending, no PASS claimed)."""
import os, sys, tempfile
H = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
P = os.path.expanduser('~/rvt-research/corpus/2025/49_Snowdon_Towers_Sample_Structural.rvt')
if not os.path.exists(P): print('skip: 2025 sample absent'); sys.exit(0)
os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'; os.environ['RVTBALLET_ENABLE_TYPEEID'] = '1'; os.environ['RVT_GEOM'] = '1'
sys.path[:0] = [H, os.path.expanduser('~/rvt-research/write-lab'), os.path.expanduser('~/rvt-research')]
from rvtballet import edit
import rvtgen
buf = open(P, 'rb').read()
op = lambda: [edit.validate_op({'op': 'set_type_material', 'eid': 378, 'target': 751})]
def mat(f):
    l = [x for x in rvtgen.Gen(f).e.trace(378)[3] if x[1] == 'Symbol.m_renderStyleId']; assert len(l) == 1; return l[0][4]
os.environ.pop('RVTBALLET_TYPEMAT_ANY_YEAR', None)
try: edit.apply_full(buf, op()); print('FAIL 2025 accepted without bypass'); sys.exit(1)
except edit.EditError as e: print('refused by default:', str(e)[:60])
os.environ['RVTBALLET_TYPEMAT_ANY_YEAR'] = '1'
out = edit.apply_full(buf, op()); t = tempfile.mkdtemp() + '/o.rvt'; open(t, 'wb').write(out[0])
a, b = mat(P), mat(t)
assert str(a) == 'EID(1075)' and str(b) == 'EID(751)', (a, b)
print('ok: 2025 Material', a, '->', b)
