"""Moving a member of a Revit array (Pattern element) is refused with the array named, original byte-identical (in-place SAVE!, Autodesk Snowdon
Facades 2024: group 840774 is the first of a 22-group linear array, Pattern 840782). Revit's own move re-spaces the whole array (twin opm_grpmv840774:
members shift by d*(n-i)/n, far end fixed). Skip if the sample is absent."""
import os, sys, shutil, hashlib, subprocess, tempfile
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
S = os.path.expanduser('~/rvt-research/corpus/2024/46_Snowdon_Towers_Sample_Facades.rvt')
if not os.path.exists(S): print('skip'); sys.exit(0)
d = tempfile.mkdtemp(); f = os.path.join(d, 'm.rvt'); shutil.copy(S, f); h = hashlib.sha256(open(f, 'rb').read()).hexdigest()
p = subprocess.run([sys.executable, '-m', 'rvtballet', 'edit', '--in-place', '--move', '840774', '1', '0', '0', f], cwd=R, capture_output=True, text=True, env=dict(os.environ, RVTBALLET_ALLOW_OVERWRITE='1'))
out = p.stdout + p.stderr; left = sorted(os.listdir(d))
ok = p.returncode == 3 and 'member of array 840782 (Pattern)' in out and hashlib.sha256(open(f, 'rb').read()).hexdigest() == h and left == ['m.rvt']
shutil.rmtree(d); print('OK' if ok else 'FAIL rc=%d left=%s %s' % (p.returncode, left, out[-300:])); sys.exit(0 if ok else 1)
