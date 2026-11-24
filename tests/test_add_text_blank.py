"""rvt_add_text_gen must refuse a blank text note ('' or spaces only: a zero-width note, which Revit deletes or rejects; edit-lab tn
already refuses it) before reading any file. Before the fix '' and '   ' passed its printable-ASCII check. No model files needed."""
import os, subprocess, sys, tempfile, unittest
TOOL = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tools', 'rvt_add_text_gen.py')
class T(unittest.TestCase):
    def test_blank_refused(self):
        with tempfile.TemporaryDirectory() as d:
            for text in ('', '   '):
                out = os.path.join(d, 'o.rvt')
                r = subprocess.run([sys.executable, TOOL, '/nonexistent/base.rvt', '/nonexistent/t.rvt', '1', '0', '0', text, out], capture_output=True, text=True, timeout=300)
                self.assertNotEqual(r.returncode, 0); self.assertIn('REFUSED: blank text note', r.stderr + r.stdout)
                self.assertFalse(os.path.exists(out))
if __name__ == '__main__': unittest.main()
