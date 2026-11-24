"""Grid ADD with the GCSTracker update by rule (tools/rvt_gcs_tracker.py, rvt_add_grid_gen4 RVTBALLET_GRID_TRACKER=1) on the local
Autodesk rst_basic 2023 sample (skipped when absent):
 - a grid at x = 8.40 (copy of grid 195253, x = 3.484) crosses 3 grids and is farther than every tracked column's current intersection:
   builds; the tracker list grows 39 -> 42 with the 3 (old grid, new grid) pairs inserted in (x, y) order exactly where Revit 2023's own
   Grid.Create at x = 8.40 put them (witness, c4x-opusadds); the 39 old entries stay byte-identical; the base is unchanged.
 - the same copy at x = -1.43 lands on the tied columns (4.92 ft between two grids): REFUSED, nothing written.
Without RVTBALLET_GRID_TRACKER the default refusal is unchanged (tests elsewhere)."""
import hashlib, os, struct, subprocess, sys, tempfile, unittest
HERE = os.path.dirname(os.path.abspath(__file__)); T = os.path.join(HERE, '..', 'tools')
F = os.path.expanduser('~/rvt-research/corpus/2023/36_rst_basic_sample_project.rvt')
OFF = repr(-(8.4 - 3.484027288181013))
REVIT_PAIRS_AT = {12: (195418, 1480130), 13: (195411, 1480130), 14: (195338, 1480130)}      # Revit 2023 witness gridfar, ids for this base
sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()
def run(out, off):
    env = dict(os.environ, RVTBALLET_GRID_TRACKER='1')
    return subprocess.run([sys.executable, os.path.join(T, 'rvt_add_grid_gen4.py'), F, out, '195253', '9', off], capture_output=True, text=True, timeout=3600, env=env)
def tracker_list(p):
    sys.path[:0] = [T, os.path.expanduser('~/rvt-research/write-lab'), os.path.expanduser('~/rvt-research')]; os.environ['RVT_GEOM'] = '1'
    import rvtgen
    t = rvtgen.Gen(p).template(103632); rec = bytes(t['rec']); o0 = min(o for n, o, e, _ in t['log'] if n == 'GridIntersection.m_x')
    n = struct.unpack_from('<I', rec, o0 - 4)[0]; return [rec[o0 + 40 * k:o0 + 40 * k + 40] for k in range(n)]
class G(unittest.TestCase):
    def setUp(self):
        if not os.path.exists(F): self.skipTest('sample not present')
    def test_builds_and_matches_revit_layout(self):
        h0 = sha(F)
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, 'o.rvt'); r = run(out, OFF)
            self.assertEqual(r.returncode, 0, r.stderr[-400:]); self.assertIn('inserted 3 intersections', r.stdout)
            a, b = tracker_list(F), tracker_list(out)
            self.assertEqual((len(a), len(b)), (39, 42))
            self.assertEqual([e for k, e in enumerate(b) if k not in REVIT_PAIRS_AT], a)
            for k, pr in REVIT_PAIRS_AT.items(): self.assertEqual(struct.unpack_from('<2I', b[k], 32), pr)
        self.assertEqual(sha(F), h0)
    def test_refused_when_columns_would_reassociate(self):
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, 'o.rvt'); r = run(out, OFF.lstrip('-'))
            self.assertNotEqual(r.returncode, 0); self.assertIn('nearest grid intersection', r.stderr + r.stdout); self.assertFalse(os.path.exists(out))
if __name__ == '__main__': unittest.main()
