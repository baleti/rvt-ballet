"""A Double stored on a dimension style but not shown by Revit for that style kind must not be written: Autodesk Structural 2026 radial
DimensionType 19034 stores 'Witness Line Gap to Element', the writer accepted 0 and 100, and Revit 2026 (VM judge1) reports the parameter
missing (control and output): an accepted edit with no effect (c3x-opusjudge 242/243). The same parameter family on the linear style 578740
(Witness Line Length) is exposed and still editable; the input stays byte-identical. Autodesk sample, local corpus; skipped when absent."""
import os, sys, hashlib, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'
F = os.path.expanduser('~/rvt-research/corpus/2026/55_Snowdon_Towers_Sample_Structural.rvt')
class T(unittest.TestCase):
    def test_guard(self):
        if not os.path.exists(F): self.skipTest('sample not present')
        from rvtballet import edit
        buf = open(F, 'rb').read(); h0 = hashlib.sha256(buf).hexdigest()
        with self.assertRaises(edit.EditError) as cm:
            edit.apply(buf, [edit.validate_op({'op': 'set_num', 'eid': 19034, 'param': 'Witness Line Gap to Element', 'kind': 'Double', 'value': 0.0})])
        self.assertIn('does not show it', str(cm.exception))
        for e, p in ((11807, 'Text Offset'), (578740, 'Center Mark Size')):      # spot elevation: Text Offset hidden; linear: Center Mark Size hidden (census)
            with self.assertRaises(edit.EditError): edit.apply(buf, [edit.validate_op({'op': 'set_num', 'eid': e, 'param': p, 'kind': 'Double', 'value': 0.01})])
        out = edit.apply(buf, [edit.validate_op({'op': 'set_num', 'eid': 578740, 'param': 'Witness Line Length', 'kind': 'Double', 'value': 0.0})])
        self.assertNotEqual(out, buf)
        self.assertEqual(hashlib.sha256(open(F, 'rb').read()).hexdigest(), h0)
if __name__ == '__main__': unittest.main()
