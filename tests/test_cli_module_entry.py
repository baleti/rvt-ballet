import subprocess, sys, unittest, os


class ModuleEntry(unittest.TestCase):
    def test_python_m_runs_main(self):
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        r = subprocess.run([sys.executable, '-m', 'rvtx.cli', '--list-kinds'], cwd=root, capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0); self.assertTrue(r.stdout.strip(), 'python -m rvtx.cli printed nothing')
