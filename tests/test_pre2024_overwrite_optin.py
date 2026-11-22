"""Revit 2020-2023 SAVE! (overwrite) is allowed ONLY when the user switched SAVE! on (Config.allow_overwrite) and only in the SAVE AS default scope
(Comments set_string, .rvt/.rte, non-workshared): PRE2024_DEFAULT_OVERWRITE. Evidence: product in-place SAVE! VM-green on 3 Autodesk files per year (judge1),
kill -9 / disk-full / backup+restore offline PASS per year. Checks (no research env; savegate gate opened by a test gate file): Comments in place with SAVE! on -> written, reads back, every other
element equal, a backup of the original exists; refused and byte-untouched: SAVE! off, a number param in place, another text param, a workshared document, and a CLOSED savegate oracle gate (no gate file).
Fails without PRE2024_DEFAULT_OVERWRITE (the opted-in Comments SAVE! is refused). Autodesk templates only."""
import os, sys, glob, tempfile, shutil, hashlib
os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'; os.environ.pop('RVTBALLET_PRE2024_OPS', None); os.environ.pop('RVTBALLET_ALLOW_OVERWRITE', None); T = tempfile.mkdtemp()
os.environ['SAVEGATE_JOURNAL'] = T + '/j'; os.environ['SAVEGATE_CACHE'] = T + '/c'
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
sys.path[:0] = [os.path.expanduser(p) for p in ('~/rvt-research', '~/rvt-research/write-lab')]
import rvt_params
from rvtballet import save, edit
g = lambda x: (x.get('params', x) if isinstance(x, dict) else {})
sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()
N = [0]


GATE = T + '/gate.json'; open(GATE, 'w').write('{"rvt": {"2020": "open", "2021": "open", "2022": "open", "2023": "open"}}')      # test gate: savegate's oracle gate stays the authority (closed by default; see the gate-closed case)


def run(src, y, ops, on, want, gate=GATE):
    N[0] += 1; h0 = sha(src); ss = save.SaveSessions(save._import().Config(allow_overwrite=on, gate_file=gate)); mid = 'w%d' % N[0]
    try:
        for o in ops: save.add_edit(ss, mid, src, edit.validate_op(o))
        save.save_overwrite(ss, mid, src); saved = True; why = ''
    except Exception as ex: saved = False; why = type(ex).__name__ + ' ' + str(ex)[:90]
    for d in ss.docs.values(): d.close()
    print(' ', y, 'SAVE! on' if on else 'SAVE! off', ops[0]['op'], ops[0].get('param'), 'saved' if saved else 'refused: ' + why)
    assert saved == want, (y, on, ops, saved, why)
    if not want: assert sha(src) == h0, (y, 'refusal changed the file')
    return h0


def test_overwrite_optin():
    n = 0; years = os.environ.get('OW_YEARS', '2021,2022,2023').split(',')
    try:
        for y in years:
            fs = glob.glob(os.path.expanduser('~/rvt-research/corpus/%s/*Construction-DefaultMetric.rte' % y)); assert fs, y
            d = T + '/%s' % y; os.makedirs(d); src = d + '/s.rte'; shutil.copy(fs[0], src); P0 = rvt_params.params(src)
            E = next(e for e, x in sorted(P0.items()) if g(x).get('Comments') == '')
            st = [{'op': 'set_string', 'eid': E, 'param': 'Comments', 'value': 'in place opt-in'}]
            run(src, y, st, False, False)
            run(src, y, [{'op': 'set_num', 'eid': 407, 'param': 'Width on side 2', 'value': g(P0[407])['Width on side 2'] + 0.5}], True, False)
            if 'Manufacturer' in g(P0[E]): run(src, y, [{'op': 'set_string', 'eid': E, 'param': 'Manufacturer', 'value': 'x'}], True, False)
            _ws = save.worksharing_state; save.worksharing_state = lambda b: 'Central'
            try: run(src, y, st, True, False)
            finally: save.worksharing_state = _ws
            run(src, y, st, True, False, gate=T + '/no-gate.json')      # savegate oracle gate closed (the default on a machine without a gate file): still refused, untouched
            h0 = run(src, y, st, True, True)
            assert sha(src) != h0, (y, 'SAVE! reported success but the file is unchanged')
            P = rvt_params.params(src); assert g(P[E]).get('Comments') == 'in place opt-in', (y, g(P[E]).get('Comments'))
            bad = [e for e in P0 if e != E and (e not in P or g(P0[e]) != g(P[e]))]; assert not bad, (y, bad[:5])
            bk = [os.path.join(r, f) for r, _, fs_ in os.walk(T) for f in fs_ if f != 's.rte' and os.path.getsize(os.path.join(r, f)) > 100000 and sha(os.path.join(r, f)) == h0]
            assert bk, (y, 'no byte-exact backup of the original found'); n += 1; print(y, 'ok, backup', len(bk))
        assert n == len(years); print('PASS', n)
    finally: shutil.rmtree(T, ignore_errors=True)


if __name__ == '__main__': test_overwrite_optin()
