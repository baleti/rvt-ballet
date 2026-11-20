"""Every extracted rfa under out/all/<year>/families is listed in that year's manifest.json as status 'written' and every
written row has its file (local lift outputs; skipped when absent). Autodesk-sample lifts only."""
import glob, json, os, unittest
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
YEARS = [d for d in sorted(glob.glob(os.path.join(ROOT, 'out', 'all', '20??'))) if os.path.exists(os.path.join(d, 'manifest.json'))]


@unittest.skipUnless(YEARS, 'no local out/all lift outputs')
class ManifestConsistency(unittest.TestCase):
    def test_files_and_rows_agree(self):
        for d in YEARS:
            m = json.load(open(os.path.join(d, 'manifest.json')))
            listed = {f['rfa']['file'] for f in m['families'] if f.get('rfa', {}).get('status') == 'written'}
            files = {os.path.relpath(p, d) for p in glob.glob(os.path.join(d, 'families', '**', '*.rfa'), recursive=True)}
            self.assertEqual(files - listed, set(), d + ': rfa on disk not in manifest')
            self.assertEqual(listed - files, set(), d + ': manifest row without file')


if __name__ == '__main__':
    unittest.main()
