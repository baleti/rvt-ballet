import hashlib, os, subprocess, sys, tempfile, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

def run(src, out):
    return subprocess.run([sys.executable, os.path.join(ROOT, 'bin', 'rvt-extract'), src, '--out', out], capture_output=True, text=True)

def sha(p): return hashlib.sha256(open(p, 'rb').read()).hexdigest()

class SourceSafety(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory(); self.d = self.t.name
        self.src = os.path.join(self.d, 's.rvt'); open(self.src, 'wb').write(os.urandom(5000)); self.h = sha(self.src)
    def tearDown(self): self.t.cleanup()
    def ok(self, r):
        self.assertNotIn('Traceback', r.stderr); self.assertEqual(sha(self.src), self.h)
    def test_out_symlink_to_source_dir(self):
        out = os.path.join(self.d, 'lnk'); os.symlink(self.d, out)
        r = run(self.src, out); self.assertNotEqual(r.returncode, 0); self.ok(r)
    def test_out_equals_source_path(self):
        r = run(self.src, self.src); self.assertNotEqual(r.returncode, 0); self.ok(r)
    def test_source_is_symlink(self):
        lnk = os.path.join(self.d, 'l.rvt'); os.symlink(self.src, lnk)
        r = run(lnk, os.path.join(self.d, 'o')); self.assertNotEqual(r.returncode, 0); self.ok(r)
    def test_readonly_out(self):
        out = os.path.join(self.d, 'ro'); os.mkdir(out); os.chmod(out, 0o500)
        try: r = run(self.src, out)
        finally: os.chmod(out, 0o700)
        self.assertNotEqual(r.returncode, 0); self.ok(r)

if __name__ == '__main__':
    unittest.main()
