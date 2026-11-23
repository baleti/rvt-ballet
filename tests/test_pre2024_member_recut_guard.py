"""c5x-opusyears: Revit 2020-2023 edits that make a record grow past the partition member limit (the writer re-cuts the following members) are refused
until Revit 2020-2023 accepts re-cut members (VM proof pending): a 4000-char Comments on the Autodesk 2022 Construction template re-cut members 24/25
and passed the gate; 2023 re-cut 16 members and passed. Shorter values that fit their member keep saving. Fails without the guard (long value saves).
RC_YEAR (default 2022)."""
import os, sys, glob, tempfile, shutil, hashlib
HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'); sys.path.insert(0, HERE)
sys.path[:0] = [os.path.expanduser(p) for p in ('~/rvt-research', '~/rvt-research/write-lab')]
Y = os.environ.get('RC_YEAR', '2022'); T = tempfile.mkdtemp(prefix='rc_')
os.environ.update(RVTBALLET_EDIT_BACKEND='rvtedit', SAVEGATE_JOURNAL=T + '/j', SAVEGATE_CACHE=T + '/c')
for k in ('RVTBALLET_PRE2024_OPS', 'RVTBALLET_ALLOW_OVERWRITE', 'RVTBALLET_PRE2024_RECUT'): os.environ.pop(k, None)
import rvt_params
from rvtballet import save, edit
sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()
g = lambda x: (x.get('params', x) if isinstance(x, dict) else {})


def test_recut_refused_short_saves():
    fs = glob.glob(os.path.expanduser('~/rvt-research/corpus/%s/*Construction-DefaultMetric.rte' % Y))
    if not fs: print('skip'); return
    try:
        src = T + '/s.rte'; shutil.copy(fs[0], src); h0 = sha(src)
        E = next(e for e, x in sorted(rvt_params.params(src).items()) if g(x).get('Comments') == '')
        long = ''.join('Long comment %04d. ' % i for i in range(211))[:4000]
        for val, want in ((long, False), ('c' * 1024, True)):
            out = T + '/o%d.rte' % len(val); ss = save.SaveSessions()
            try: save.add_edit(ss, 'm', src, edit.validate_op({'op': 'set_string', 'eid': E, 'param': 'Comments', 'value': val})); save.save_as(ss, 'm', src, out); got = 'saved'
            except Exception as e: got = '%s %s' % (type(e).__name__, str(e)[:120])
            finally: [x.close() for x in ss.docs.values()]
            print(Y, len(val), 'chars:', got)
            assert sha(src) == h0
            if want: assert got == 'saved' and g(rvt_params.params(out).get(E)).get('Comments') == val, got
            else: assert got.startswith('LayoutChanged') and not os.path.exists(out), got
        print('PASS recut guard', Y)
    finally: shutil.rmtree(T, ignore_errors=True)


if __name__ == '__main__': test_recut_refused_short_saves()
