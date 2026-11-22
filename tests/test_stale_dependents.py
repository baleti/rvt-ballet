"""# RVT_TEST_TIMEOUT=3600. c3x-opusmoves 2026-11-22: tools/rvt_stale_dependents.py flags a placement change whose hosted/constrained
dependents kept their bytes. Known pairs (local files, skip when absent):
  STALE 5: Facades 2024 hosting wall 802674 moved alone (14:24 output; its windows 802675-802679 unchanged; judge1 open-only PASS was blind to it)
  0: Facades 2024 isolated wall 802696 move (Revit 2024 judge1 PASS); Revit-made grid move twin grid_mv (columns moved with the grid)."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tools'))
W = os.path.expanduser(os.environ.get('SD_DIR', '~/c3x-opusmoves-work/j1')); G = os.path.expanduser('~/c2x-diff/grid_mv')
pairs = [(W + '/f24_802674_src.rvt', W + '/f24_802674_mv.rvt', 5), (W + '/f24_802696_src.rvt', W + '/f24_802696_mv.rvt', 0), (G + '/base.rte', G + '/after.rte', 0)]
pairs = [p for p in pairs if os.path.exists(p[0]) and os.path.exists(p[1])]
if not pairs: print('skip'); sys.exit(0)
import rvt_stale_dependents as sd
for a, b, want in pairs:
    r = sd.stale(a, b); got = len(r)
    assert got == want, '%s: %d stale dependents, expected %d (%s)' % (os.path.basename(b), got, want, r[:3])
    print('OK', os.path.basename(b), got)
