"""A save must not leave rvt-core decode caches behind.
Evidence (c5x-opusyears 2026-11-22): every save decodes TEMP copies (worker inputs, outputs) and rvt_fast wrote a .rvtc cache file for each, keyed by
path+size+mtime+inode (never reused) and never pruned: 2 default Comments SAVE AS of the 5 MB Autodesk Construction 2022 template left 12 files / 109 MB;
a research HOME on remote-host had accumulated 79 GB (1485 files) and filled the disk. Fix: the save entry points run with the rvt-core cache off.
Check: a fresh RVT_CORE_CACHE dir holds no .rvtc file after 2 saves. Fails without (12 files)."""
import os, sys, glob, tempfile, shutil
T = tempfile.mkdtemp(); C = T + '/rvtcore'; os.makedirs(C)
os.environ.update(RVTBALLET_EDIT_BACKEND='rvtedit', SAVEGATE_JOURNAL=T + '/j', SAVEGATE_CACHE=T + '/c', RVT_CORE_CACHE=C)
for k in ('RVTBALLET_PRE2024_OPS', 'RVT_NOCACHE', 'RVT_CORE_NOCACHE'): os.environ.pop(k, None)
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
sys.path[:0] = [os.path.expanduser(p) for p in ('~/rvt-research', '~/rvt-research/write-lab')]
from rvtballet import save, edit


def test_no_cache_litter():
    f = glob.glob(os.path.expanduser('~/rvt-research/corpus/2022/*Construction-DefaultMetric.rte'))
    if not f: print('skip'); return
    try:
        for i in range(2):
            src = T + '/s%d.rte' % i; shutil.copy(f[0], src); ss = save.SaveSessions()
            save.add_edit(ss, 'm%d' % i, src, edit.validate_op({'op': 'set_string', 'eid': 24, 'param': 'Comments', 'value': 'c%d' % i})); save.save_as(ss, 'm%d' % i, src, T + '/o%d.rte' % i)
            for d in ss.docs.values(): d.close()
        left = [x for x in os.listdir(C) if x.endswith('.rvtc')]
        print('rvtc files left:', len(left)); assert not left, '%d decode-cache files left by 2 saves' % len(left)
        assert 'RVT_CORE_NOCACHE' not in os.environ, 'the save leaked its cache switch into the process environment'
        print('PASS')
    finally: shutil.rmtree(T, ignore_errors=True)


if __name__ == '__main__': test_no_cache_litter()
