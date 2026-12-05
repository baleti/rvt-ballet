import json, os, glob, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MANS = sorted(glob.glob(os.path.join(ROOT, 'out', 'all', '*', 'manifest.json')))


@unittest.skipUnless(MANS, 'needs out/all/<year>/manifest.json (local lifts)')
class ZeroTypeFamilies(unittest.TestCase):
    def test_family_with_no_types_and_no_parameters_still_has_a_valid_file(self):
        seen = 0
        for m in MANS:
            d = os.path.dirname(m)
            for f in json.load(open(m))['families']:
                r = f.get('rfa') or {}
                if f['types'] or f['parameters'] or r.get('status') in (None, 'no_embedded_doc'):
                    continue
                seen += 1
                self.assertEqual(r.get('status'), 'written', (d, f['name'], r))
                p = os.path.join(d, r['file'])
                self.assertTrue(os.path.getsize(p) > 4096, p)   # Revit 2024/2026 opened all of these (full resave runs)
        self.assertGreater(seen, 0)


if __name__ == '__main__':
    unittest.main()
