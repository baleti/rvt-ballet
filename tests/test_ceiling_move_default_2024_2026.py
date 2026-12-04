"""c2x-opusmoves q139: ceiling move is on by default for Revit 2024-2026 files (3 VM judge1 strict PASS files per year: Construction or
synthetic scene + Precast CHS + Precast CSY, Revit-made ceilings, Revit-derived dependents == Revit twin); 2020-2023 stay opt-in.
Through the CLI (edit + save gate): default settings -> written with 0 unexpected differences; RVTBALLET_ENABLE_CEILINGMOVE=0 -> refused,
nothing written. Bases: Revit-made ceilings on the Autodesk Construction templates (~/c2x-diff/c2ce24/25/26)."""
import os, sys, subprocess, tempfile
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
CASES = [('~/c2x-diff/c2ce24/after.rte', 301555), ('~/c2x-diff/c2ce25/after.rte', 302646), ('~/c2x-diff/c2ce26/after.rte', 303689)]
T = tempfile.mkdtemp()
env0 = {k: v for k, v in os.environ.items() if k != 'RVTBALLET_ENABLE_CEILINGMOVE'}
env0.update(SAVEGATE_JOURNAL=T + '/j', SAVEGATE_CACHE=T + '/c', RVTBALLET_SNAPSHOT_CACHE=T + '/snap', RVT_CORE_NOCACHE='1', PYTHONPATH=R)
def cli(f, cid, o, extra):
    r = subprocess.run([sys.executable, '-c', 'from rvtballet.cli import main; main()', 'edit', f, '--move', str(cid), '1', '0', '0', '-o', o],
                       capture_output=True, text=True, env=dict(env0, **extra), cwd=R)
    return r.returncode, (r.stdout + r.stderr)
ran = 0
for f, cid in CASES:
    f = os.path.expanduser(f)
    if not os.path.exists(f): print('skip', f); continue
    o = os.path.join(T, 'out%d.rte' % cid)
    rc, txt = cli(f, cid, o, {}); print(os.path.basename(os.path.dirname(f)), 'default rc', rc, txt.strip().splitlines()[-1][:140])
    assert rc == 0 and os.path.exists(o) and 'verified: 0 unexpected differences' in txt, txt[-400:]
    ran += 1
f, cid = os.path.expanduser(CASES[0][0]), CASES[0][1]
if os.path.exists(f):
    o = os.path.join(T, 'off.rte'); rc, txt = cli(f, cid, o, {'RVTBALLET_ENABLE_CEILINGMOVE': '0'}); print('off rc', rc, txt.strip().splitlines()[-1][:140])
    assert rc != 0 and not os.path.exists(o), txt[-400:]
print('OK' if ran else 'skip')
