"""# RVT_TEST_TIMEOUT=2400. Level delete rule B on the Revit 2021/2022 schema names (PlanViewRange2.m_levelIds / m_offsets, same layout as 2023+
m_viewDepthPlaneLevelIds / m_viewDepthPlaneOffsets): Autodesk 2022 Construction template, level 5855 (RVTBALLET_PRE2024_OPS=1). Plan view 4664 keeps a
view range naming 5855; after the delete its slots name the view's own level and the absolute heights are unchanged. Fails without the alias (refused:
survivor 4664 layout not covered). Skip when absent."""
import os, sys, struct
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'); sys.path.insert(0, R)
F = os.path.expanduser('~/rvt-research/corpus/2022/65_Construction-DefaultMetric.rte')
if not os.path.exists(F): print('skip'); sys.exit(0)
os.environ.pop('RVTBALLET_DELETE_ANY', None)
os.environ.update(RVTBALLET_EDIT_BACKEND='rvtedit', RVTBALLET_DELETE_LEVEL_CASCADE='1', RVTBALLET_ENABLE_DELETE='1', RVTBALLET_PRE2024_OPS='1', RVTBALLET_LEVEL_DELETE_ANY_4B='1')      # mechanics only: 2021/2022 level delete is refused by default (Revit VM j20r)
from rvtballet import edit
try: out, gone = edit.apply_full(open(F, 'rb').read(), [edit.validate_op({'op': 'delete', 'eid': 5855})])
except (edit.EditError, NotImplementedError) as x: print('FAIL refused:', str(x)[:300]); sys.exit(1)
import tempfile, rvtgen
o = tempfile.mktemp(suffix='.rte', prefix='lvldel22-'); open(o, 'wb').write(out)
def vr(p, v):
    g = rvtgen.Gen(p); L = g.e.trace(v)[3]; b = bytes(g.template(v)['rec']); sh = g.e.trace(v)[1]
    i = [l for l in L if l[1] == 'PlanViewRange2.m_levelIds'][0]; f = [l for l in L if l[1] == 'PlanViewRange2.m_offsets'][0]
    lv = [l for l in L if l[1] == 'DBView.m_genElemId'][0]
    return list(struct.unpack_from('<5I', b, i[2] - sh)), list(struct.unpack_from('<5d', b, f[2] - sh)), struct.unpack_from('<I', b, lv[2] - sh)[0]
(ib, ob, vl), (io, oo, _) = vr(F, 4664), vr(o, 4664); os.remove(o)
assert 5855 in ib and 5855 not in io, (ib, io)
moved = [j for j in range(5) if ib[j] == 5855]
assert all(io[j] == vl for j in moved) and all(io[j] == ib[j] for j in range(5) if j not in moved), (ib, io, vl)
assert all(oo[j] == ob[j] for j in range(5) if j not in moved) and all(oo[j] != ob[j] for j in moved), (ob, oo)
print('OK 2022 level 5855 delete: view 4664 range slots', moved, 're-anchored to level', vl)
