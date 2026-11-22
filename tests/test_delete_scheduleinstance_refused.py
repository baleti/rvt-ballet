"""Delete regression (c1x-rvtdel item 162, ESCAPE found by tools/rvt_dangling_raw.py): Structural 2024 ScheduleInstance 1027944 is named by DBViewSchedule 1027940; an accepted delete left that back-reference dangling. Must be refused. Skips without the sample."""
import os, sys, tempfile, atexit, shutil
os.environ['RVTBALLET_ENABLE_DELETE'] = '1'; os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'
_T = tempfile.mkdtemp(); atexit.register(shutil.rmtree, _T, True); os.environ.update(SAVEGATE_JOURNAL=_T + '/j', SAVEGATE_CACHE=_T + '/c', RVTBALLET_SNAPSHOT_CACHE=_T + '/snap')
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
for p in (os.path.expanduser('~/rvt-research'), os.path.expanduser('~/rvt-research/write-lab')): sys.path.insert(0, p)
SRC = os.path.expanduser('~/rvtfix/corpus/2024/43_Snowdon_Towers_Sample_Structural.rvt')
from rvtballet import save, edit
if not os.path.exists(SRC) or not save.SaveSessions().available: print('skip'); sys.exit(0)
d = save.SaveSessions().doc('m', SRC)
try: edit.apply_full(d.buf, [edit.validate_op({'op': 'delete', 'eid': 1027944})]); raise SystemExit('ScheduleInstance 1027944 delete must be refused: DBViewSchedule 1027940 names it')
except edit.EditError as e: print('refused OK', str(e)[:80]); print('PASS')
