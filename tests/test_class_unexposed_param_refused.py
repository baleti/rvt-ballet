"""Stored built-in values that Revit does not show on that class must not be written (accepted edit with no effect). Revit 2026 readback
census (c3x-opusjudge 244, Autodesk Structural 2026): PropertySetLibrary values, material structural leftovers (Bending on MaterialElem 23),
span-direction / beam-system tag extents, SpotElevation 'Leader' (stored 1, Revit shows No), LeaderStyle 'Heavy End Pen Weight' (stored 1,
Revit shows 7). The same names stay editable where Revit shows them (PropertySetElement 246091, MaterialElem Cost, LeaderStyle Tick Size).
The guard decides before any byte is written; one loaded model for speed. Autodesk sample, local corpus; skipped when absent."""
import os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'
F = os.path.expanduser('~/rvt-research/corpus/2026/55_Snowdon_Towers_Sample_Structural.rvt')
REFUSE = [(246120, 'Bending', 'Double', 1.0), (23, 'Bending', 'Double', 1.0), (687901, 'Top', 'Double', 0.5), (870669, 'Left', 'Double', 0.2),
          (869845, 'Leader', 'Int', 0), (267, 'Heavy End Pen Weight', 'Int', 0)]
ALLOW = [(246091, 'Shear strength modification', 'Double', 0.5), (23, 'Cost', 'Double', 12.0), (267, 'Tick Size', 'Double', 0.01)]
class T(unittest.TestCase):
    def test_guard(self):
        if not os.path.exists(F): self.skipTest('sample not present')
        from rvtballet import edit
        for p in (edit.EL, edit.WL, os.path.expanduser('~/rvt-research')):
            if p not in sys.path: sys.path.insert(0, p)
        os.environ.setdefault('RVT_GEOM', '1'); import rvtedit
        ed = rvtedit.Edit(F)
        if not hasattr(ed, 'src'): ed.src = open(F, 'rb').read()
        for e, p, k, v in REFUSE:
            with self.subTest(refuse=(e, p)):
                with self.assertRaises(edit.EditError) as cm: edit._set_num_by_pid(ed, edit.validate_op({'op': 'set_num', 'eid': e, 'param': p, 'kind': k, 'value': v}))
                self.assertIn('does not show this stored value', str(cm.exception))
        for e, p, k, v in ALLOW:
            with self.subTest(allow=(e, p)): edit._set_num_by_pid(ed, edit.validate_op({'op': 'set_num', 'eid': e, 'param': p, 'kind': k, 'value': v}))
H = os.path.expanduser('~/rvt-research/corpus/2026/54_Snowdon_Towers_Sample_HVAC.rvt')
class TH(unittest.TestCase):
    def test_hvac(self):      # c3x-opusjudge 245: room heat gain / specified loads shown from the space type, material Lightweight not exposed
        if not os.path.exists(H): self.skipTest('sample not present')
        from rvtballet import edit
        for p in (edit.EL, edit.WL, os.path.expanduser('~/rvt-research')):
            if p not in sys.path: sys.path.insert(0, p)
        os.environ.setdefault('RVT_GEOM', '1'); import rvtedit
        ed = rvtedit.Edit(H)
        if not hasattr(ed, 'src'): ed.src = open(H, 'rb').read()
        for e, p, k, v in ((1410856, 'Specified Lighting Load', 'Double', 10.0), (1410856, 'Sensible Heat Gain per person', 'Double', 1.0), (18435, 'Lightweight', 'Int', 1)):
            with self.subTest(refuse=(e, p)):
                with self.assertRaises(edit.EditError) as cm: edit._set_num_by_pid(ed, edit.validate_op({'op': 'set_num', 'eid': e, 'param': p, 'kind': k, 'value': v}))
                self.assertIn('does not show this stored value', str(cm.exception))
R23 = os.path.expanduser('~/rvt-research/corpus/2023/36_rst_basic_sample_project.rvt')
def _ed(path):
    from rvtballet import edit
    for p in (edit.EL, edit.WL, os.path.expanduser('~/rvt-research')):
        if p not in sys.path: sys.path.insert(0, p)
    os.environ.setdefault('RVT_GEOM', '1'); import rvtedit
    ed = rvtedit.Edit(path)
    if not hasattr(ed, 'src'): ed.src = open(path, 'rb').read()
    return edit, ed
class T23(unittest.TestCase):
    def test_internal_dimstyle_and_asset(self):      # c3x-opusjudge 250: Revit 2023 readback census of rst_basic 2023
        if not os.path.exists(R23) or not os.path.exists(F): self.skipTest('sample not present')
        os.environ['RVTBALLET_PRE2024_OPS'] = '1'
        edit, ed = _ed(R23)
        for e, p, v in ((288, 'Width Factor', 1.5), (174475, 'Shear perpendicular to grain', 800.0)):
            with self.subTest(refuse=(e, p)):
                with self.assertRaises(edit.EditError) as cm: edit._set_num_by_pid(ed, edit.validate_op({'op': 'set_num', 'eid': e, 'param': p, 'kind': 'Double', 'value': v}))
                self.assertRegex(str(cm.exception), 'internal dimension styles|does not show this stored value')
        edit._set_num_by_pid(ed, edit.validate_op({'op': 'set_num', 'eid': 174475, 'param': 'Bending', 'kind': 'Double', 'value': 26517601.0}))      # shown by Revit: still editable
        edit, ed = _ed(F)
        with self.assertRaises(edit.EditError): edit._set_num_by_pid(ed, edit.validate_op({'op': 'set_num', 'eid': 865839, 'param': 'Width Factor', 'kind': 'Double', 'value': 1.5}))      # 2026 SecretInternalLinAngDimStyle
if __name__ == '__main__': unittest.main()
