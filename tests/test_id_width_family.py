"""Element id width on 2024+ FAMILIES (c3x-opusjudge 262, 2026-11-29).

Autodesk sample families 2024/2025/2026 end Global/ElemTable with a 600-byte trailer after the 40-byte rows (projects: < 32 bytes),
so the old rule '8 if remainder < 32 else 4' said 4. With W=4 the record walker found 2 records per partition: the frame model
refused a valid Comments SAVE! on the 2026 family, and the frame/terminator checks were blind on every 2024+ family.
Expected: 8 for the 2024-2026 families and 2024+ projects, 4 for 2016-2023 files. Autodesk samples only; skips if absent."""
import os, sys, glob, unittest
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, '..', 'tools'))
sys.path.insert(0, os.path.expanduser('~/rvt-research/write-lab'))
SAM = os.path.expanduser('~/rvt-samples'); COR = os.path.expanduser('~/rvt-research/corpus')


def cases():
    out = []
    for y in range(2016, 2027):
        out += [(f, 8 if y >= 2024 else 4) for f in glob.glob('%s/rac*sample*family-%d.rfa' % (SAM, y))]
    for y in (2023, 2024):
        out += [(p, 8 if y >= 2024 else 4) for p in sorted(glob.glob('%s/%d/*.rvt' % (COR, y)))[:1]]
    return out


class T(unittest.TestCase):
    def test_width(self):
        C = cases()
        if not any(w == 8 and f.endswith('.rfa') for f, w in C): self.skipTest('Autodesk 2024+ sample families not present')
        import cfb, rvt_frames_regen as fr, rvt_terminator_check as tc
        for f, w in C:
            S = cfb.CFB(open(f, 'rb').read()).streams()
            with self.subTest(f=os.path.basename(f)):
                self.assertEqual(fr.id_width(S), w)
                self.assertEqual(tc.id_width(S), w)


if __name__ == '__main__':
    unittest.main()
