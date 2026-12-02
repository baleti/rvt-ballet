"""Under LANG=C Python's file-name encoding is ASCII and families with umlauts or CJK in their names could not be written (2026-12-03).
bin/rvt-extract restarts itself once in UTF-8 mode. The probe runs the real header of bin/rvt-extract, with the final import/exit line replaced."""
import os, subprocess, sys, tempfile, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class LocaleReexec(unittest.TestCase):
    def test_c_locale_can_write_non_ascii_names(self):
        src = open(os.path.join(ROOT, 'bin', 'rvt-extract'), encoding='utf-8').read()
        tail = 'from rvtx.cli import main\nsys.exit(main())'
        self.assertIn(tail, src)
        probe = src.replace(tail, "d = sys.argv[1]; p = os.path.join(d, 'T\\u00fcren', 'St\\u00fctze \\u65e5\\u672c.rfa'); os.makedirs(os.path.dirname(p)); open(p, 'wb').write(b'x'); print('OK', sys.getfilesystemencoding())")
        probe = probe.replace("os.path.dirname(os.path.realpath(__file__))", repr(os.path.join(ROOT, 'bin')))
        with tempfile.TemporaryDirectory() as d:
            f = os.path.join(d, 'probe.py'); open(f, 'w', encoding='utf-8').write(probe)
            out = os.path.join(d, 'o'); os.mkdir(out)
            env = {k: v for k, v in os.environ.items() if not k.startswith(('LC_', 'PYTHON', 'RVTX_UTF8'))}
            env.update(LC_ALL='C', LANG='C', PYTHONUTF8='0', PYTHONCOERCECLOCALE='0')
            r = subprocess.run([sys.executable, f, out], capture_output=True, env=env, timeout=60)
            self.assertEqual(r.returncode, 0, r.stderr[-300:])
            self.assertIn(b'OK', r.stdout)
            self.assertTrue(os.path.exists(os.path.join(out, 'Türen', 'Stütze 日本.rfa')))


if __name__ == '__main__':
    unittest.main()
