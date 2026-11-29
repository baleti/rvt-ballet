"""Door 301609 (house3 synthetic scene) is hosted by SWall 301602. Moving a hosted insert alone is refused (queue 66: Revit recomputes the
host opening, a byte move leaves it stale). Earlier this test bounded the stray writes of an accepted move; the premise changed, so it now
asserts the refusal is clean: refusal text names the host, no output is written, source bytes unchanged. Skipped when the scene is absent."""
import os, sys, tempfile, subprocess, shutil, hashlib
SCENE = os.path.expanduser('~/rvt-research/write-lab/scenes/2024_house3.rte')
if not os.path.exists(SCENE): print('skip: synthetic scene missing'); sys.exit(0)
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()
d = tempfile.mkdtemp(); ok = False
try:
    before = sha(SCENE); out = d + '/w.rte'
    r = subprocess.run([sys.executable, '-m', 'rvtballet', 'edit', SCENE, '-o', out, '--move', '301609', '0.5', '0', '0'], capture_output=True, text=True, timeout=900, cwd=ROOT)
    txt = r.stdout + r.stderr
    assert 'refused' in txt and 'hosted by SWall 301602' in txt, txt[-600:]
    assert not os.path.exists(out), 'refused move must not write an output'
    assert sha(SCENE) == before, 'source changed'
    ok = True
finally:
    shutil.rmtree(d, ignore_errors=True)
print('hosted door move refused cleanly OK' if ok else 'FAIL'); sys.exit(0 if ok else 1)
