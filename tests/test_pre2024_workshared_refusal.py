"""c5x-opusyears queue 13: Revit 2020-2023 in-place SAVE! of a WORKSHARED model is refused for every op (set_string Comments in the opt-in scope, set_num,
move, delete; research ops enabled, SAVE! switched on, test gate open), with the code 'workshared', the file byte-identical and no new file next to it.
The corpus has no workshared 2020-2023 file (11 local real files and 40 Autodesk samples: all 'Not enabled'), so the BasicFileInfo text of an
Autodesk sample is byte-patched to 'Central' / 'Local' (same length, UTF-16: a REAL byte change parsed by worksharing_state, not a monkeypatch)."""
import os, sys, glob, tempfile, shutil, hashlib
HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'); sys.path.insert(0, HERE)
sys.path[:0] = [os.path.expanduser(p) for p in ('~/rvt-research', '~/rvt-research/write-lab')]
T = tempfile.mkdtemp(prefix='wsr_')
os.environ.update(RVTBALLET_EDIT_BACKEND='rvtedit', RVTBALLET_PRE2024_OPS='1', RVTBALLET_ENABLE_DELETE='1', RVTBALLET_DELETE_YEAR_ANY='1', SAVEGATE_JOURNAL=T + '/j', SAVEGATE_CACHE=T + '/c')
import rvt_params
from rvtballet import save, edit
sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()
g = lambda x: (x.get('params', x) if isinstance(x, dict) else {})
OLD = 'Not enabled'.encode('utf-16le')
GATE = T + '/gate.json'; open(GATE, 'w').write('{"rvt": {"2020": "open", "2021": "open", "2022": "open", "2023": "open"}}')
YEARS = os.environ.get('WS_YEARS', '2020,2021,2022,2023').split(',')


def sample(y):
    fs = sorted(glob.glob(os.path.expanduser('~/rvt-research/corpus/%s/*Construction-DefaultMetric.rte' % y)) + glob.glob(os.path.expanduser('~/rvt-research/corpus/%s/*rst_basic_sample_project.rvt' % y)))
    return fs[0] if fs else None


def test_workshared_refused_every_op():
    for o in list(save.PRE2024_OPS): save.PRE2024_OPS[o] = set(save.PRE2024_OPS[o]) | {'delete', 'move', 'set_num'}
    done = 0
    try:
        for y in YEARS:
            f = sample(y)
            if not f: print(y, 'skip: no sample'); continue
            b = open(f, 'rb').read(); assert b.count(OLD) == 1, (y, b.count(OLD))
            P0 = rvt_params.params(f); E = next(e for e, x in sorted(P0.items()) if g(x).get('Comments') == '')
            N = next(((e, k, v) for e, x in sorted(P0.items()) for k, v in g(x).items() if isinstance(v, float) and v > 0 and k.startswith('Width')), None)
            ops = [{'op': 'set_string', 'eid': E, 'param': 'Comments', 'value': 'ws'}, {'op': 'move', 'eid': E, 'dx': 0.5, 'dy': 0, 'dz': 0}, {'op': 'delete', 'eid': E}]
            if N: ops.append({'op': 'set_num', 'eid': N[0], 'param': N[1], 'value': N[2] + 0.5})
            for v in ('Central', 'Local'):
                d = os.path.join(T, '%s_%s' % (y, v)); os.makedirs(d); src = os.path.join(d, 'm' + os.path.splitext(f)[1])
                open(src, 'wb').write(b.replace(OLD, (v + ' ' * (11 - len(v))).encode('utf-16le')))
                assert save.worksharing_state(open(src, 'rb').read()) == v
                h0 = sha(src); ls0 = sorted(os.listdir(d)); nws = [0]
                for op in ops:
                    ss = save.SaveSessions(save._import().Config(allow_overwrite=True, gate_file=GATE)); why = None; stage = 'add_edit'
                    try:
                        save.add_edit(ss, 'w', src, edit.validate_op(dict(op))); stage = 'save'
                        save.save_overwrite(ss, 'w', src)
                    except Exception as ex: why = ex
                    finally: [x.close() for x in ss.docs.values()]
                    assert why is not None, (y, v, op['op'], 'workshared SAVE! was NOT refused')
                    print(' ', y, v, op['op'], 'refused:', type(why).__name__, str(why)[:90])
                    if stage == 'add_edit': assert type(why).__name__ in ('EditError', 'ValueError'), (y, v, op['op'], type(why).__name__, str(why)[:200])      # op-level refusal before any save: the guard below is op-independent
                    else: assert type(why).__name__ == 'Workshared', (y, v, op['op'], 'SAVE! refused for another reason than workshared', type(why).__name__, str(why)[:200]); nws[0] += 1
                    assert sha(src) == h0, (y, v, op['op'], 'refusal changed the file')
                    assert sorted(x for x in os.listdir(d) if x != '.savegate') == [x for x in ls0 if x != '.savegate'], (y, v, op['op'], 'files left next to the model', os.listdir(d))
                assert nws[0] >= 1, (y, v, 'no op reached the workshared guard'); done += 1
        print('PASS workshared refusal', done, 'file variants')
    finally: shutil.rmtree(T, ignore_errors=True)


if __name__ == '__main__': test_workshared_refused_every_op()
