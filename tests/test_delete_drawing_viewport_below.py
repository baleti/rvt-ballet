"""Delete regression (rung 2, c1x-rvtdel item 157): Construction 2024 DBDrawing 269 / 361 are named by Viewport 268 / 360 (id just BELOW the drawing). Deleting the drawing alone used to be accepted ([269] only), leaving the viewport and view 266 pointing at a missing element. Must be refused. A viewport delete (268) is ALSO refused since item 158 (DBDrawing 269 still names it; Revit's rewrite of that back-reference is unmeasured). Skips without the sample."""
import os, sys, tempfile, atexit, shutil
os.environ['RVTBALLET_ENABLE_DELETE'] = '1'; os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'
_T = tempfile.mkdtemp(); atexit.register(shutil.rmtree, _T, True); os.environ.update(SAVEGATE_JOURNAL=_T + '/j', SAVEGATE_CACHE=_T + '/c', RVTBALLET_SNAPSHOT_CACHE=_T + '/snap')
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
for p in (os.path.expanduser('~/rvt-research'), os.path.expanduser('~/rvt-research/write-lab')): sys.path.insert(0, p)
SRC = os.path.expanduser('~/rvtfix/corpus/2024/71_Construction-DefaultMetric.rte')
from rvtballet import save, edit
if not os.path.exists(SRC) or not save.SaveSessions().available: print('skip'); sys.exit(0)
d = save.SaveSessions().doc('m', SRC)
for eid in (269, 361):
    try: edit.apply_full(d.buf, [edit.validate_op({'op': 'delete', 'eid': eid})]); raise SystemExit('drawing %d delete must be refused: its viewport would dangle' % eid)
    except edit.EditError as e: print('refused OK', eid, str(e)[:70], flush=True)
try: edit.apply_full(d.buf, [edit.validate_op({'op': 'delete', 'eid': 268})]); raise SystemExit('viewport 268 delete must be refused: DBDrawing 269 still names it')
except edit.EditError as e: print('refused OK 268', str(e)[:70], flush=True)
print('PASS')
