"""# RVT_TEST_TIMEOUT=3600. c7x-opusmoves queue 156: roof + hosted panel co-move (default ON 2024-2026) combined in ONE save with a
parameter edit (Mark) of the co-moved panel, both op orders. Each must be either
  - refused cleanly: no output, input bytes unchanged, or
  - exact: compared with the co-move-only output, the ONLY element whose verification dump differs is the panel, and its Mark reads back.
A save that rewrites the panel twice could lose the move (Mark written over the original record) or the Mark: that is an ESCAPE.
Product CLI path (savegate SAVE AS). Base: a Revit-made glazing roof on an Autodesk 2024 template (local twin c2rfy24, kept local); skips when absent."""
import os, sys, hashlib, subprocess, tempfile
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
sys.path.insert(0, R)
B = os.path.expanduser('~/c2x-diff/c2rfy24/after.rte')
ROOF, PANEL, MARK = '743455', '743470', 'q156mk'
if not os.path.isfile(B): print('skip'); sys.exit(0)
env = dict(os.environ, RVT_CORE_NOCACHE='1', RVTPLAT_MEM_GB=os.environ.get('RVTPLAT_MEM_GB', '3.6'))
for k in ('RVTBALLET_ROOF_COMOVE', 'RVTBALLET_MOVE_ANY'): env.pop(k, None)
sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()
h0 = sha(B); outs = []


def edit(args):
    o = tempfile.mktemp(suffix='.rte', prefix='rfmark-'); outs.append(o)
    r = subprocess.run([sys.executable, '-c', 'from rvtballet.cli import main; main()', 'edit', B] + args + ['-o', o], cwd=R,
                       env=env, capture_output=True, text=True, stdin=subprocess.DEVNULL)
    assert sha(B) == h0, (args, 'INPUT CHANGED')
    return (o if os.path.isfile(o) else None), (r.stdout + r.stderr)


try:
    from rvtballet import save
    A = save._cached_adapter()
    om, logm = edit(['--move', ROOF, '1', '0', '0'])
    assert om, ('control: default roof co-move not written', logm[-300:])
    sm = A().snapshot(open(om, 'rb').read())
    s0 = A().snapshot(open(B, 'rb').read()); allowed = {k for k in set(s0) | set(sm) if k.startswith('stream:Partitions/') and s0.get(k) != sm.get(k)}      # raw hash of a partition the co-move already rewrote: writing the panel record there again re-deflates it
    pk = [k for k in sm if k.startswith('el:') and k.split(':')[1].split('/')[0].split('#')[0] == PANEL]
    assert len(pk) == 1, ('panel key not found in snapshot', pk)
    for args in ((['--move', ROOF, '1', '0', '0', '--set-string', PANEL, 'Mark', MARK]), (['--set-string', PANEL, 'Mark', MARK, '--move', ROOF, '1', '0', '0'])):
        o, log = edit(args)
        if o is None:
            assert 'refused' in log or 'Refused' in log, (args, 'no output and no refusal text', log[-300:]); assert 'too_big' not in log and 'memory' not in log.lower(), ('INCONCLUSIVE: refused for memory, raise RVTPLAT_MEM_GB', args, log[-300:]); print('refused cleanly:', ' '.join(args), '|', [l for l in log.splitlines() if 'refused' in l.lower()][-1][:200]); continue
        s = A().snapshot(open(o, 'rb').read())
        diff = sorted(k for k in set(sm) | set(s) if sm.get(k) != s.get(k) and k not in allowed)
        assert diff == pk, ('ESCAPE: multi-op output differs from co-move-only output beyond the panel', args, diff[:10])
        assert save._read_params(open(o, 'rb').read())[int(PANEL)]['params'].get('Mark') == MARK, ('ESCAPE: Mark does not read back', args)
        print('exact:', ' '.join(args))
finally:
    for o in outs:
        if os.path.isfile(o): os.unlink(o)
print('pass')
