"""Hosted door 301609 (house3 synthetic scene) moved +0.5 then -0.5 ft: the first move is now refused (queue 66, insert hosted by
SWall 301602), so the round trip never starts. Asserts both backends refuse the first step cleanly (no output, source bytes unchanged).
The original round-trip check (origin triple left at 18.5, c1x-rvtdiff 2026-11-16) applies again only if hosted insert moves return."""
import os, sys, tempfile, subprocess, shutil, hashlib
SCENE = os.path.expanduser('~/rvt-research/write-lab/scenes/2024_house3.rte')
if not os.path.exists(SCENE): print('skip: synthetic scene missing'); sys.exit(0)
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()
d = tempfile.mkdtemp(); ok = False
try:
    before = sha(SCENE)
    for be in ('', 'rvtedit'):
        out = d + '/m1_%s.rte' % (be or 'default')
        env = {**os.environ, 'RVTBALLET_EDIT_BACKEND': be} if be else dict(os.environ)
        r = subprocess.run([sys.executable, '-m', 'rvtballet', 'edit', SCENE, '-o', out, '--move', '301609', '0.5', '0', '0'], capture_output=True, text=True, timeout=900, cwd=ROOT, env=env)
        txt = r.stdout + r.stderr
        assert 'refused' in txt and 'hosted by SWall 301602' in txt, (be, txt[-600:])
        assert not os.path.exists(out), (be, 'output written')
    assert sha(SCENE) == before, 'source changed'
    ok = True
finally:
    shutil.rmtree(d, ignore_errors=True)
print('hosted door round trip refused at step 1 OK' if ok else 'FAIL'); sys.exit(0 if ok else 1)
