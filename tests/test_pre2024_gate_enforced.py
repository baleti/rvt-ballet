"""The per-op year gate for Revit 2020-2023 must hold at WRITE time. savegate checks the writable years only when the document is opened, and _pre2024_open widens
them at open (RVTBALLET_PRE2024_OPS=1), so before the fix in save._guard an opened 2021 document saved a raw new_bytes SAVE AS, a limited-verification SAVE AS
and a no-op SAVE AS although none is on the per-op allow-list. Autodesk Construction 2021 template; the approved set_string SAVE AS must still save.
Fails without the fix (the three unapproved saves write a file)."""
import os, sys, glob, tempfile, shutil, hashlib
os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'; T = tempfile.mkdtemp()
if os.environ.get('GE_ENV', '1') == '1': os.environ['RVTBALLET_PRE2024_OPS'] = '1'      # GE_ENV=0 with GE_YEAR=2022/2023: the default-on SAVE AS path (3bd5613) widens the year at open without the env
else: os.environ.pop('RVTBALLET_PRE2024_OPS', None)
os.environ['SAVEGATE_JOURNAL'] = T + '/j'; os.environ['SAVEGATE_CACHE'] = T + '/c'
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
sys.path[:0] = [os.path.expanduser(p) for p in ('~/rvt-research', '~/rvt-research/write-lab')]
import rvt_params
from rvtballet import save, edit
g = lambda x: (x.get('params', x) if isinstance(x, dict) else {})
sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()

def test_gate_enforced_at_write():
    f = (glob.glob(os.path.expanduser('~/rvt-research/corpus/%s/*Construction-DefaultMetric.rte' % os.environ.get('GE_YEAR', '2021'))) or [None])[0]; assert f, 'Autodesk 2021 template missing'
    src = T + '/s.rte'; shutil.copy(f, src); h0 = sha(src); P0 = rvt_params.params(src)
    E = next(e for e, d in P0.items() if g(d).get('Comments') == '')
    op = lambda: edit.validate_op({'op': 'set_string', 'eid': E, 'param': 'Comments', 'value': 'gate'})
    res = {}
    def attempt(name, fn):
        ss = save.SaveSessions(); dest = T + '/o_%s.rte' % name
        try: fn(ss, dest); res[name] = 'saved'
        except Exception as ex: res[name] = 'refused ' + type(ex).__name__
        for d in ss.docs.values(): d.close()
        if res[name] != 'saved': assert not os.path.exists(dest), (name, 'refusal left an output')
        assert sha(src) == h0, (name, 'source changed')
    attempt('approved', lambda ss, d: (save.add_edit(ss, 'a', src, op()), save.save_as(ss, 'a', src, d)))
    attempt('raw_bytes', lambda ss, d: save.save_as(ss, 'b', src, d, new_bytes=bytes(ss.doc('b', src).buf)))
    attempt('noop', lambda ss, d: save.save_as(ss, 'c', src, d))
    attempt('light', lambda ss, d: (save.add_edit(ss, 'e', src, op()), save.save_as_light(ss, 'e', src, d)))
    print(res)
    assert res['approved'] == 'saved', res
    P = rvt_params.params(T + '/o_approved.rte'); assert g(P[E]).get('Comments') == 'gate'
    bad = [k for k in ('raw_bytes', 'noop', 'light') if res[k] == 'saved']; assert not bad, ('unapproved pre-2024 writes went through', bad, res)
    print('PASS')

if __name__ == '__main__':
    try: test_gate_enforced_at_write()
    finally: shutil.rmtree(T, ignore_errors=True)
