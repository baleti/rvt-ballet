"""c5x-opusyears queue 16: after a save returns, the viewer process gives the save's freed heap back to the OS. Measured on the Autodesk 2022 Construction
template (4 MB): RSS 0.55 GB after SAVE AS without trimming, 0.21 GB after malloc_trim (nothing was still referenced: gc.collect alone freed nothing).
Fails without the trim in save._release_frozen (measured in this test: 0.67 GB without, 0.38 GB with; bound 0.5 GB). Linux only."""
import os, sys, glob, tempfile, shutil, subprocess
HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
CHILD = r'''
import os, sys
sys.path.insert(0, %(here)r); sys.path[:0] = [os.path.expanduser(p) for p in ('~/rvt-research', '~/rvt-research/write-lab')]
import rvt_params
from rvtballet import save, edit
f, out = sys.argv[1], sys.argv[2]
g = lambda x: (x.get('params', x) if isinstance(x, dict) else {})
E = next(e for e, x in sorted(rvt_params.params(f).items()) if g(x).get('Comments') == '')
ss = save.SaveSessions(); save.add_edit(ss, 'm', f, edit.validate_op({'op': 'set_string', 'eid': E, 'param': 'Comments', 'value': 'heap'}))
save.save_as(ss, 'm', f, out)
print('RSS_GB %%.3f' %% (int(open('/proc/self/statm').read().split()[1]) * 4096 / 2 ** 30))
'''


def test_heap_returned_after_save():
    if not sys.platform.startswith('linux'): return
    fs = glob.glob(os.path.expanduser('~/rvt-research/corpus/2022/*Construction-DefaultMetric.rte'))
    if not fs: print('skip'); return
    T = tempfile.mkdtemp(prefix='heap_')
    try:
        env = dict(os.environ, RVTBALLET_EDIT_BACKEND='rvtedit', RVTBALLET_PRE2024_OPS='1', SAVEGATE_JOURNAL=T + '/j', SAVEGATE_CACHE=T + '/c')
        r = subprocess.run([sys.executable, '-c', CHILD % {'here': HERE}, fs[0], T + '/out.rte'], env=env, capture_output=True, text=True, timeout=1800)
        line = [l for l in r.stdout.splitlines() if l.startswith('RSS_GB')]; assert line, r.stderr[-600:]
        gb = float(line[-1].split()[1]); print('parent RSS after SAVE AS: %.2f GB' % gb)
        assert gb < 0.5, 'the save left %.2f GB in the viewer process (freed heap not returned)' % gb
    finally: shutil.rmtree(T, ignore_errors=True)


if __name__ == '__main__': test_heap_returned_after_save()
