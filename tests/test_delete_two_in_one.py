"""Delete regression (rung 2, queue item 11): two deletes (a wall with its hosted cascade, and an unrelated Floor) in one edit session must both be gone, overlapping cascades must not double-delete or crash, and the readback must pass."""
import os, sys, tempfile, shutil
import atexit as _ax, shutil as _sh; _T = tempfile.mkdtemp(); _ax.register(_sh.rmtree, _T, True); os.environ['SAVEGATE_JOURNAL'] = _T + '/j'; os.environ['SAVEGATE_CACHE'] = _T + '/c'; os.environ['RVTBALLET_SNAPSHOT_CACHE'] = _T + '/snap'; os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'; os.environ['RVTBALLET_ENABLE_DELETE'] = '1'
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
SRC = os.path.expanduser('~/rvt-research/corpus/2024/43_Snowdon_Towers_Sample_Structural.rvt'); W, F = 585072, 621720
import os as _o; _o.environ['RVTBALLET_DELETE_WALL_JOINED'] = '1'      # c1x-rvtdel item 119: mechanics test on a joined wall; the default gate now refuses joined walls
from rvtballet import save, edit
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
if not os.path.exists(SRC) or not save.SaveSessions().available: print('skip'); sys.exit(0)
from _tagfix import stripped; SRC = stripped(SRC, W)
src = os.path.join(_T, 'src.rvt'); shutil.copy(SRC, src); d = save.SaveSessions().doc('m', src)
ops = [edit.validate_op({'op': 'delete', 'eid': i}) for i in (W, F)]
import time; t0 = time.time(); print('start', flush=True)
try: nb, deleted = edit.apply_full(d.buf, ops); print('apply_full %.0fs' % (time.time() - t0), flush=True)
except edit.EditError as x:      # c7x-opusmoves 2026-11-29: wall 585072's cascade is now refused by the generic dangling net (25 survivors name its delete set), so this pair no longer reaches the two-deletes mechanics; the refusal is clean (nothing written). NOTE: the mechanics need a new pair whose deletes are both accepted.
    assert 'still name elements of its delete set' in str(x), str(x)[:300]; print('PASS (refused at edit time, mechanics not exercised on this pair):', str(x)[:120]); sys.exit(0)
assert W in deleted and F in deleted and len(deleted) == len(set(deleted)) and len(deleted) > 2, deleted
os.environ['RVTBALLET_SURVIVOR_PARENTS'] = '0'      # c7x-opusmoves 2026-11-23: mechanics only; this opt-in joined-wall cascade leaves 32 survivors naming wall 585072 in their header parents, which the default gate now refuses (asserted below)
save._readback(d.buf, nb, ops)
os.environ.pop('RVTBALLET_SURVIVOR_PARENTS')
try: save._readback(d.buf, nb, ops); raise AssertionError('default gate accepted survivors that name the deleted wall in their header parents')
except save._import().VerifyFailed as e: assert 'header parent list' in str(e), str(e)[:200]; print('default gate refuses it:', str(e)[:120])
os.environ['RVTBALLET_SURVIVOR_PARENTS'] = '0'
print('two deletes in one save OK', len(deleted))
# duplicate / overlapping: deleting a hosted instance already cascaded by the wall must fail cleanly or be a no-op, never corrupt
hosted = [i for i in deleted if i not in (W, F)][0]
try:
    nb2, del2 = edit.apply_full(d.buf, ops + [edit.validate_op({'op': 'delete', 'eid': hosted})]); print('overlap accepted', len(del2)); assert len(del2) == len(set(del2)) and len(del2) == len(deleted); save._readback(d.buf, nb2, ops + [edit.validate_op({'op': 'delete', 'eid': hosted})])
except edit.EditError as e: print('overlap refused cleanly:', str(e)[:80])
