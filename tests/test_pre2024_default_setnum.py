"""Revit 2021-2023 set_num is ON BY DEFAULT for SAVE AS, scoped to the VM-evidenced parameters only (PRE2024_DEFAULT_NUM_PARAMS: 'Width on side 2', 'Width Factor').
Evidence (c5x-opusyears, judge1 in the native-year Revit, full readback, untouched identical): 3 Autodesk files per year: rst_basic Width Factor (j15),
Construction 'Width on side 2' (j19), Precast CHS 'Width on side 2' (j28); hostile numbers (NaN/inf/huge/negative size) refused at validate/edit time.
Checks with no env: the evidenced edit is saved and reads back exactly with every other element equal; still refused untouched: another numeric parameter,
a negative size, SAVE! (overwrite), a workshared document. Fails without the default-on entry (the evidenced SAVE AS is refused). Autodesk templates only."""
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
    N[0] += 1; h0 = sha(src); ss = save.SaveSessions(save._import().Config(allow_overwrite=True) if how == 'overwrite' else None); mid = 'n%d' % N[0]
    dest = T + '/o%s_%s_%d%s' % (y, how, N[0], os.path.splitext(src)[1])
    try:
        for o in ops: save.add_edit(ss, mid, src, edit.validate_op(o))
        save.save_overwrite(ss, mid, src) if how == 'overwrite' else save.save_as(ss, mid, src, dest); saved = True; why = ''
    except Exception as ex: saved = False; why = type(ex).__name__ + ' ' + str(ex)[:90]
    for d in ss.docs.values(): d.close()
    assert saved == want, (y, how, ops, saved, why)
    print(' ', y, how, ops[0].get('param'), ops[0].get('value'), 'saved' if saved else 'refused: ' + why)
    if not want: assert sha(src) == h0 and not os.path.exists(dest), (y, how, 'refusal left a change')
    return dest


def test_default_setnum():
    n = 0; years = os.environ.get('DN_YEARS', '2021,2022,2023').split(',')
    try:
        for y in years:
            fs = glob.glob(os.path.expanduser('~/rvt-research/corpus/%s/*Construction-DefaultMetric.rte' % y)); assert fs, y
            src = T + '/s%s.rte' % y; shutil.copy(fs[0], src); P0 = rvt_params.params(src)
            v0 = g(P0[407]).get('Width on side 2'); assert isinstance(v0, float) and v0 >= 0, (y, v0)
            ok = [{'op': 'set_num', 'eid': 407, 'param': 'Width on side 2', 'value': v0 + 0.5}]
            dest = run(src, y, ok, 'saveas', True); n += 1
            assert sha(src) == sha(fs[0]), (y, 'source changed')
            P = rvt_params.params(dest); assert abs(g(P[407])['Width on side 2'] - (v0 + 0.5)) < 1e-9, (y, g(P[407]).get('Width on side 2'))
            bad = [e for e in P0 if e != 407 and (e not in P or g(P0[e]) != g(P[e]))]; assert not bad, (y, bad[:5])
            other = next(((e, k, v) for e, d in sorted(P0.items()) for k, v in g(d).items() if e != 407 and isinstance(v, float) and not isinstance(v, bool) and 0 < v < 1e3 and k not in save.PRE2024_DEFAULT_NUM_PARAMS), None)
            if other: run(src, y, [{'op': 'set_num', 'eid': other[0], 'param': other[1], 'value': other[2] + 0.5}], 'saveas', False)      # not evidenced
            try: run(src, y, [{'op': 'set_num', 'eid': 407, 'param': 'Width on side 2', 'value': -5.0}], 'saveas', False)      # negative size
            except edit.EditError as e: print('  negative refused at validate:', str(e)[:60])
            run(src, y, ok, 'overwrite', False)
            _ws = save.worksharing_state; save.worksharing_state = lambda b: 'Central'
            try: run(src, y, ok, 'saveas', False)
            finally: save.worksharing_state = _ws
            print(y, 'ok')
        assert n == len(years); print('PASS', n)
    finally: shutil.rmtree(T, ignore_errors=True)


if __name__ == '__main__': test_default_setnum()
