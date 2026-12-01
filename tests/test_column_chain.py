"""c6x-rvtwrite: chained ADD (level, then column) must give exactly Level + FamilyInstance + FamilySymbol with the column id below the companion id (regression: the column id equalled the template's companion id and a post-hoc remap rewrote the column's own id, losing the column). Local witness files in ~/c6x-tmp/witness; skipped when absent."""
import os, subprocess, sys, tempfile
H = os.path.expanduser('~'); T = os.path.dirname(os.path.abspath(__file__)) + '/../tools/'; W = H + '/c6x-tmp/witness/'
if not all(os.path.exists(W + n) for n in ('A.rvt', 'col.rvt')): print('skip'); sys.exit(0)
d = tempfile.mkdtemp(); l, c = d + '/l.rvt', d + '/lc.rvt'
subprocess.run([sys.executable, T + 'rvt_add_level_gen.py', W + 'A.rvt', l, 'chain test lvl', '150'], check=True, capture_output=True)
subprocess.run([sys.executable, T + 'rvt_add_column_gen3.py', l, '606069', W + 'col.rvt', '1028040', '12', '13', c], check=True, capture_output=True, env=dict(os.environ, RVT_COLGEN3_ANYPOS='1', RVT_FRONT_NEW_OK='1'))      # id-structure test only; off-template positions are refused by default (stale companion geometry, VM 2026-11-28)
sys.path[:0] = [H + '/rvt-research/write-lab', H + '/rvt-research']; os.environ['RVT_GEOM'] = '1'
import rvt_geometry as G
a, b = G.file_geometry_index(W + 'A.rvt'), G.file_geometry_index(c)
new = {e: str(b[e]) for e in b if e not in a}
ok = new == {1028040: 'Level', 1028041: 'FamilyInstance', 1028042: 'FamilySymbol'}
print('ok' if ok else 'FAILED %s' % new); sys.exit(0 if ok else 1)
