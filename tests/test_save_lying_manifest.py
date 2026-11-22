"""a REAL edit (level 355 rename) saved while the manifest declares a DIFFERENT element is REFUSED (422 verify_failed): the changed element 355 shows up as unexpected, nothing written. Replaces the stale premise of test_save_changed_detail (level rename now saves 200 when honestly declared)."""
import atexit, shutil as _sh, tempfile as _tf
_made = []
_mkd0 = _tf.mkdtemp
def _mkd(*a, **k):
    d = _mkd0(*a, **k); _made.append(d); return d
_tf.mkdtemp = _mkd; atexit.register(lambda: [_sh.rmtree(d, ignore_errors=True) for d in _made])
import os, sys, tempfile, shutil
_T = tempfile.mkdtemp(); os.environ['SAVEGATE_JOURNAL'] = _T + '/j'; os.environ['SAVEGATE_CACHE'] = _T + '/c'; os.environ['RVTBALLET_SNAPSHOT_CACHE'] = '0'; os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
RTE = os.path.expanduser('~/rvt-research/write-lab/scenes/classtests/2024_writer_cols2.rte')
from rvtballet import save
sg = save._import()
if not os.path.exists(RTE) or not sg: print('skip'); sys.exit(0)
src = os.path.join(_T, 'src.rvt'); shutil.copy(RTE, src); ss = save.SaveSessions(); d = ss.doc('m', src)
save.add_edit(ss, 'm', src, {'op': 'set_string', 'eid': 355, 'value': 'Level 1 renamed', 'field': 'DatumPlane.m_text'})
nb, man = save._pending(ss, 'm', d, None, None)
assert 'el:355' in str(man), man
dest = os.path.join(_T, 'o.rvt')
try: save.save_as(ss, 'm', src, dest, new_bytes=nb, manifest={'modified': ['el:301595']}); raise SystemExit('FAIL: an edit of 355 declared as 301595 was accepted')
except sg.VerifyFailed as e:
    u = str(e.report['unexpected']); assert '355' in u, e.report; assert not os.path.exists(dest)
r = save.save_as(ss, 'm', src, os.path.join(_T, 'ok.rvt'), new_bytes=nb, manifest=man); assert r['ok'] and r['verify']['n_unexpected'] == 0
print('save lying manifest OK: undeclared change of el:355 refused (nothing written); the honest manifest saves')
