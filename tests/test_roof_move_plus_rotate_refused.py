"""c7x-opusmoves queue 175: roof move (default co-move, 2024-2026) + rotate of the SAME roof in one save. Revit's own rotate of a roof
rolls back (queue 11), so rotate of a roof is refused; combined with a valid move the WHOLE save must be refused (no output, input
unchanged), in both orders, and rotate alone too. Product CLI path. Base: Revit-made glazing roof on an Autodesk 2024 template
(local twin c2rfy24, kept local); skips when absent. RVT_TEST_TIMEOUT=3600."""
import os, sys, hashlib, subprocess, tempfile
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
B = os.path.expanduser(os.environ.get('Q175_BASE', '~/c2x-diff/c2rfy24/after.rte'))      # queue 190: Q175_BASE/Q175_ROOF for 2025 (c2rfh25 759531) and 2026 (c2rfy26 754300)
ROOF = os.environ.get('Q175_ROOF', '743455')
if not os.path.isfile(B): print('skip'); sys.exit(0)
env = dict(os.environ, RVT_CORE_NOCACHE='1', RVTPLAT_MEM_GB=os.environ.get('RVTPLAT_MEM_GB', '3.6'))
for k in ('RVTBALLET_ROOF_COMOVE', 'RVTBALLET_MOVE_ANY', 'RVTBALLET_EDIT_BACKEND'): env.pop(k, None)
sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()
h0 = sha(B)
for args in (['--move', ROOF, '1', '0', '0', '--rotate', ROOF, '90'], ['--rotate', ROOF, '90', '--move', ROOF, '1', '0', '0'], ['--rotate', ROOF, '90']):
    o = tempfile.mktemp(suffix='.rte', prefix='rfrot-')
    r = subprocess.run([sys.executable, '-c', 'from rvtballet.cli import main; main()', 'edit', B] + args + ['-o', o], cwd=R, env=env,
                       capture_output=True, text=True, stdin=subprocess.DEVNULL)
    log = r.stdout + r.stderr
    assert sha(B) == h0, (args, 'INPUT CHANGED')
    wrote = os.path.isfile(o)
    if wrote: os.remove(o)
    assert not wrote, ('ESCAPE: roof rotate written', args, log[-300:])
    assert r.returncode != 0, (args, 'rc 0 without output', log[-300:])
    print('refused:', ' '.join(args), '|', log.strip().splitlines()[-1][:160] if log.strip() else '')
print('pass')
