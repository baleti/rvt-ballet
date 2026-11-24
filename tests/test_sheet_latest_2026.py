"""Sheet ADD Global/Latest grammar of Revit 2026 (c4x-opusadds 2026-11-24). Witness: Revit 2026 ViewSheet.Create on vendor Snowdon HVAC 2026
in the offline VM (wit26hvacsheet: A.rvt = same file saved by Revit, sheet.rvt = with the new sheet; new DBViewDrafting 1545680, DBDrawing 1545683).
Differences to the 2024 grammar: the sheet registry lists 68 of the 70 DBDrawing ids (two non-sheet drawings left out), and the next-number counter
is the string tagged 0x6a 7a e1 ff ('M001'), rewritten to Revit's choice 'M003' (successor stepped past the used 'M002').
patch(..., used=sheet numbers) must reproduce Revit's Latest BYTE-EQUAL (the 2024 grammar raised 'registry not unique'). Local-only witness."""
import os, sys, unittest
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, '..', 'tools'), os.path.join(HERE, '..'), os.path.expanduser('~/rvt-research/write-lab'), os.path.expanduser('~/rvt-research')]
W = os.path.expanduser('~/c1x-opusadds-work/wit26hvacsheet')
@unittest.skipUnless(all(os.path.exists(os.path.join(W, n)) for n in ('A.rvt', 'sheet.rvt')), 'no Revit 2026 sheet witness pair')
class T(unittest.TestCase):
    def test_byte_equal(self):
        os.environ['RVT_GEOM'] = '1'
        import adiff, rvt_geometry as G, rvt_sheet_latest_patch as SP, rvtballet.fastquery as FQ
        A, B = os.path.join(W, 'A.rvt'), os.path.join(W, 'sheet.rvt'); raw = adiff.graw(A, 'Global/Latest'); ix = G.file_geometry_index(A)
        used = {x['number'] for x in FQ.sheets(A)}
        with self.assertRaises(AssertionError): SP._patch(raw, ix, 1545680, 1545683)
        self.assertEqual(SP.patch(raw, ix, 1545680, 1545683, used=used), adiff.graw(B, 'Global/Latest'))
        self.assertEqual(SP.next_number('M001', used), 'M003')
    def test_next_number_steps_and_exhausts(self):
        import rvt_sheet_latest_patch as SP
        self.assertEqual(SP.next_number('A009', {'A010', 'A011'}), 'A012')
        with self.assertRaises(AssertionError): SP.next_number('A998', {'A999'})
if __name__ == '__main__': unittest.main()
