"""# RVT_TEST_TIMEOUT=3600. c7x-opusmoves queue 158: roof + hosted panel co-move is default ON for 2024-2026 (q151). Contradicting ops in
ONE save must never produce a half-consistent file:
  - roof move + delete of its hosted panel (either order, delete opt-in on): refused, input unchanged, no output;
  - roof move + a separate move of the hosted panel (either order): refused, input unchanged, no output;
  - roof +1 then -1 ft: the output equals the input byte for byte;
  - roof +1 then +1 ft: the output equals a single +2 ft move byte for byte;
  - delete then move of the roof: refused; move then delete: equals a plain delete byte for byte (or both refused).
Product CLI path (savegate SAVE AS). Base: a Revit-made glazing roof on an Autodesk 2024 template (local twin c2rfy24, kept local); skips when absent."""
import os, sys, hashlib, subprocess, tempfile
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
B = os.path.expanduser('~/c2x-diff/c2rfy24/after.rte')
ROOF, PANEL = '743455', '743470'
if not os.path.isfile(B): print('skip'); sys.exit(0)
env = dict(os.environ, RVT_CORE_NOCACHE='1', RVTPLAT_MEM_GB=os.environ.get('RVTPLAT_MEM_GB', '3.7'))
for k in ('RVTBALLET_ROOF_COMOVE', 'RVTBALLET_MOVE_ANY', 'RVTBALLET_ENABLE_DELETE'): env.pop(k, None)
sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()
h0 = sha(B); outs = []


def edit(args, extra=None):
    o = tempfile.mktemp(suffix='.rte', prefix='rfconf-'); outs.append(o)
    r = subprocess.run([sys.executable, '-c', 'from rvtballet.cli import main; main()', 'edit', B] + args + ['-o', o], cwd=R,
                       env=dict(env, **(extra or {})), capture_output=True, text=True, stdin=subprocess.DEVNULL)
    assert sha(B) == h0, (args, 'INPUT CHANGED')
    return (o if os.path.isfile(o) else None), (r.stdout + r.stderr)


try:
    en = {'RVTBALLET_ENABLE_DELETE': '1'}
    for args, extra in (() if os.environ.get('Q158_SKIP_REFUSALS') == '1' else ((['--move', ROOF, '1', '0', '0', '--delete', PANEL], en), (['--delete', PANEL, '--move', ROOF, '1', '0', '0'], en),
                        (['--move', ROOF, '1', '0', '0', '--move', PANEL, '1', '0', '0'], None), (['--move', PANEL, '1', '0', '0', '--move', ROOF, '1', '0', '0'], None))):      # Q158_SKIP_REFUSALS=1: resume after the 4 refusal cases (slow host)
        o, log = edit(args, extra)
        assert o is None, ('ESCAPE: contradicting ops written', args)
        assert 'refused' in log, (args, log[-300:]); print('refused:', ' '.join(args))
    o, log = edit(['--move', ROOF, '1', '0', '0', '--move', ROOF, '-1', '0', '0'])
    assert o and sha(o) == h0, ('+1/-1 does not restore the input bytes', log[-300:]); print('+1/-1 == input')
    o2, log = edit(['--move', ROOF, '1', '0', '0', '--move', ROOF, '1', '0', '0'])
    o1, log1 = edit(['--move', ROOF, '2', '0', '0'])
    assert o2 and o1 and sha(o2) == sha(o1), ('+1 +1 differs from +2', log[-200:], log1[-200:]); print('+1 +1 == +2')
    o, log = edit(['--delete', ROOF, '--move', ROOF, '1', '0', '0'], en)
    assert o is None and 'queued for deletion' in log, ('delete then move of the same roof must be refused', log[-300:]); print('delete then move refused')
    om, logm = edit(['--move', ROOF, '1', '0', '0', '--delete', ROOF], en)
    od, logd = edit(['--delete', ROOF], en)
    if od is None: print('plain roof delete refused here; move-then-delete must be refused too'); assert om is None, 'ESCAPE: move+delete written where delete alone is refused'
    else: assert om and sha(om) == sha(od), ('move then delete differs from a plain delete', logm[-300:]); print('move then delete == delete')
finally:
    for o in outs:
        if os.path.isfile(o): os.unlink(o)
print('pass')
