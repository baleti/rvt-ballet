"""c7x-opusyears 2026-11-24: a type rename (SymbolInfo.m_name) is accepted only on Revit-verified type classes. j76: renaming arrowhead LeaderStyle 234
on the Autodesk 2020 rst_basic sample saved, but Revit renames the dependent GStyleElem 236 too (VM judge FAIL). Fails without the class guard (the edit is
accepted); the FamilySymbol rename on the same file (975202) must still be accepted."""
import os, sys, glob, unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path[:0] = [os.path.expanduser(p) for p in ('~/rvt-research', '~/rvt-research/write-lab')]
F = (glob.glob(os.path.expanduser('~/rvt-research/corpus/2020/*rst_basic*.rvt')) or [''])[0]


@unittest.skipUnless(F, 'Autodesk 2020 rst_basic sample absent')
class T(unittest.TestCase):
    def setUp(self):
        os.environ.update(RVTBALLET_EDIT_BACKEND='rvtedit', RVTBALLET_PRE2024_OPS='1'); os.environ.pop('RVTBALLET_TYPERENAME_ANY', None)

    def _add(self, eid, v):
        from rvtballet import save, edit
        ss = save.SaveSessions()
        try: save.add_edit(ss, 'm', F, edit.validate_op({'op': 'set_string', 'eid': eid, 'field': 'SymbolInfo.m_name', 'value': v}))
        finally: [d.close() for d in ss.docs.values()]

    def test_leaderstyle_refused(self):
        from rvtballet import edit
        with self.assertRaises(edit.EditError) as c: self._add(234, 'Arrow 30 Degree c7x')
        self.assertIn('LeaderStyle', str(c.exception))

    def test_familysymbol_accepted(self):
        self._add(975202, 'Standard c7x')


if __name__ == '__main__': unittest.main()
