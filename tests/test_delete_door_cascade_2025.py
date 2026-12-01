"""Delete regression (rung 2, c1x-rvtdel item 197): deleting a hosted door in a Revit 2025 file is REFUSED while the host wall and the generated wall piece still name it (an old-path output left the host wall naming the deleted door).  Revit twin (2025 VM, item 195): Delete(door) -> 2 ids.  Local witness (Autodesk sample base + Revit-made door); skips when absent."""
import os, sys, tempfile, shutil
os.environ['RVTBALLET_ENABLE_DELETE'] = '1'; os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'
import atexit as _ax, shutil as _sh; _T = tempfile.mkdtemp(); _ax.register(_sh.rmtree, _T, True); os.environ['SAVEGATE_JOURNAL'] = _T + '/j'; os.environ['SAVEGATE_CACHE'] = _T + '/c'
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
for p in (os.path.expanduser('~/rvt-research'), os.path.expanduser('~/rvt-research/write-lab'), os.path.expanduser('~/src/savegate')): sys.path.insert(0, p)
SRC = os.path.expanduser(os.environ.get('DOOR25_WITNESS', '~/c1x-door/y2025/door.rvt')); DOOR, PIECE, HOST = 1410921, 1410923, 593193
from rvtballet import save, edit
if not os.path.exists(SRC) or not save.SaveSessions().available: print('skip'); sys.exit(0)
src = os.path.join(_T, 'src.rvt'); shutil.copy(SRC, src)
d = save.SaveSessions().doc('m', src)
ops = [edit.validate_op({'op': 'delete', 'eid': DOOR})]
try: edit.apply_full(d.buf, ops); raise SystemExit('ESCAPE: hosted door delete accepted while walls still name it')
except edit.EditError as e:
    assert 'named by wall' in str(e) and str(HOST) in str(e), e       # refusal until the host-wall reference rewrite exists (item 198); Revit twin removes door + generated wall only
print('door delete refused while walls name it OK')
