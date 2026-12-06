"""c7x-opusmoves queue 189: move a floor and delete one of the elements Revit created WITH it (its sketch, sketch plane, boundary
lines) in ONE save. Deleting a boundary line or the sketch breaks the floor's definition, so the whole save must be refused: no
output written, input bytes unchanged. An accepted output is treated as an ESCAPE until the Revit VM judges it.
Also the reverse order (delete first, then move) and the floor delete + boundary line move pair.
Product CLI path (savegate SAVE AS). Base: a Revit-made floor on an Autodesk 2024 template (local twin c2fl24, kept local; the 8 ids
are the ones that Revit's floor creation added); skips when absent. RVT_TEST_TIMEOUT=7200."""
import os, sys, hashlib, subprocess, tempfile
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
B = os.path.expanduser(os.environ.get('Q189_BASE', '~/c2x-diff/c2fl24/after.rte'))
FL = os.environ.get('Q189_FLOOR', '301555')
PARTS = os.environ.get('Q189_PARTS', '301553,301554,301556,301557,301558,301559,301560').split(',')
if not os.path.isfile(B): print('skip'); sys.exit(0)
env = dict(os.environ, RVT_CORE_NOCACHE='1', RVTPLAT_MEM_GB=os.environ.get('RVTPLAT_MEM_GB', '3.2'))
for k in ('RVTBALLET_MOVE_ANY', 'RVTBALLET_EDIT_BACKEND'): env.pop(k, None)
sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()
h0 = sha(B); outs = []; bad = []


def edit(args):
    o = tempfile.mktemp(suffix=os.path.splitext(B)[1], prefix='flmvdel-'); outs.append(o)
    r = subprocess.run([sys.executable, '-c', 'from rvtballet.cli import main; main()', 'edit', B] + args + ['-o', o], cwd=R, env=env,
                       capture_output=True, text=True, stdin=subprocess.DEVNULL)
    assert sha(B) == h0, (args, 'INPUT CHANGED')
    log = r.stdout + r.stderr
    assert 'too_big' not in log and 'MemoryError' not in log, ('INCONCLUSIVE: memory refusal, raise RVTPLAT_MEM_GB', args, log[-300:])
    return (o if os.path.isfile(o) else None), log


try:
    o, log = edit(['--move', FL, '1', '0', '0']); assert o, ('control: floor move refused', log[-300:])
    mv = ['--move', FL, '1', '0', '0']
    cases = [mv + ['--delete', p] for p in PARTS] + [['--delete', p] + mv for p in PARTS[:2]] + \
            [['--delete', FL, '--move', p, '1', '0', '0'] for p in PARTS[:2]]
    for args in cases:
        o, log = edit(args)
        if o is not None: bad.append((args, log[-200:]))
        print('ESCAPE' if o else 'refused', ' '.join(args), '' if o else log.strip().splitlines()[-1][:160] if log.strip() else '')
    assert not bad, ('ESCAPE: save accepted with a floor-definition element deleted', bad)
    print('pass')
finally:
    for o in outs:
        if os.path.exists(o): os.remove(o)
