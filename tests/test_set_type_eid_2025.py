"""c1x-rvttype: set_type_eid on Revit 2025 Autodesk HVAC sample (Snowdon): symbol 579392 'Arrow Type' 579117 -> 579118 (the 2024 Revit pair ids; same ids in 2025).
Default refuses 2025; with RVTBALLET_TYPEEID_ANY_YEAR=1 only that symbol record differs and the parameter reads back 579118. Not a Revit verdict. Skips if the sample is absent."""
import os, sys, tempfile
H = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
P = os.path.expanduser('~/rvt-research/corpus/2025/48_Snowdon_Towers_Sample_HVAC.rvt')
if not os.path.exists(P): print('skip: 2025 sample absent'); sys.exit(0)
os.environ.update(RVTBALLET_EDIT_BACKEND='rvtedit', RVTBALLET_ENABLE_TYPEEID='1', RVT_GEOM='1')
sys.path[:0] = [H, os.path.expanduser('~/rvt-research/write-lab'), os.path.expanduser('~/rvt-research')]
from rvtballet import edit
import rvtgen
def val(f):
    log = rvtgen.Gen(f).e.trace(579392)[3]
    k = [j for j, l in enumerate(log) if l[1] == 'NamedParam.m_paramId' and edit._eid_val(l[4]) == PID]; assert len(k) == 1
    return [edit._eid_val(x[4]) for x in log[max(k[0] - 12, 0):k[0] + 12] if x[1] == 'NamedParam.m_elemId']
log = rvtgen.Gen(P).e.trace(579392)[3]
k = [j for j, l in enumerate(log) if l[1] == 'NamedParam.m_elemId' and edit._eid_val(l[4]) == 579117][0]
PID = next(edit._eid_val(log[j][4]) for j in range(k - 12, k + 12) if log[j][1] == 'NamedParam.m_paramId')
buf = open(P, 'rb').read(); op = lambda: [edit.validate_op({'op': 'set_type_eid', 'eid': 579392, 'pid': PID, 'target': 579118})]
os.environ.pop('RVTBALLET_TYPEEID_ANY_YEAR', None)
try: edit.apply_full(buf, op()); print('FAIL 2025 accepted without bypass'); sys.exit(1)
except edit.EditError as e: print('refused by default:', str(e)[:60])
os.environ['RVTBALLET_TYPEEID_ANY_YEAR'] = '1'
out = edit.apply_full(buf, op()); t = tempfile.mkdtemp() + '/o.rvt'; open(t, 'wb').write(out[0] if isinstance(out[0], (bytes, bytearray)) else out[1])
a, b = val(P), val(t); assert a == [579117] and b == [579118], (a, b); print('ok: 2025 Arrow Type', a, '->', b, 'out', t)
