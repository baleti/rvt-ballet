"""c3x-opusjudge 2026-11-28: change_type on a NON-derived instance (m_symbolId == m_masterSymbolId) must re-point BOTH fields.
VM (Revit 2024, Autodesk Structural sample, 671837: 671821 -> 677653): rewriting m_masterSymbolId alone left m_symbolId = 671821 and Revit
drew the OLD type (bbox z -44..-19 = unedited control) while Revit's own ChangeTypeId twin had z -23.5..-17.5. Fails without the fix
(m_symbolId stays 671821). Autodesk sample; skipped when absent."""
import atexit, shutil as _sh, tempfile as _tf
_made = []
_mk0 = _tf.mkdtemp
def _mk(*a, **k):
    d = _mk0(*a, **k); _made.append(d); return d
_tf.mkdtemp = _mk; atexit.register(lambda: [_sh.rmtree(d, ignore_errors=True) for d in _made])
import os, re, sys
os.environ['RVTBALLET_CHANGETYPE_RESEARCH'] = '1'      # change_type is research-only since 2026-11-28 (stale geometry, VM); this test exercises the op's own guards/machinery
os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'; os.environ['RVTBALLET_ENABLE_CHANGETYPE'] = '1'
os.environ.pop('RVTBALLET_CHANGETYPE_DERIVED_INST', None); os.environ['RVTBALLET_CHANGETYPE_JOINED'] = '1'      # 671837 is joined with foundation 670988 (refused by default, see test_changetype_joined_refused.py); this test checks the symbol fields
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
sys.path[:0] = [os.path.expanduser(p) for p in ('~/rvt-research', '~/rvt-research/write-lab')]
D = os.path.expanduser('~/rvt-research/corpus/2024')
F = [os.path.join(D, n) for n in os.listdir(D) if n.endswith('Sample_Structural.rvt')] if os.path.isdir(D) else []
if not F: print('skip: sample absent'); sys.exit(0)
from rvtballet import edit
import rvt_xcache
out, _ = edit.apply_full(open(F[0], 'rb').read(), [edit.validate_op({'op': 'change_type', 'eid': 671837, 'type_eid': 677653})])
p = os.path.join(_tf.mkdtemp(), 'o.rvt'); open(p, 'wb').write(out)
r = [v for k, v in rvt_xcache.get_x(p)['recs'].items() if k[0] == 671837][0]
s = str(r.get('fields'))
sym = re.search(r"'m_symbolId': EID\((\d+)\)", s).group(1); mst = re.search(r"'m_masterSymbolId': EID\((\d+)\)", s).group(1)
assert (sym, mst) == ('677653', '677653'), ('m_symbolId', sym, 'm_masterSymbolId', mst)
print('OK non-derived change_type re-points m_symbolId and m_masterSymbolId to 677653')
