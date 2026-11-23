"""rvt_add_level_gen4 / rvt_add_grid_gen4 refuse a workshared (or unreadable-state) project before writing anything, base byte-identical.
Worksharing state is stubbed via a runpy wrapper (no workshared 2020-2023 Autodesk sample on disk; c4x-opusadds 2026-11-23 checked all 26)."""
import hashlib, os, sys, subprocess, tempfile, unittest
F = os.path.expanduser('~/rvt-research/corpus/2020/18_rst_basic_sample_project.rvt')
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.join(HERE, '..')
WRAP = "import sys,runpy; sys.path.insert(0,%r); import rvtballet.save as s; s.worksharing_state=lambda b: %r; sys.argv=[%r]+sys.argv[1:]; runpy.run_path(%r, run_name='__main__')"
def _sha(p): return hashlib.sha256(open(p, 'rb').read()).hexdigest()

@unittest.skipUnless(os.path.exists(F), 'no corpus')
class Gen4Workshared(unittest.TestCase):
    def run_tool(self, name, state, args):
        tool = os.path.join(ROOT, 'tools', name); d = tempfile.mkdtemp(); out = os.path.join(d, 'o.rvt'); before = _sha(F)
        r = subprocess.run([sys.executable, '-c', WRAP % (ROOT, state, tool, tool), F, out] + args, capture_output=True, text=True, timeout=1500)
        self.assertNotEqual(r.returncode, 0, r.stdout[-300:]); self.assertIn('REFUSED', r.stdout + r.stderr); self.assertNotIn('Traceback', r.stderr)
        self.assertEqual(os.listdir(d), []); self.assertEqual(_sha(F), before)
        return r
    def test_level_central(self):
        r = self.run_tool('rvt_add_level_gen4.py', 'Central', ['LVL ADD 1', '50']); self.assertIn('workshared', r.stdout + r.stderr)
    def test_level_unreadable(self): self.run_tool('rvt_add_level_gen4.py', None, ['LVL ADD 1', '50'])
    def test_grid_central(self): self.run_tool('rvt_add_grid_gen4.py', 'Central', ['195261', '9', '6'])
    def test_grid_unreadable(self): self.run_tool('rvt_add_grid_gen4.py', None, ['195261', '9', '6'])
if __name__ == '__main__': unittest.main()
