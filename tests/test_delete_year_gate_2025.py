"""c3x-rvtdel: the delete whitelist is VM-verified on 2024 (2026 only SWall/FamilyInstance/Floor). 2025 verified only for SWall/FamilyInstance (ledger PASS rows, Revit 2025 VM): the year gate must NOT refuse a FamilyInstance, but must still refuse other classes (c4x-rvtdiff 177). Autodesk 2025 Structural sample."""
import os, sys, tempfile, shutil
_T = tempfile.mkdtemp(); os.environ.update(SAVEGATE_JOURNAL=_T+'/j', SAVEGATE_CACHE=_T+'/c', RVTBALLET_SNAPSHOT_CACHE=_T+'/snap', RVTBALLET_EDIT_BACKEND='rvtedit', RVTBALLET_ENABLE_DELETE='1')
os.environ.pop('RVTBALLET_DELETE_ANY', None)
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
for p in (os.path.expanduser('~/rvt-research'), os.path.expanduser('~/rvt-research/write-lab')): sys.path.insert(0, p)
SRC = os.path.expanduser('~/rvt-research/corpus/2025/49_Snowdon_Towers_Sample_Structural.rvt')
from rvtballet import save, edit
import rvt_params
if not os.path.exists(SRC) or not save.SaveSessions().available: print('skip'); sys.exit(0)
try:
    src = os.path.join(_T, 's.rvt'); shutil.copy(SRC, src); d = save.SaveSessions().doc('m', src)
    ids = [e for e, v in rvt_params.params(src).items() if isinstance(v, dict) and v.get('class') == 'FamilyInstance'][:3]
    assert ids, 'no FamilyInstance'
    for i in ids:
        try: edit.apply_full(d.buf, [edit.validate_op({'op': 'delete', 'eid': i})])
        except edit.EditError as e: assert 'not VM-verified on Revit 2025' not in str(e), str(e)   # other guards (tag, hosted, view owner) may still refuse
    P = rvt_params.params(src); seen = set(); other = []
    for e, v in P.items():      # c7x-opusmoves 2026-11-29: one id per class (up to 6 classes); class-specific guards (e.g. CategoryElem 'still named by') can refuse before the year gate, so require >= 1 year-gate refusal and 0 accepts
        c = v.get('class') if isinstance(v, dict) else None
        if c and c not in ('FamilyInstance', 'SWall', 'IndependentTag', 'RoomTag', 'TextNote', 'AngularDim') and c in edit.DELETE_VM_VERIFIED and c not in seen and len(other) < 6: seen.add(c); other.append(e)
    yg = 0
    for i in other:
        try: edit.apply_full(d.buf, [edit.validate_op({'op': 'delete', 'eid': i})]); raise SystemExit('FAIL: 2025 non-whitelisted class deleted: %d' % i)
        except edit.EditError as e: yg += 'not VM-verified on Revit 2025' in str(e)
    assert yg >= 1, 'no delete reached the 2025 year gate (%d tried)' % len(other)
    print('OK 2025 year gate: FamilyInstance passes the gate, others refused', len(ids), len(other))
finally: shutil.rmtree(_T, ignore_errors=True)
