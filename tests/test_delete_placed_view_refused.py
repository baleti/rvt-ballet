"""Delete regression (rung 2, c1x-rvtdel item 153): the plan view 'Top of Footing' (DBViewPlan 843511) of Structural 2024 is placed on sheet S100 by a viewport. Deleting it must be refused (EditError), never accepted with the viewport left pointing at a missing view. Skips without the sample."""
import os, sys, tempfile, shutil
os.environ['RVTBALLET_ENABLE_DELETE'] = '1'; os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'
import atexit as _ax, shutil as _sh; _T = tempfile.mkdtemp(); _ax.register(_sh.rmtree, _T, True); os.environ['SAVEGATE_JOURNAL'] = _T + '/j'; os.environ['SAVEGATE_CACHE'] = _T + '/c'; os.environ['RVTBALLET_SNAPSHOT_CACHE'] = _T + '/snap'; os.environ['RVTBALLET_EDIT_BACKUPS'] = _T + '/b'
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
for p in (os.path.expanduser('~/rvt-research'), os.path.expanduser('~/rvt-research/write-lab'), os.path.expanduser('~/src/savegate')): sys.path.insert(0, p)
SRC = os.path.expanduser('~/rvtfix/corpus/2024/43_Snowdon_Towers_Sample_Structural.rvt')
from rvtballet import save, edit
import rvt_params
if not os.path.exists(SRC) or not save.SaveSessions().available: print('skip'); sys.exit(0)
src = os.path.join(_T, 'src.rvt'); shutil.copy(SRC, src)
pr = rvt_params.params(src)


try: edit.apply_full(save.SaveSessions().doc('mview', src).buf, [edit.validate_op({'op': 'delete', 'eid': 843511})]); raise SystemExit('placed view delete must be refused: its viewport would dangle')
except edit.EditError as e: print('placed view refused OK', str(e)[:80], flush=True)
print('PASS')
