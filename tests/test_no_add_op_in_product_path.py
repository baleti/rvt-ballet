"""c2x-rvtwrite 33: the product edit path has no ADD operation (column/sheet/text add are experimental tools that the Revit VM judged FAIL or not yet judged); asking for one is rejected and no output is written."""
import os, subprocess, sys, tempfile, unittest
class X(unittest.TestCase):
    def run_cli(self, *a):
        return subprocess.run(['rvt-ballet', 'edit', *a], capture_output=True, text=True)
    def test_add_options_rejected_no_output(self):
        d = tempfile.mkdtemp(); out = d + '/o.rvt'; src = d + '/s.rvt'; open(src, 'wb').write(b'x' * 64)
        for opt in (['--add', 'column'], ['add', 'wall'], ['--add-column', '1', '0', '0']):
            r = self.run_cli(src, *opt, '-o', out)
            self.assertNotEqual(r.returncode, 0, opt); self.assertFalse(os.path.exists(out), opt)
        self.assertEqual(open(src, 'rb').read(), b'x' * 64)
    def test_list_ops_says_add_refused(self):
        r = self.run_cli('--list-ops'); self.assertRegex(r.stdout, r'add .*refused')
if __name__ == '__main__': unittest.main()
