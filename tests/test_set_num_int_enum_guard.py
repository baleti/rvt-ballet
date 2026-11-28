"""Built-in Int parameters that are choice lists with Revit-internal codes (Rafter Cut stores 33615 on the roofs of the Autodesk Facades 2026
sample) must not be written with an unmeasured value: set_num 0 is refused, the 0/1 toggle 'Rafter or Truss' (old 0) still works, and the input
stays byte-identical. Autodesk sample, local corpus; skipped when absent."""
import os, sys, hashlib, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'; os.environ.pop('RVTBALLET_INT_UNMEASURED', None)
F = os.path.expanduser('~/rvt-research/corpus/2026/58_Snowdon_Towers_Sample_Facades.rvt')
class T(unittest.TestCase):
    def test_guard(self):
        if not os.path.exists(F): self.skipTest('sample not present')
        from rvtballet import edit
        buf = open(F, 'rb').read(); h0 = hashlib.sha256(buf).hexdigest()
        with self.assertRaises(edit.EditError) as cm:
            edit.apply(buf, [edit.validate_op({'op': 'set_num', 'eid': 1247078, 'param': 'Rafter Cut', 'kind': 'Int', 'value': 0})])
        self.assertIn('choice list', str(cm.exception))
        out = edit.apply(buf, [edit.validate_op({'op': 'set_num', 'eid': 1247078, 'param': 'Rafter or Truss', 'kind': 'Int', 'value': 1})])
        self.assertNotEqual(out, buf)
        self.assertEqual(hashlib.sha256(open(F, 'rb').read()).hexdigest(), h0)
if __name__ == '__main__': unittest.main()
