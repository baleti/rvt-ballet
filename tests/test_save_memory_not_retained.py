"""A long-lived viewer must not keep memory from one save to the next.
Evidence (c5x-opusyears 2026-11-22): 10 default Comments SAVE AS of the Autodesk Construction 2022 template in ONE process grew RSS 0.72 -> 2.71 GB
(~0.22 GB per save, no plateau; malloc_trim did not reclaim it; Python object count stable). Cause: gc.freeze() calls during the save (rvt_fast extract,
fastquery Engine before its worker fork) move each save's objects, cyclic garbage included, into the permanent generation, which the collector never scans.
With both freezes disabled RSS stays flat (0.65-0.66 GB over 5 saves). Fix: the save entry points unfreeze + collect when they return.
Checks: after each of 4 saves gc.get_freeze_count() == 0, and RSS growth from save 1 to save 4 stays under 0.3 GB. Fails without the fix (frozen count ~200k per save,
growth ~0.65 GB). Autodesk template only, ~1 GB."""
import os, sys, glob, tempfile, shutil, gc
os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'; os.environ.pop('RVTBALLET_PRE2024_OPS', None); os.environ.pop('RVT_CORE_NOFREEZE', None); os.environ.pop('RVT_Q_GCFREEZE', None)
T = tempfile.mkdtemp(); os.environ.update(SAVEGATE_JOURNAL=T + '/j', SAVEGATE_CACHE=T + '/c')
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
sys.path[:0] = [os.path.expanduser(p) for p in ('~/rvt-research', '~/rvt-research/write-lab')]
from rvtballet import save, edit
from rvtballet._vendor.rvtplat import mem


def test_memory_not_retained():
    f = glob.glob(os.path.expanduser('~/rvt-research/corpus/2022/*Construction-DefaultMetric.rte'))
    if not f: print('skip'); return
    rss = []
    try:
        for i in range(4):
            src = T + '/s%d.rte' % i; shutil.copy(f[0], src); ss = save.SaveSessions()
            save.add_edit(ss, 'm%d' % i, src, edit.validate_op({'op': 'set_string', 'eid': 24, 'param': 'Comments', 'value': 'r%d' % i})); save.save_as(ss, 'm%d' % i, src, T + '/o%d.rte' % i)
            for d in ss.docs.values(): d.close()
            del ss; rss.append(mem.rss_bytes()); fz = gc.get_freeze_count()
            print('save', i, 'RSS %.2f GB frozen %d' % (rss[-1] / 2 ** 30, fz), flush=True)
            assert fz == 0, 'save %d left %d objects in the permanent gc generation' % (i, fz)
        grow = (rss[-1] - rss[0]) / 2 ** 30; print('growth save 1 -> 4: %.2f GB' % grow)
        assert grow < 0.3, 'memory retained across saves: +%.2f GB' % grow
        print('PASS')
    finally: shutil.rmtree(T, ignore_errors=True)


if __name__ == '__main__': test_memory_not_retained()
