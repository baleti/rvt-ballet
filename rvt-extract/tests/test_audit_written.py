import glob, os, shutil, sys, tempfile, unittest
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
SRC = sorted(glob.glob(os.path.join(ROOT, 'out', 'all', '2024', 'families', '*', '*.rfa')))[:1]


@unittest.skipUnless(SRC, 'needs out/all/2024 public-sample rfa')
class T(unittest.TestCase):
    def test_damaged_written_rfa_marked_known_bad(self):
        import olefile
        from rvtx import cli
        with tempfile.TemporaryDirectory() as d:
            good, bad = os.path.join(d, 'g.rfa'), os.path.join(d, 'b.rfa')
            shutil.copy(SRC[0], good); shutil.copy(SRC[0], bad)
            o = olefile.OleFileIO(bad, write_mode=True)
            b = bytearray(o.openstream('Global/ElemTable').read()); b[len(b) // 2] ^= 0x40
            o.write_stream('Global/ElemTable', bytes(b)); o.close()
            fams = [{'rfa': {'status': 'written', 'file': 'g.rfa'}}, {'rfa': {'status': 'written', 'file': 'b.rfa'}}, {'rfa': {'status': 'error'}}]
            cli._audit_written(d, fams)
            self.assertNotIn('known_bad', fams[0]['rfa'])
            self.assertIn('offline audit', fams[1]['rfa']['known_bad'])
            self.assertTrue(fams[1]['rfa']['audit_findings'])
            self.assertEqual(cli.known_bad_files(fams), ['b.rfa'])

    def test_formats_latest_flip_marked_known_bad_in_run(self):
        # Formats/Latest is ~47% of a small rfa and has no CRC; the single-file audit cannot see a flip there, the run-level sibling check must
        import olefile
        from rvtx import cli
        with tempfile.TemporaryDirectory() as d:
            names = ['a.rfa', 'b.rfa', 'c.rfa']
            for n in names: shutil.copy(SRC[0], os.path.join(d, n))
            o = olefile.OleFileIO(os.path.join(d, 'c.rfa'), write_mode=True)
            b = bytearray(o.openstream('Formats/Latest').read()); b[5000] ^= 0x40
            o.write_stream('Formats/Latest', bytes(b)); o.close()
            fams = [{'rfa': {'status': 'written', 'file': n}} for n in names]
            cli._audit_written(d, fams)
            self.assertEqual(cli.known_bad_files(fams), ['c.rfa'])
