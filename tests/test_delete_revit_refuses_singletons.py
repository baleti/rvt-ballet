"""c7x-opusmoves j79 (+ j86: built-in CompoundCeilingType 567 refused by Revit, user type 7030 still deletes): Revit 2024's own Document.Delete refuses BasePoint 80928/80931 and AutoJoinTracker 75944 on the 2024 Construction template (ArgumentException 'One or more of the elementIds cannot be deleted'). Before the fix our delete accepted them (classes were in DELETE_VM_VERIFIED from a clean VM open), i.e. we produced a file Revit cannot produce. Now refused, also with RVTBALLET_DELETE_ANY=1, and the source bytes are untouched."""
import os, sys, tempfile, shutil, hashlib, glob
import atexit as _ax, shutil as _sh; _T = tempfile.mkdtemp(); _ax.register(_sh.rmtree, _T, True); os.environ['SAVEGATE_JOURNAL'] = _T + '/j'; os.environ['SAVEGATE_CACHE'] = _T + '/c'; os.environ['RVTBALLET_SNAPSHOT_CACHE'] = _T + '/snap'; os.environ['RVTBALLET_ENABLE_DELETE'] = '1'; os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'; os.environ.pop('RVTBALLET_DELETE_YEAR_ANY', None)
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from rvtballet import save, edit
g = glob.glob(os.path.expanduser('~/rvt-research/corpus/2024/*Construction-DefaultMetric.rte'))
if not g or not save.SaveSessions().available: print('skip'); sys.exit(0)
src = os.path.join(_T, 'src.rte'); shutil.copy(g[0], src); h0 = hashlib.sha256(open(src, 'rb').read()).hexdigest()
d = save.SaveSessions().doc('m', src)
for any_ in ('0', '1'):
    os.environ['RVTBALLET_DELETE_ANY'] = any_
    for e in (80928, 80931, 75944):
        try: edit.apply_full(d.buf, [edit.validate_op({'op': 'delete', 'eid': e})]); raise SystemExit('ACCEPTED delete of %d (DELETE_ANY=%s): Revit refuses this delete' % (e, any_))
        except edit.EditError as x: assert 'Revit itself refuses' in str(x), (e, str(x)[:200])
os.environ['RVTBALLET_DELETE_ANY'] = '0'
try: edit.apply_full(d.buf, [edit.validate_op({'op': 'delete', 'eid': 567})]); raise SystemExit('ACCEPTED built-in CompoundCeilingType 567 delete: Revit refuses it (j86)')
except edit.EditError as x: assert 'built-in' in str(x), str(x)[:200]
edit.apply_full(d.buf, [edit.validate_op({'op': 'delete', 'eid': 7030})])      # a user ceiling type still deletes (VM PASS j86)
assert hashlib.sha256(open(src, 'rb').read()).hexdigest() == h0
S2 = os.path.expanduser('~/rvt-research/corpus/2024/43_Snowdon_Towers_Sample_Structural.rvt')      # j80: Revit refuses AssemblyCodeTable 505525 too
if os.path.exists(S2):
    s2 = os.path.join(_T, 's2.rvt'); shutil.copy(S2, s2); d2 = save.SaveSessions().doc('s2', s2)
    try: edit.apply_full(d2.buf, [edit.validate_op({'op': 'delete', 'eid': 505525})]); raise SystemExit('ACCEPTED AssemblyCodeTable 505525 delete: Revit refuses it')
    except edit.EditError as x: assert 'Revit itself refuses' in str(x), str(x)[:200]
print('singleton deletes refused OK')
