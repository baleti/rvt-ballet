"""Per-op year gate for Revit 2020-2023: SAVE AS of a set_string edit is refused by default (year not writable), saved and read back correctly with RVTBALLET_PRE2024_OPS=1,
and an op outside the allow-list (delete) is still refused with the env on. Autodesk Construction templates (local corpus); source never touched."""
import os, sys, glob, tempfile, shutil, hashlib
os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'; T = tempfile.mkdtemp()
os.environ['SAVEGATE_JOURNAL'] = T + '/j'; os.environ['SAVEGATE_CACHE'] = T + '/c'
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
sys.path[:0] = [os.path.expanduser(p) for p in ('~/rvt-research', '~/rvt-research/write-lab')]
import rvt_params
from rvtballet import save, edit
g = lambda x: (x.get('params', x) if isinstance(x, dict) else {})
sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()
n = 0
try:
    for y in ('2021', '2022', '2023'):
        fs = glob.glob(os.path.expanduser('~/rvt-research/corpus/%s/*Construction-DefaultMetric.rte' % y))
        if not fs: continue
        src = T + '/s%s.rte' % y; shutil.copy(fs[0], src); h0 = sha(src); P0 = rvt_params.params(src)
        E = next(e for e, d in P0.items() if g(d).get('Comments') == '')
        for env, ops, want in (('0', [{'op': 'set_string', 'eid': E, 'param': 'Comments', 'value': 'opus'}], False), ('1', [{'op': 'set_string', 'eid': E, 'param': 'Comments', 'value': 'opus'}], True), ('1', [{'op': 'delete', 'eid': E}], False)):
            os.environ['RVTBALLET_PRE2024_OPS'] = env; ss = save.SaveSessions(); mid = 'm' + y + env + str(want)
            dest = T + '/o%s%s%s.rte' % (y, env, want)
            try:
                for o in ops: save.add_edit(ss, mid, src, edit.validate_op(o))
                save.save_as(ss, mid, src, dest); saved = True
            except Exception as ex:
                import traceback; traceback.print_exc(limit=-6) if os.environ.get("DBG") else None; saved = False; why = type(ex).__name__ + str(ex)[:60]
            assert saved == want, (y, env, ops[0]['op'], saved, '' if saved else why)
            assert sha(src) == h0, (y, 'source changed')
            if want:
                P = rvt_params.params(dest); assert g(P[E]).get('Comments') == 'opus', (y, g(P[E]).get('Comments'))
                bad = [e for e in P0 if e != E and (e not in P or g(P0[e]) != g(P[e]))]; assert not bad, (y, bad[:5])
                n += 1
            else: assert not os.path.exists(dest)
        print(y, 'ok')
    assert n; print('PASS', n)
finally: shutil.rmtree(T, ignore_errors=True)
