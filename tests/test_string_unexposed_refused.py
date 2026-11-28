"""set_string on stored text that Revit does not show must be refused (accepted edit with no effect). Revit 2026 readback census of 177 stored
strings, one element per class (c3x-opusjudge 247, Autodesk Structural 2026): PropertySetLibrary strings and material Subclass/Grade/Species
are 'parameter missing'; StairsType Assembly Description stores 'Stair Construction' but Revit shows '' (read-only, from the Assembly Code
table). Strings Revit does show stay editable (material Comments, room Name, Project Name). One loaded model; the guard decides before any
byte is written. Autodesk sample, local corpus; skipped when absent."""
import os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'
F = os.path.expanduser('~/rvt-research/corpus/2026/55_Snowdon_Towers_Sample_Structural.rvt')
REFUSE = [(246120, 'Description'), (23, 'Grade'), (23, 'Species'), (23, 'Subclass'), (253391, 'Assembly Description')]
ALLOW = [(23, 'Comments'), (583143, 'Name'), (33738, 'Project Name')]
class T(unittest.TestCase):
    def test_guard(self):
        if not os.path.exists(F): self.skipTest('sample not present')
        from rvtballet import edit
        for p in (edit.EL, edit.WL, os.path.expanduser('~/rvt-research')):
            if p not in sys.path: sys.path.insert(0, p)
        os.environ.setdefault('RVT_GEOM', '1'); import rvtedit
        ed = rvtedit.Edit(F)
        if not hasattr(ed, 'src'): ed.src = open(F, 'rb').read()
        for e, p in REFUSE:
            with self.subTest(refuse=(e, p)):
                with self.assertRaises(edit.EditError) as cm: edit._set_string_by_pid(ed, edit.validate_op({'op': 'set_string', 'eid': e, 'param': p, 'value': 'c3x'}))
                self.assertIn('does not show this stored text', str(cm.exception))
        for e, p in ALLOW:
            with self.subTest(allow=(e, p)): edit._set_string_by_pid(ed, edit.validate_op({'op': 'set_string', 'eid': e, 'param': p, 'value': 'c3x'}))
H = os.path.expanduser('~/rvt-research/corpus/2026/54_Snowdon_Towers_Sample_HVAC.rvt')
class TH(unittest.TestCase):
    def test_default_zone(self):      # c3x-opusjudge 248: default zone stores Name '0', Revit shows 'Default'
        if not os.path.exists(H): self.skipTest('sample not present')
        from rvtballet import edit
        for p in (edit.EL, edit.WL, os.path.expanduser('~/rvt-research')):
            if p not in sys.path: sys.path.insert(0, p)
        os.environ.setdefault('RVT_GEOM', '1'); import rvtedit
        ed = rvtedit.Edit(H)
        if not hasattr(ed, 'src'): ed.src = open(H, 'rb').read()
        with self.assertRaises(edit.EditError) as cm: edit._set_string_by_pid(ed, edit.validate_op({'op': 'set_string', 'eid': 378251, 'param': 'Name', 'value': 'c3x'}))
        self.assertIn('does not show this stored text', str(cm.exception))
if __name__ == '__main__': unittest.main()
