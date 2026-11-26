"""Room move is refused by design and the original stays byte-identical (in-place SAVE! path, Autodesk Snowdon Structural 2024 room 583143).
Revit re-anchors RoomElem reference ids and tag placements by a geometric search on a move, which the writer does not reproduce. Skip if the sample is absent."""
import os, sys, shutil, hashlib, subprocess, tempfile
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
S = os.path.expanduser('~/rvt-research/corpus/2024/43_Snowdon_Towers_Sample_Structural.rvt')
if not os.path.exists(S): print('skip'); sys.exit(0)
d = tempfile.mkdtemp(); f = os.path.join(d, 'm.rvt'); shutil.copy(S, f); h = hashlib.sha256(open(f, 'rb').read()).hexdigest()
p = subprocess.run([sys.executable, '-m', 'rvtballet', 'edit', '--in-place', '--move', '583143', '1', '0', '0', f], cwd=R, capture_output=True, text=True, env=dict(os.environ, RVTBALLET_ALLOW_OVERWRITE='1'))
out = p.stdout + p.stderr; left = sorted(os.listdir(d))
ok = p.returncode == 3 and 'refused by design' in out and hashlib.sha256(open(f, 'rb').read()).hexdigest() == h and left == ['m.rvt']
shutil.rmtree(d); print('OK' if ok else 'FAIL rc=%d left=%s %s' % (p.returncode, left, out[-300:])); sys.exit(0 if ok else 1)
