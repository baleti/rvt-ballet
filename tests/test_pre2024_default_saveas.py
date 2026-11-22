"""Revit 2022/2023 set_string is ON BY DEFAULT for SAVE AS only (PRE2024_DEFAULT_SAVEAS, no RVTBALLET_PRE2024_OPS): Comments edit on the Autodesk Construction template is saved,
read back exactly, every other element's parameters equal. Still refused with the env off: SAVE! (overwrite, even with allow_overwrite), delete, a raw-field set_string (type name), and set_string on 2021
(fewer than 3 VM-green files). Source sha unchanged and no output left on every refusal. Fails without the default table (2022/2023 SAVE AS refused by the year gate)."""
import os, sys, glob, tempfile, shutil, hashlib
os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'; os.environ.pop('RVTBALLET_PRE2024_OPS', None); T = tempfile.mkdtemp()
os.environ['SAVEGATE_JOURNAL'] = T + '/j'; os.environ['SAVEGATE_CACHE'] = T + '/c'
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
sys.path[:0] = [os.path.expanduser(p) for p in ('~/rvt-research', '~/rvt-research/write-lab')]
import rvt_params
from rvtballet import save, edit
g = lambda x: (x.get('params', x) if isinstance(x, dict) else {})
sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()
N = [0]

def run(src, y, ops, how, want):
    N[0] += 1; h0 = sha(src); ss = save.SaveSessions(save._import().Config(allow_overwrite=True) if how == 'overwrite' else None); mid = 'm%d' % N[0]
    dest = T + '/o%s_%s_%s_%d.rte' % (y, how, ops[0]['op'], N[0])      # unique per attempt: a refusal must never be caused by an existing output
    try:
        for o in ops: save.add_edit(ss, mid, src, edit.validate_op(o))
        save.save_overwrite(ss, mid, src) if how == 'overwrite' else save.save_as(ss, mid, src, dest); saved = True; why = ''
    except Exception as ex: saved = False; why = type(ex).__name__ + ' ' + str(ex)[:80]
    for d in ss.docs.values(): d.close()
    assert saved == want, (y, how, ops[0]['op'], saved, why)
    print(' ', y, how, ops[0]['op'], ops[0].get('field', ops[0].get('param', '')), 'saved' if saved else 'refused: ' + why)      # the refusal reason is printed so a wrong-reason refusal is visible
    if not want: assert sha(src) == h0 and not os.path.exists(dest), (y, how, 'refusal left a change')
    return dest

def test_default_saveas():
    n = 0
    try:
        for y in ('2021', '2022', '2023'):
            fs = glob.glob(os.path.expanduser('~/rvt-research/corpus/%s/*Construction-DefaultMetric.rte' % y)); assert fs, y
            src = T + '/s%s.rte' % y; shutil.copy(fs[0], src); P0 = rvt_params.params(src)
            E = next(e for e, d in P0.items() if g(d).get('Comments') == '')
            st = [{'op': 'set_string', 'eid': E, 'param': 'Comments', 'value': 'default on'}]
            on = y in save.PRE2024_DEFAULT_SAVEAS
            dest = run(src, y, st, 'saveas', on)
            if on:
                assert sha(src) == sha(fs[0]), (y, 'source changed')
                P = rvt_params.params(dest); assert g(P[E]).get('Comments') == 'default on', (y, g(P[E]).get('Comments'))
                bad = [e for e in P0 if e != E and (e not in P or g(P0[e]) != g(P[e]))]; assert not bad, (y, bad[:5]); n += 1
                run(src, y, st, 'overwrite', False); run(src, y, [{'op': 'delete', 'eid': E}], 'saveas', False)
                run(src, y, [{'op': 'set_string', 'eid': E, 'field': 'SymbolInfo.m_name', 'value': 'raw'}], 'saveas', False)      # raw field write: not the evidenced form
            print(y, 'ok', 'saved' if on else 'refused')
        assert n == 2, n; print('PASS', n)
    finally: shutil.rmtree(T, ignore_errors=True)

if __name__ == '__main__': test_default_saveas()
