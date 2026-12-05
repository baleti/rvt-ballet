"""A 2024 file whose year field is edited to 2025 (build-stamp gap 2 hides it) is refused; genuine 2024 and 2026 files are not (Autodesk template, skipped if absent)."""
import glob, os, shutil, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from savegate import adapters as A
S24 = (glob.glob(os.path.expanduser('~/rvt-research/corpus/2024/69_*.rte')) or [None])[0]
S26 = (glob.glob(os.path.expanduser('~/rvt-research/corpus/2026/*.rte')) or [None])[0]
def relabel(src, old, new):
    import olefile
    d = tempfile.mkdtemp(); p = os.path.join(d, 'x.rvt'); shutil.copy(src, p)
    o = olefile.OleFileIO(p, write_mode=True); b = o.openstream('BasicFileInfo').read()
    o.write_stream('BasicFileInfo', b.replace(old.encode('utf-16-le'), new.encode('utf-16-le'), 1)); o.close()
    return open(p, 'rb').read()
@unittest.skipUnless(S24 and S26, 'corpus absent')
class YearLayout(unittest.TestCase):
    def test_genuine_pass(self):
        for f in (S24, S26): self.assertIsNotNone(A.RvtAdapter().sniff(open(f, 'rb').read()))
    def test_2024_relabelled_2025_refused(self):
        with self.assertRaises(A.UnsupportedVersion): A.RvtAdapter().sniff(relabel(S24, '2024', '2025'))
    def test_2026_relabelled_2024_refused(self):
        with self.assertRaises(A.UnsupportedVersion): A.RvtAdapter().sniff(relabel(S26, '2026', '2024'))
if __name__ == '__main__': unittest.main()
