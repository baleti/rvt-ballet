"""Per-type parameter ids of 8-byte-id years (2024+): the Family record of a lifted family must equal Revit's own EditFamily+SaveAs Family record.
Before the fix the -1 ElementId sentinel was compared as 32 bit, so no type value entry of a 2024-2026 family was remapped to the family document's parameter ids
(000_BreakLine_Pipe, Snowdon Structural 2024: 46 differing bytes, Area of a placed instance changed after overwrite-load). Local only: needs the Autodesk sample and a Revit-saved witness."""
import os, sys, struct, subprocess, tempfile, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SAMPLE = os.path.expanduser('~/rvt-research/corpus/2024/43_Snowdon_Towers_Sample_Structural.rvt')
WIT = os.path.join(ROOT, 'out', 'witness', '2024_Structural_000_BreakLine_Pipe.revit.rfa')


def family_record(path):
    sys.path.insert(0, ROOT); sys.path.insert(0, os.path.join(ROOT, 'tools')); sys.path.insert(0, os.path.expanduser('~/rvt-research'))
    import olefile, rvt2text as T
    from rvtx import partition as PT
    o = olefile.OleFileIO(path); pn = [y for y in ['/'.join(e) for e in o.listdir(streams=True)] if y.startswith('Partitions/')][0]
    d = PT.parse_joined(T.joined(o.openstream(pn).read()), 8)[0]
    return {i: b for i, b, _s in d['R'] if i != (1 << 64) - 1 and len(b) > 20000}


@unittest.skipUnless(os.path.exists(SAMPLE) and os.path.exists(WIT), 'needs the local 2024 Snowdon Structural sample and the Revit-saved witness')
class ParamRemapW8(unittest.TestCase):
    def test_family_record_equals_revits_own_save(self):
        with tempfile.TemporaryDirectory() as td:
            subprocess.run([sys.executable, os.path.join(ROOT, 'bin', 'rvt-extract'), SAMPLE, '--out', td, '--only', 'families', '--match', '000_BreakLine_Pipe'],
                           check=True, env=dict(os.environ, RVT_CORE_NOCACHE='1'), capture_output=True, timeout=900)
            got = [os.path.join(dp, f) for dp, _d, fs in os.walk(td) for f in fs if f == '000_BreakLine_Pipe.rfa']
            self.assertEqual(len(got), 1)
            a, b = family_record(WIT), family_record(got[0])
            self.assertEqual(set(a), set(b))
            for i in a:
                self.assertEqual(a[i], b[i], 'Family record %d differs from Revit\'s own save' % i)


if __name__ == '__main__':
    unittest.main()
