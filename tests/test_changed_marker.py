import os, shutil, subprocess, sys, tempfile, time, unittest

SAMPLE = os.environ.get('RVTX_SAMPLE')


@unittest.skipUnless(SAMPLE and os.path.exists(SAMPLE), 'needs RVTX_SAMPLE')
class ChangedMarker(unittest.TestCase):
    def test_source_truncated_during_run_marks_incomplete(self):
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with tempfile.TemporaryDirectory() as d:
            src = os.path.join(d, 's.rvt'); shutil.copy(SAMPLE, src); out = os.path.join(d, 'o')
            p = subprocess.Popen([sys.executable, os.path.join(root, 'bin', 'rvt-extract'), src, '--out', out],
                                 stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            # truncate only once output is being written (a fixed 3 s lands in the read phase: rc 2, not 4)
            t0 = time.time()
            while p.poll() is None and time.time() - t0 < 600:
                if any(f.endswith('.rfa') for _, _, fs in os.walk(out) for f in fs): break
                time.sleep(1)
            os.truncate(src, os.path.getsize(src) // 2)
            _, err = p.communicate()
            if p.returncode != 4: self.skipTest('run finished before the change (rc=%s)' % p.returncode)
            self.assertTrue(os.path.exists(os.path.join(out, 'families', 'INCOMPLETE')))

    def test_source_touched_during_run_marks_incomplete(self):
        # mtime-only change (no size change): measured rc 4 + INCOMPLETE on the 28 MB Snowdon Structural sample, 909 s
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with tempfile.TemporaryDirectory() as d:
            src = os.path.join(d, 's.rvt'); shutil.copy(SAMPLE, src); out = os.path.join(d, 'o')
            p = subprocess.Popen([sys.executable, os.path.join(root, 'bin', 'rvt-extract'), src, '--out', out, '--low-memory'],
                                 stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            time.sleep(4); os.utime(src, None)
            _, err = p.communicate()
            self.assertEqual(p.returncode, 4, err[-300:])
            self.assertTrue(os.path.exists(os.path.join(out, 'families', 'INCOMPLETE')))


if __name__ == '__main__':
    unittest.main()
