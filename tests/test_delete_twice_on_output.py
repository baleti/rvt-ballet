"""c6x-rvtread 394: delete applied to an output where the element is already gone: refused or byte-identical, never a second change or damage. Structural 2024 floor 621720."""
import os, sys, tempfile, shutil, hashlib
import atexit as _ax, shutil as _sh; _T = tempfile.mkdtemp(); _ax.register(_sh.rmtree, _T, True); os.environ['SAVEGATE_JOURNAL'] = _T + '/j'; os.environ['SAVEGATE_CACHE'] = _T + '/c'; os.environ['RVTBALLET_SNAPSHOT_CACHE'] = _T + '/snap'; os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'; os.environ['RVTBALLET_ENABLE_DELETE'] = '1'
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
SRC = os.path.expanduser('~/rvt-research/corpus/2024/43_Snowdon_Towers_Sample_Structural.rvt'); F = 621720
from rvtballet import save, edit
if not os.path.exists(SRC) or not save.SaveSessions().available: print('skip'); sys.exit(0)
src = os.path.join(_T, 'src.rvt'); shutil.copy(SRC, src)
d = save.SaveSessions().doc('m', src)
nb, _ = edit.apply_full(d.buf, [edit.validate_op({'op': 'delete', 'eid': F})])
try: nb2, _ = edit.apply_full(nb, [edit.validate_op({'op': 'delete', 'eid': F})]); r = 'identical' if nb2 == nb else 'DIFFERS'
except edit.EditError as e: r = 'refused'
assert r in ('identical', 'refused'), r
print('OK delete on already-deleted output:', r)
