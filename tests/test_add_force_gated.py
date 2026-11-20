"""--force of rvt_add_clone (switches off the dependents/counter guards) is refused unless RVT_ADD_FORCE_UNSAFE=1 is set; nothing written. Uses a Revit-made synthetic rosetta file; skipped when absent."""
import os, subprocess, sys, tempfile, unittest
TOOL = os.path.join(os.path.dirname(__file__), '..', 'tools', 'rvt_add_clone.py')
F = '/srv/tank/remote-host-archive/2026-11-01/rvtfix/rosetta/2024_wall_win2_base.rte'
class T(unittest.TestCase):
    def test_force_needs_env(self):
        if not os.path.exists(F): self.skipTest('rosetta file not present')
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, 'o.rvt'); env = {k: v for k, v in os.environ.items() if k != 'RVT_ADD_FORCE_UNSAFE'}
            r = subprocess.run([sys.executable, TOOL, F, out, '--src', '301554', '--force'], capture_output=True, text=True, timeout=900, env=env)
            self.assertNotEqual(r.returncode, 0); self.assertIn('RVT_ADD_FORCE_UNSAFE', r.stderr + r.stdout); self.assertFalse(os.path.exists(out))
if __name__ == '__main__': unittest.main()
