"""A save that does not fit in memory must end as a clean refusal (TooBig, nothing written), never with the VIEWER process killed by the OOM killer.
Evidence (c5x-opusyears 2026-11-22, local real 2021-2023 projects, 36 MB, ~23k rows): under a 14G cgroup the default Comments SAVE AS was OOM-KILLED in the
parent: the parent holds 6-8 GB after framegen/extract, the snapshot worker was capped at (limit - parent RSS) with no margin, and the kernel kills the
LARGEST task of the cgroup (the parent), not the growing worker. Reproducer on an Autodesk sample: rst_basic 2023 default Comments SAVE AS inside a
systemd scope with MemoryMax=3G and no swap. Pass = the child process exits normally (saved, or refused with TooBig) and the source is unchanged;
fail = killed (-9 / 137). Linux with systemd --user only (skipped elsewhere)."""
import os, sys, glob, subprocess, hashlib, shutil, tempfile, json
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
_G = glob.glob(os.path.expanduser('~/rvt-research/corpus/2023/*rst_basic_sample_project.rvt'))

DRIVER = r'''
import os, sys, json
src, dest, eid = sys.argv[1], sys.argv[2], int(sys.argv[3])
os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'; os.environ.pop('RVTBALLET_PRE2024_OPS', None)
sys.path.insert(0, sys.argv[4])
from rvtballet import save, edit
ss = save.SaveSessions()
try:
    save.add_edit(ss, 'm', src, edit.validate_op({'op': 'set_string', 'eid': eid, 'param': 'Comments', 'value': 'oom probe'})); save.save_as(ss, 'm', src, dest); print('RESULT saved')
except save.TooBig as e: print('RESULT TooBig', str(e)[:120])
except Exception as e: print('RESULT other', type(e).__name__, str(e)[:160])
'''


def test_oom_parent_safe(mem='3G'):
    if not _G or not shutil.which('systemd-run'): print('skip'); return
    T = tempfile.mkdtemp(); src = T + '/s.rvt'; shutil.copy(_G[0], src); h0 = hashlib.sha256(open(src, 'rb').read()).hexdigest(); dest = T + '/o.rvt'
    try:
        drv = T + '/drv.py'; open(drv, 'w').write(DRIVER)
        env = dict(os.environ, SAVEGATE_JOURNAL=T + '/j', SAVEGATE_CACHE=T + '/c', RVTBALLET_SNAPSHOT_CACHE='0')
        r = subprocess.run(['systemd-run', '--user', '--scope', '-q', '-p', 'MemoryMax=' + mem, '-p', 'MemorySwapMax=0', sys.executable, drv, src, dest, os.environ.get('OOM_EID', '23'), ROOT], capture_output=True, text=True, env=env, timeout=3600)
        res = [l for l in r.stdout.splitlines() if l.startswith('RESULT')]
        print('rc', r.returncode, res, (r.stderr.strip().splitlines() or [''])[-1][:160])
        assert hashlib.sha256(open(src, 'rb').read()).hexdigest() == h0, 'source changed'
        assert r.returncode == 0 and res, 'save process was killed (rc %s): the OOM killer hit the viewer instead of a clean refusal' % r.returncode
        if 'TooBig' in res[0]: assert not os.path.exists(dest), 'TooBig left an output'
    finally: shutil.rmtree(T, ignore_errors=True)


def test_membership_worker_capped():
    """the group/design-option membership worker obeys the same headroom cap: with 1.2 GB forced free it must fail as RuntimeError (callers: warning on SAVE AS, refusal in place), not run uncapped"""
    sys.path.insert(0, ROOT); sys.path[:0] = [os.path.expanduser(p) for p in ('~/rvt-research', '~/rvt-research/write-lab')]
    from rvtballet import save
    f = glob.glob(os.path.expanduser('~/rvt-research/corpus/2023/*Construction-DefaultMetric.rte'))
    if not f: print('skip'); return
    _h = save._headroom_bytes; save._headroom_bytes = lambda: int(1.2 * 2 ** 30)
    try: save.membership(open(f[0], 'rb').read(), {407, 2607})
    except RuntimeError as e: print('membership refused under the cap:', str(e)[:100])
    else: raise AssertionError('membership worker ran uncapped with 1.2 GB free')
    finally: save._headroom_bytes = _h


def test_membership_small_file_tight_headroom_ok():
    """c5x-opusyears 2026-11-22: with 2.0 GB free the membership worker of a 5 MB template (real peak RSS ~0.64 GB) was capped at 1.0 GB of ADDRESS SPACE and
    failed falsely (the native reader reserves ~1.5 GB virtual), so in-place saves were refused as GroupOrOption under memory pressure. It must succeed now."""
    sys.path.insert(0, ROOT); sys.path[:0] = [os.path.expanduser(p) for p in ('~/rvt-research', '~/rvt-research/write-lab')]
    from rvtballet import save
    f = glob.glob(os.path.expanduser('~/rvt-research/corpus/2023/*Construction-DefaultMetric.rte'))
    if not f: print('skip'); return
    _h = save._headroom_bytes; save._headroom_bytes = lambda: int(2.0 * 2 ** 30)
    try: save.membership(open(f[0], 'rb').read(), {24}); print('membership ok with 2.0 GB free')
    finally: save._headroom_bytes = _h


if __name__ == '__main__':
    if sys.argv[1:2] == ['membership']: test_membership_worker_capped()
    elif sys.argv[1:2] == ['membership_small']: test_membership_small_file_tight_headroom_ok()
    else: test_oom_parent_safe(*sys.argv[1:2])
