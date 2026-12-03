"""c2x-opusmoves q140 (2026-12-03): one save with a delete AND a move of another element. The delete read-back ("a delete must not change
surviving elements") blamed the moved level's Elevation change on the delete and refused the whole save (safe, but wrong). Moved elements are
checked by the move read-back (parameters except the move's own), so they are left out of the delete drift check. Base: Autodesk Construction
2024 template with a Revit-made ceiling 301555 (rvt_diff_vm addceiling, ~/c2x-diff/c2ce24). Save: delete ceiling 301555 (research opt-in
ceiling cascade) + move empty Level 2 (2607) dz +1 (opt-in level move) + Mark of material 1246. Must be written with 0 unexpected differences;
a wrong elevation must still be refused by the move check (not tested here: tests of the level move cover it)."""
import os, sys, subprocess, tempfile
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
B = os.path.expanduser('~/c2x-diff/c2ce24/after.rte')
if not os.path.exists(B): print('skip'); sys.exit(0)
T = tempfile.mkdtemp(); o = os.path.join(T, 'out.rte')
env = dict(os.environ, SAVEGATE_JOURNAL=T + '/j', SAVEGATE_CACHE=T + '/c', RVTBALLET_SNAPSHOT_CACHE=T + '/snap', RVT_CORE_NOCACHE='1', RVTBALLET_DELETE_ANY='1',
           RVTBALLET_DELETE_CEILING='1', RVTBALLET_ENABLE_DELETE='1', RVTBALLET_ENABLE_LEVELMOVE='1', PYTHONPATH=R)
r = subprocess.run([sys.executable, '-c', 'from rvtballet.cli import main; main()', 'edit', B, '--delete', '301555', '--move', '2607', '0', '0', '1',
                    '--set-string', '1246', 'Mark', 'Q140', '-o', o], capture_output=True, text=True, env=env, cwd=R)
txt = r.stdout + r.stderr; print(txt[-600:])
assert 'delete changed the parameters' not in txt, 'false delete drift on the moved level'
assert r.returncode == 0 and os.path.exists(o) and 'verified: 0 unexpected differences' in txt, r.returncode
print('OK')
