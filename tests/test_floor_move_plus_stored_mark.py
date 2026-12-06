"""c7x-opusmoves queue 192: floor move + Mark on the SAME floor in one save, where the floor ALREADY has a stored Mark (Revit set it:
twin c7flmk24 = Revit setpv Mark on the c2fl24 floor). Each op order must be
  - refused cleanly: no output, input bytes unchanged, or
  - exact: vs the move-only output only the floor's record differs and the new Mark reads back, AND vs the Mark-only output exactly
    the elements the move-only save changed differ (the move is not lost when the record is written twice).
Accepted outputs are kept under Q192_KEEP (if set) for the Revit VM judge. Product CLI path (savegate SAVE AS).
Base kept local (Revit-made); skips when absent. RVT_TEST_TIMEOUT=7200."""
import os, sys, hashlib, subprocess, tempfile, shutil
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
sys.path.insert(0, R)
B = os.path.expanduser(os.environ.get('Q192_BASE', '~/c2x-diff/c7flmk24/after.rte'))
FL = os.environ.get('Q192_FLOOR', '301555')
KEEP = os.environ.get('Q192_KEEP')
if not os.path.isfile(B): print('skip'); sys.exit(0)
MARK = 'q192b'
env = dict(os.environ, RVT_CORE_NOCACHE='1', RVTPLAT_MEM_GB=os.environ.get('RVTPLAT_MEM_GB', '3.2'))
for k in ('RVTBALLET_MOVE_ANY', 'RVTBALLET_EDIT_BACKEND'): env.pop(k, None)
sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()
h0 = sha(B); outs = []


def edit(args):
    o = tempfile.mktemp(suffix=os.path.splitext(B)[1], prefix='flmk-'); outs.append(o)
    r = subprocess.run([sys.executable, '-c', 'from rvtballet.cli import main; main()', 'edit', B] + args + ['-o', o], cwd=R, env=env,
                       capture_output=True, text=True, stdin=subprocess.DEVNULL)
    assert sha(B) == h0, (args, 'INPUT CHANGED')
    log = r.stdout + r.stderr
    assert 'too_big' not in log and 'MemoryError' not in log, ('INCONCLUSIVE: memory refusal, raise RVTPLAT_MEM_GB', args, log[-300:])
    return (o if os.path.isfile(o) else None), log


def dk(a, b): return sorted(k for k in set(a) | set(b) if a.get(k) != b.get(k))


def dk_el(a, b, allowed_streams):
    """element-level difference; a raw stream hash may differ only for streams the move itself changed (the partition that holds
    the edited record: writing the record again re-deflates its container). Any other stream or meta key differing is returned."""
    return [k for k in dk(a, b) if not (k.startswith('stream:Partitions/') and k in allowed_streams)]


try:
    from rvtballet import save
    A = save._cached_adapter()
    snap = lambda p: A().snapshot(open(p, 'rb').read())
    mv, mk = ['--move', FL, '1', '0', '0'], ['--set-string', FL, 'Mark', MARK]
    om, logm = edit(mv); assert om, ('control: floor move refused', logm[-300:])
    ok, logk = edit(mk); assert ok, ('control: Mark not written although stored', logk[-300:])
    s0, sm, sk = snap(B), snap(om), snap(ok)
    moved = dk(s0, sm)
    ck = [k for k in sm if k.startswith('el:') and k.split(':')[1].split('/')[0].split('#')[0] == FL]
    assert len(ck) == 1 and ck[0] in moved, ('floor key', ck, moved[:5])
    for n, args in (('mvmk', mv + mk), ('mkmv', mk + mv)):
        o, log = edit(args)
        if o is None:
            assert 'refused' in log or 'Refused' in log, (args, 'no output and no refusal text', log[-300:]); print('refused cleanly:', ' '.join(args)); continue
        s = snap(o)
        assert dk_el(sm, s, moved) == ck, ('ESCAPE: move+Mark differs from move-only beyond the floor', args, dk_el(sm, s, moved)[:10])
        assert save._read_params(open(o, 'rb').read())[int(FL)]['params'].get('Mark') == MARK, ('ESCAPE: Mark does not read back', args)
        assert dk_el(sk, s, moved) == dk_el(s0, sm, moved), ('ESCAPE: move lost or widened vs Mark-only', args, dk_el(sk, s, moved)[:10], moved[:10])
        if KEEP: os.makedirs(KEEP, exist_ok=True); shutil.copy(o, os.path.join(KEEP, 'q192_%s.rte' % n))
        print('exact:', ' '.join(args))
    print('pass')
finally:
    for o in outs:
        if os.path.isfile(o): os.unlink(o)
