"""vcheck --seed must FAIL a file whose Global stream was re-stored with unchanged content (WRITER-GOAL layer 1 proven rule; Revit 2020
CorruptModel / 2022 ArchiveException 105 on such lab ADDs) and must not raise that error for the fixed writer's identity edit.
Bad file made with the pre-fix behaviour (WLEDIT_RESTORE_NOOP=1). Autodesk Construction 2026 template; skips without it."""
import os, sys, subprocess, tempfile
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
SRC = os.path.expanduser('~/rvt-research/corpus/2026/77_Construction-DefaultMetric.rte')
if not os.path.exists(SRC): print('skip: no sample'); sys.exit(0)
d = tempfile.mkdtemp()
def make(out, restore):
    env = dict(os.environ); env.pop('WLEDIT_RESTORE_NOOP', None)
    if restore: env['WLEDIT_RESTORE_NOOP'] = '1'
    code = 'import sys, wledit; e = wledit.Editor(sys.argv[1]); e.global_edit("Global/Latest", lambda raw: raw); e.save(sys.argv[2])'
    subprocess.run([sys.executable, '-c', code, SRC, out], cwd=HERE, env=env, check=True)
def vcheck(out):
    r = subprocess.run([sys.executable, os.path.join(HERE, 'vcheck.py'), out, '--seed', SRC], capture_output=True, text=True, timeout=1200)
    return r.stdout + r.stderr
bad, good = os.path.join(d, 'bad.rte'), os.path.join(d, 'good.rte')
make(bad, True); make(good, False)
vb, vg = vcheck(bad), vcheck(good)
assert 'Global/Latest re-stored with unchanged content' in vb and 'RESULT FAIL' in vb, vb[-400:]
assert 're-stored with unchanged content' not in vg, vg[-400:]
for f in (bad, good): os.remove(f)
print('ok: re-stored unchanged Global/Latest flagged, fixed writer not flagged')
