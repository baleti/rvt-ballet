"""c7x-opusmoves item 57: delete of a pinned element (Element.m_locked = 1) is refused, as the Revit UI does; moves/rotates already refused pinned elements, _delete had no check.
The pin is simulated (edit._is_pinned patched for the target) on a delete that is otherwise accepted: user ceiling type 7030 on the Autodesk 2024 Construction template (VM PASS j86). Source file untouched."""
import os, sys, tempfile, shutil, hashlib, glob
import atexit as _ax, shutil as _sh; _T = tempfile.mkdtemp(); _ax.register(_sh.rmtree, _T, True); os.environ.update(SAVEGATE_JOURNAL=_T + '/j', SAVEGATE_CACHE=_T + '/c', RVTBALLET_EDIT_BACKEND='rvtedit', RVTBALLET_ENABLE_DELETE='1', RVTBALLET_DELETE_ANY='0', RVT_CORE_NOCACHE='1')
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from rvtballet import save, edit
g = glob.glob(os.path.expanduser('~/rvt-research/corpus/2024/*Construction-DefaultMetric.rte'))
if not g or not save.SaveSessions().available: print('skip'); sys.exit(0)
src = os.path.join(_T, 'src.rte'); shutil.copy(g[0], src); h0 = hashlib.sha256(open(src, 'rb').read()).hexdigest()
d = save.SaveSessions().doc('m', src)
E = 7030
pin0 = edit._is_pinned
edit._is_pinned = lambda ed, eid: True if int(eid) == E else pin0(ed, eid)
try:
    try: edit.apply_full(d.buf, [edit.validate_op({'op': 'delete', 'eid': E})]); raise SystemExit('ESCAPE: pinned element %d was deleted' % E)
    except edit.EditError as x: assert 'pinned' in str(x) and str(E) in str(x), str(x)[:200]
finally: edit._is_pinned = pin0
edit.apply_full(d.buf, [edit.validate_op({'op': 'delete', 'eid': E})])      # unpinned: still accepted
assert hashlib.sha256(open(src, 'rb').read()).hexdigest() == h0
print('pinned delete refused, unpinned delete accepted OK')
