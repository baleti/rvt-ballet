import os, re, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class ManifestBasename(unittest.TestCase):
    def test_flag_exists_and_selects_basename(self):
        s = open(os.path.join(ROOT, 'rvtx', 'cli.py')).read()
        self.assertIn("'--manifest-basename'", s)
        self.assertRegex(s, r"'source': \(os\.path\.basename\(a\.rvt\) if a\.manifest_basename else os\.path\.abspath\(a\.rvt\)\)")


if __name__ == '__main__':
    unittest.main()
