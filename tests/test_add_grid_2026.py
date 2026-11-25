"""Grid ADD on vendor Snowdon Structural 2026 (c4x-opusadds 2026-11-24): the gate was 2024/2025; with the Revit 2026 witness grid as template
(wit26grid: Revit's own add, id 1037167, row (1062,1062,1062)) the product build takes Revit's id, a row with f0 == f1, leaves the original
byte-identical, and VM b58 PASSed it (Name readback exact, 0 of 10644 untouched differ). A 2026 pick with f0 != f1 must refuse (Revit 2026
drops such rows, level ADD b35/b45) when the partition's newest creation row is mixed too (else that row is used). Local-only sample and witness; skipped when absent."""
import hashlib, os, struct, subprocess, sys, tempfile, unittest
HERE = os.path.dirname(os.path.abspath(__file__)); TOOL = os.path.join(HERE, '..', 'tools', 'rvt_add_grid_gen.py')
sys.path[:0] = [os.path.join(HERE, '..', 'tools'), os.path.join(HERE, '..'), os.path.expanduser('~/rvt-research/write-lab'), os.path.expanduser('~/rvt-research')]
PATHS = list(sys.path[:4])
S = os.path.expanduser('~/rvt-research/corpus/2026/55_Snowdon_Towers_Sample_Structural.rvt'); TF = os.path.expanduser('~/c1x-opusadds-work/wit26grid/grid.rvt')
h = lambda f: hashlib.sha256(open(f, 'rb').read()).hexdigest()
@unittest.skipUnless(os.path.exists(S) and os.path.exists(TF), 'no Snowdon Structural 2026 sample / Revit 2026 grid witness')
class T(unittest.TestCase):
    def test_builds_with_creation_row(self):
        import rvtgen
        h0 = h(S)
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, 'o.rvt')
            r = subprocess.run([sys.executable, TOOL, S, TF, '1037167', out], capture_output=True, text=True, timeout=3600)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr); self.assertIn('grid id 1037167', r.stdout)
            f0, f1, f2 = struct.unpack_from('<3I', rvtgen.Gen(out)._etrows()[1037167], 8); self.assertEqual(f0, f1)
        self.assertEqual(h(S), h0)
    def test_refuses_mixed_pick(self):
        h0 = h(S)
        code = ('import sys, runpy, struct; sys.path[:0] = %r; import rvtgen; _o = rvtgen.Gen._et\n'
                'def _et(self):\n    b = bytearray(_o(self)); n = struct.unpack_from("<I", b, 2)[0]; struct.pack_into("<3I", b, 6 + 40 * (n - 1) + 8, 5, 0xfffffff0, 5); return bytes(b)\n'
                'rvtgen.Gen._et = _et; rvtgen.Gen.best_triple = lambda self, **k: (5, 6, 6); sys.argv = [%r, %r, %r, "1037167", sys.argv[1]]; runpy.run_path(%r, run_name="__main__")') % (PATHS, TOOL, S, TF, TOOL)
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, 'o.rvt')
            r = subprocess.run([sys.executable, '-c', code, out], capture_output=True, text=True, timeout=3600)
            self.assertNotEqual(r.returncode, 0); self.assertIn('f0 != f1', r.stdout + r.stderr); self.assertFalse(os.path.exists(out))
        self.assertEqual(h(S), h0)
    def test_site_unparsed_latest_refuses_clean(self):
        """Snowdon Site 2026: clean REFUSED (f0 != f1 pick; its grid Latest layout also raised IndexError when the pick was bypassed, now caught too)."""
        self._clean(os.path.expanduser('~/rvt-research/corpus/2026/59_Snowdon_Towers_Sample_Site.rvt'))
    def test_unknown_latest_layout_refuses_clean(self):
        self._clean(os.path.expanduser('~/rvt-research/corpus/2026/54_Snowdon_Towers_Sample_HVAC.rvt'))
    def _clean(self, H):
        """Snowdon HVAC 2026 (f0 == f1 pick, but its Latest grid name counter does not fit the known grammar) used to stop with a raw
        AssertionError traceback; it must be a clean REFUSED with no output, no temp file and the original byte-identical."""
        if not os.path.exists(H): self.skipTest('no Snowdon HVAC 2026')
        h0 = h(H)
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, 'o.rvt')
            r = subprocess.run([sys.executable, TOOL, H, TF, '1037167', out], capture_output=True, text=True, timeout=3600)
            self.assertNotEqual(r.returncode, 0); self.assertIn('REFUSED', r.stdout + r.stderr); self.assertNotIn('Traceback', r.stderr)
            self.assertEqual(os.listdir(d), [])
        self.assertEqual(h(H), h0)
    def test_facades_creation_episode_row(self):
        """Snowdon Facades 2026: the global pick (1121,1121,1121) in Partitions/15 (newest creation episode 1119) was SILENTLY DROPPED by Revit
        2026 (VM b63); the row (1119,1119,1119) opened clean with the grid present and Name exact (VM b72, c4x-opusadds 2026-11-25). The tool
        must write that row, byte-equal to the VM-passed build when it is on disk, original byte-identical."""
        F = os.path.expanduser('~/rvt-research/corpus/2026/58_Snowdon_Towers_Sample_Facades.rvt'); FT = os.path.expanduser('~/c1x-opusadds-work/wit26facgrid/grid.rvt')
        if not (os.path.exists(F) and os.path.exists(FT)): self.skipTest('no Snowdon Facades 2026 / its Revit grid witness')
        h0 = h(F); ref = os.path.expanduser('~/c1x-opusadds-work/g66/fac1119.rvt')
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, 'o.rvt')
            r = subprocess.run([sys.executable, TOOL, F, FT, '1412801', out], capture_output=True, text=True, timeout=3600)
            self.assertEqual(r.returncode, 0, r.stdout[-400:] + r.stderr[-400:]); self.assertIn('newest creation episode 1119', r.stdout)
            sys.path[:0] = [os.path.expanduser('~/rvt-research/write-lab'), os.path.expanduser('~/rvt-research')]; import rvtgen, struct
            row = rvtgen.Gen(out)._etrows()[1412801]; self.assertEqual(struct.unpack_from('<3I', row, 8), (1119, 1119, 1119))
            if os.path.exists(ref): self.assertEqual(h(out), h(ref))
        self.assertEqual(h(F), h0)
if __name__ == '__main__': unittest.main()
