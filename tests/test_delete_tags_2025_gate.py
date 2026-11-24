"""c4x-rvtdiff 338: deleting the 6 column IndependentTags of the Revit 2025 Structural sample is accepted WITHOUT RVTBALLET_DELETE_YEAR_ANY
(judge PASS in Revit 2025: control+output open clean, 6/6 absent, 0 other ids differ). Fails before the gate widening (refused: not VM-verified on 2025).
Heavy (RVTPLAT_MEM_GB=6): run alone. Fixture is a local Autodesk sample copy."""
import os, subprocess, sys, tempfile
H = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
P = os.path.expanduser('~/c3x-tmp-c4x/q327/s25.rvt')
if not os.path.exists(P): print('skip: fixture absent'); sys.exit(0)
out = os.path.join(tempfile.mkdtemp(prefix='t338-'), 'o.rvt')
env = dict(os.environ, PYTHONPATH=H, RVTBALLET_ENABLE_DELETE='1', RVTPLAT_MEM_GB='6'); env.pop('RVTBALLET_DELETE_YEAR_ANY', None)
a = [sys.executable, '-m', 'rvtballet', 'edit', P]
for e in (869970, 870593, 872776, 872862, 874273, 874976): a += ['--delete', str(e)]
r = subprocess.run(a + ['-o', out], capture_output=True, text=True, env=env, cwd=H, timeout=3000)
assert 'verified: 0 unexpected differences' in r.stdout and os.path.exists(out), (r.stdout[-500:], r.stderr[-500:])
print('delete 2025 tags ok')
