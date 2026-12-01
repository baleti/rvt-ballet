"""c4x-opusyears 245: the LIMITED-verification SAVE AS (save_as_light, savegate verify=False, so no element-level / name_mirror check) of a
type co-rename and of the opt-in family rename must write exactly the bytes of the fully verified SAVE AS (VM strict-twin PASS j227 / j238
for these ops), and leave the source untouched. Autodesk 2025 Construction template (local corpus): type 407 (+ surrogate 408), family 405."""
import os, sys, hashlib, tempfile, shutil
H = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.environ.update(RVTBALLET_EDIT_BACKEND='rvtedit', RVT_GEOM='1', RVTBALLET_ENABLE_FAMRENAME='1')
sys.path[:0] = [H, os.path.expanduser('~/rvt-research/write-lab'), os.path.expanduser('~/rvt-research')]
S = os.path.expanduser('~/rvt-research/corpus/2025/74_Construction-DefaultMetric.rte')
if not os.path.exists(S): print('skip: sample absent'); sys.exit(0)
from rvtballet import save, edit
sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()
h0 = sha(S); T = tempfile.mkdtemp(prefix='c245-'); bad = []
try:
    for tag, op in (('type', {'op': 'set_string', 'eid': 407, 'field': 'SymbolInfo.m_name', 'value': 'c245 type'}),
                    ('family', {'op': 'set_string', 'eid': 405, 'field': 'FamilyBase.m_name', 'value': 'c245 fam'})):
        out = {}
        for how in ('save_as', 'save_as_light'):
            ss = save.SaveSessions(); dst = '%s/%s_%s.rte' % (T, tag, how)
            try: save.add_edit(ss, 'm', S, edit.validate_op(dict(op))); getattr(save, how)(ss, 'm', S, dst); out[how] = sha(dst)
            finally: [x.close() for x in ss.docs.values()]
        same = out['save_as'] == out['save_as_light']; print(tag, 'light bytes == full-verify bytes', same, out['save_as'][:12])
        if not same: bad.append((tag, out))
finally: shutil.rmtree(T, ignore_errors=True)
print('source untouched', sha(S) == h0)
assert sha(S) == h0 and not bad, bad
print('ok')
