"""c4x-rvtwrite2 item 145: on Revit 2024-2026 an edit whose record grows past the partition member limit makes the writer ADD a member (2025 Facades, 4096-char
Comments: member count 116 -> 117, refused only by the gate's raw verify_failed text). It is now refused up front with a plain LayoutChanged message, file untouched;
a value that fits keeps saving. Autodesk Construction template of year RC_YEAR (default 2024); skips when that template has no member-count change for the long value."""
import os, sys, glob, tempfile, shutil, hashlib
HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'); sys.path.insert(0, HERE)
sys.path[:0] = [os.path.expanduser(p) for p in ('~/rvt-research', '~/rvt-research/write-lab')]
Y = os.environ.get('RC_YEAR', '2024'); T = tempfile.mkdtemp(prefix='ma_')
os.environ.update(RVTBALLET_EDIT_BACKEND='rvtedit', SAVEGATE_JOURNAL=T + '/j', SAVEGATE_CACHE=T + '/c')
os.environ.pop('RVTBALLET_PRE2024_RECUT', None)
import rvt_params
from rvtballet import save, edit
sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()
g = lambda x: (x.get('params', x) if isinstance(x, dict) else {})


def test_member_add_refused_short_saves():
    fs = glob.glob(os.path.expanduser('~/rvt-research/corpus/%s/*Construction-DefaultMetric.rte' % Y))
    if not fs: print('skip: no sample'); return
    try:
        src = T + '/s.rte'; shutil.copy(fs[0], src); h0 = sha(src)
        E = next(e for e, x in sorted(rvt_params.params(src).items()) if g(x).get('Comments') == '')
        long = ''.join('Long comment %04d. ' % i for i in range(211))[:4000]
        for val, want in (('c' * 64, True), (long, False)):
            out = T + '/o%d.rte' % len(val); ss = save.SaveSessions()
            try: save.add_edit(ss, 'm', src, edit.validate_op({'op': 'set_string', 'eid': E, 'param': 'Comments', 'value': val})); save.save_as(ss, 'm', src, out); got = 'saved'
            except Exception as e: got = '%s %s' % (type(e).__name__, str(e)[:160])
            finally: [x.close() for x in ss.docs.values()]
            print(Y, len(val), 'chars:', got); assert sha(src) == h0
            if want: assert got == 'saved', got
            elif got == 'saved': print('skip: this template does not add a member for the long value'); return
            else: assert got.startswith('LayoutChanged') and 'add a member' in got and not os.path.exists(out), got
        print('PASS member-add refusal', Y)
    finally: shutil.rmtree(T, ignore_errors=True)


def test_member_add_message_stubbed():
    # reproducer-free check of the branch (the real repro is a 52.7 MB 2025 Facades file): a member-count change on 2024-2026 raises LayoutChanged, no change passes through
    class D: version = '2025'; buf = b''
    old = (save._pending_core, save.member_recuts, save._member_count_changed)
    try:
        save._pending_core = lambda *a, **k: (b'out', {})
        save.member_recuts = lambda a, b: [('Partitions/13', [116])]
        save._member_count_changed = lambda a, b, s: True
        try: save._pending(None, 'm', D, None, {}); raise AssertionError('not refused')
        except save.LayoutChanged as e: assert 'add a member to Partitions/13' in str(e), e
        save._member_count_changed = lambda a, b, s: False
        assert save._pending(None, 'm', D, None, {})[0] == b'out'
        D.version = '2022'; save.member_recuts = lambda a, b: []
        assert save._pending(None, 'm', D, None, {})[0] == b'out'
    finally: save._pending_core, save.member_recuts, save._member_count_changed = old
    print('PASS stubbed member-add message')


if __name__ == '__main__': test_member_add_message_stubbed(); test_member_add_refused_short_saves()
