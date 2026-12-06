"""c7x-opusmoves queue 177: floor move (default ON 2024-2026) twice in ONE save must be exact arithmetic on the file, never drift:
  - floor +1 then -1 ft: the output equals the input byte for byte (or nothing is written);
  - floor +1 then +1 ft: the output equals a single +2 ft move byte for byte.
Product CLI path (savegate SAVE AS). Base: a Revit-made floor on an Autodesk 2024 template (local twin c2fl24, kept local); skips
when absent. Q177_KEEP (dir) keeps the +1+1 output (== +2) for the Revit VM judge. RVT_TEST_TIMEOUT=3600."""
import os, sys, shutil, hashlib, subprocess, tempfile
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
B = os.path.expanduser(os.environ.get('Q177_BASE', '~/c2x-diff/c2fl24/after.rte'))
FL = os.environ.get('Q177_EID', '301555')
if not os.path.isfile(B): print('skip'); sys.exit(0)
env = dict(os.environ, RVT_CORE_NOCACHE='1', RVTPLAT_MEM_GB=os.environ.get('RVTPLAT_MEM_GB', '3.2'))
for k in ('RVTBALLET_MOVE_ANY', 'RVTBALLET_EDIT_BACKEND'): env.pop(k, None)
sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()
h0 = sha(B); outs = []


def edit(args):
    o = tempfile.mktemp(suffix=os.path.splitext(B)[1], prefix='flrep-'); outs.append(o)
    r = subprocess.run([sys.executable, '-c', 'from rvtballet.cli import main; main()', 'edit', B] + args + ['-o', o], cwd=R, env=env,
                       capture_output=True, text=True, stdin=subprocess.DEVNULL)
    assert sha(B) == h0, (args, 'INPUT CHANGED')
    return (o if os.path.isfile(o) else None), (r.stdout + r.stderr)


try:
    o1, log1 = edit(['--move', FL, '2', '0', '0'])
    assert o1, ('control: single floor move refused', log1[-400:])
    o, log = edit(['--move', FL, '1', '0', '0', '--move', FL, '-1', '0', '0'])
    assert o is None or sha(o) == h0, ('+1/-1 does not restore the input bytes', log[-300:]); print('+1/-1:', 'refused' if o is None else '== input')
    o2, log = edit(['--move', FL, '1', '0', '0', '--move', FL, '1', '0', '0'])
    assert o2 and sha(o2) == sha(o1), ('+1 +1 differs from +2', log[-300:]); print('+1 +1 == +2')
    if os.environ.get('Q177_KEEP'):
        os.makedirs(os.environ['Q177_KEEP'], exist_ok=True); shutil.copy(o2, os.path.join(os.environ['Q177_KEEP'], 'q177_%s_%s.rte' % (os.path.basename(os.path.dirname(B)), FL)))
    print('pass')
finally:
    for o in outs:
        if os.path.exists(o): os.remove(o)
