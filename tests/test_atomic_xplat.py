"""Cross-OS atomic write regression (synthetic bytes; runs for real on windows-latest and macos in CI).
Original is either fully old or fully new, never torn; no temp left behind; names with unicode/spaces/long components; read-only flag kept; transient sharing violations retried."""
import os, sys, stat, tempfile, shutil, unittest
from unittest import mock
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from savegate import atomic as A

OLD = bytes(range(256)) * 40; NEW = bytes(reversed(range(256))) * 41

class T(unittest.TestCase):
    def setUp(self): self.d = tempfile.mkdtemp(); self.addCleanup(shutil.rmtree, self.d, True)
    def mk(self, *parts, data=OLD):
        p = os.path.join(self.d, *parts); os.makedirs(os.path.dirname(p), exist_ok=True); open(A.long_path(p), 'wb').write(data); return p
    def save(self, p, data=NEW):
        t = A.write_temp(p, data); A.commit_temp(t, p, copy_mode_from=p)
    def temps(self, p): return [x for x in os.listdir(os.path.dirname(p)) if x.endswith('.sgtmp')]

    def test_names(self):
        for n in ('plain.dwg', 'Ünïcödé Zeichnung 日本語.dwg', 'with space  .and.dots.rvt', 'x' * 120 + '.dwg'):
            p = self.mk('sub dir é', n); self.save(p)
            self.assertEqual(open(A.long_path(p), 'rb').read(), NEW); self.assertEqual(self.temps(p), [])

    def test_deep_path(self):
        p = self.mk(*(['d' * 40] * 6 + ['deep.dwg'])); self.assertGreater(len(os.path.abspath(p)), 250)
        self.save(p); self.assertEqual(open(A.long_path(p), 'rb').read(), NEW); self.assertEqual(self.temps(p), [])

    def test_readonly_kept(self):
        p = self.mk('ro.dwg'); os.chmod(p, stat.S_IREAD)
        t = A.write_temp(p, NEW); A.commit_temp(t, p, copy_mode_from=p, keep_readonly=True)
        self.assertEqual(open(p, 'rb').read(), NEW); self.assertTrue(A.is_readonly(p)); os.chmod(p, stat.S_IWRITE)

    def test_failed_replace_leaves_original(self):
        p = self.mk('a.dwg'); t = A.write_temp(p, NEW)
        with mock.patch('os.replace', side_effect=OSError(5, 'disk')):
            with self.assertRaises(OSError): A.commit_temp(t, p)
        self.assertEqual(open(p, 'rb').read(), OLD)
        self.assertEqual(A.sweep_own_temps(p), 1); self.assertEqual(self.temps(p), [])

    def test_transient_sharing_violation(self):
        p = self.mk('b.dwg'); n = []; real = os.replace
        def flaky(a, b):
            n.append(1)
            if len(n) < 4: raise PermissionError(13, 'in use')
            return real(a, b)
        with mock.patch.object(A, '_WIN', True), mock.patch('os.replace', flaky), mock.patch('time.sleep'):
            t = A.write_temp(p, NEW); A.replace_retry(t, p)
        self.assertEqual(len(n), 4); self.assertEqual(open(p, 'rb').read(), NEW)

    def test_open_reader_does_not_see_torn_file(self):
        p = self.mk('c.dwg'); seen = []
        t = A.write_temp(p, NEW)
        seen.append(open(p, 'rb').read())            # before the rename: all old
        A.commit_temp(t, p); seen.append(open(p, 'rb').read())
        self.assertEqual(seen, [OLD, NEW])
if __name__ == '__main__': unittest.main()


class LockKey(unittest.TestCase):
    def test_spellings_share_one_lock_on_case_insensitive_platforms(self):
        from savegate import guard
        names = ['Plan.dwg', 'PLAN.DWG', 'plan.dwg', 'Café.dwg', 'Café.dwg', 'CAFÉ.DWG']
        for plat_ in ('win32', 'darwin'):
            with mock.patch.object(guard.sys, 'platform', plat_):
                ks = [guard._lock_path('/x/' + n) for n in names]
            self.assertEqual(ks[:3], [ks[0]] * 3); self.assertEqual(ks[3:], [ks[3]] * 3)
        with mock.patch.object(guard.sys, 'platform', 'linux'):
            self.assertNotEqual(guard._lock_path('/x/Plan.dwg'), guard._lock_path('/x/plan.dwg'))      # case-sensitive FS: distinct files
