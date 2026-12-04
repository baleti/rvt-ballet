"""Grid move (opt-in RVTBALLET_ENABLE_LEVELMOVE=1) on the Revit-made 2024 rosetta file grid_level_base (local, ~/rvt-research/rosetta): grids 301553/301554/301555 moved along their normal (x) are ACCEPTED with 0 unexpected differences, the in-plane part (y) is REFUSED, output never written on refusal. Revit 2024 VM (judge1 strict, curve-start readback added to rvt_judge1.cs): 301553 and 301555 PASS (open clean, readback exact, only the grid differs, 3931 elements). python tests/test_grid_move_rosetta.py"""
import os, sys, subprocess, tempfile, shutil
S = os.path.expanduser('~/rvt-research/rosetta/2024_grid_level_base.rte')
if not os.path.exists(S): print('skip: rosetta file absent (local research file)'); sys.exit(0)
RB = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'bin', 'rvt-ballet'); T = tempfile.mkdtemp(); fails = []
env = dict(os.environ, RVTBALLET_ENABLE_LEVELMOVE='1', RVTBALLET_EDIT_BACKEND='rvtedit', RVTPLAT_MEM_GB='3')
try:
    for eid, d, want in ((301553, '1 0 0', True), (301554, '1 0 0', True), (301555, '1 0 0', True), (301553, '0 1 0', False), (301555, '0 1 0', False)):
        o = '%s/o%d_%s.rte' % (T, eid, d.replace(' ', '')); r = subprocess.run([RB, 'edit', S, '--move', str(eid)] + d.split() + ['-o', o], capture_output=True, text=True, env=env, timeout=900); t = r.stdout + r.stderr
        ok = (r.returncode == 0 and os.path.exists(o) and 'verified: 0 unexpected differences' in t) if want else (r.returncode != 0 and not os.path.exists(o) and 'perpendicular to the grid plane' in t)
        print(eid, d, 'accepted' if want else 'refused', 'OK' if ok else 'FAIL', '' if ok else t[-200:])
        if not ok: fails.append((eid, d))
finally: shutil.rmtree(T, ignore_errors=True)
assert not fails, fails
print('grid move rosetta ok')
