"""c4x-opusyears 166: TYPE_RENAME_CLASSES allows SymbolInfo.m_name renames of SysMullionFamSym, FamSymSurrogate and Family, but the duplicate-name
check only covered FamilySymbol, so a rename onto a sibling's name was accepted (Revit does not allow duplicate type or family names).
Autodesk 2021 Construction template: Family 113465 'M_Reveal-Brick Course' -> 'M_Metal Deck' (Family 113693) and FamSymSurrogate 285739
'with Sill' -> 'Picture Frame' (285738, same category) and mullion type 407 -> 'Circular Mullion 1' (411) are refused; fresh names and the own name pass. Fails without the check."""
import os, sys, types, unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from rvtballet import edit
S = os.path.expanduser('~/rvt-research/corpus/2021/62_Construction-DefaultMetric.rte')
CLS = {113465: 'Family', 113693: 'Family', 285739: 'FamSymSurrogate', 285738: 'FamSymSurrogate', 407: 'SysMullionFamSym'}
ED = types.SimpleNamespace(g=types.SimpleNamespace(e=types.SimpleNamespace(trace=lambda e: (None, None, {'class': CLS[e]}, []))))
mk = lambda e, v: {'op': 'set_string', 'eid': e, 'field': 'SymbolInfo.m_name', 'value': v}


@unittest.skipUnless(os.path.exists(S), 'sample absent')
class T(unittest.TestCase):
    def test_sibling_refused(self):
        chk = getattr(edit, '_check_typeclass_name_unique', None)
        self.assertIsNotNone(chk, 'no duplicate-name check for Family / FamSymSurrogate / SysMullionFamSym renames')
        for e, v in ((113465, 'M_Metal Deck'), (113465, 'm_metal deck'), (285739, 'Picture Frame'), (285739, 'PICTURE FRAME '), (407, 'Circular Mullion 1')):
            with self.assertRaises(edit.EditError, msg=(e, v)): chk(ED, S, mk(e, v))

    def test_fresh_and_own_pass(self):
        chk = edit._check_typeclass_name_unique
        for e, v in ((113465, 'C4X fresh family'), (113465, 'M_Reveal-Brick Course'), (285739, 'C4X fresh type'), (407, '50 x 150mm c5x')):      # 407 '50 x 150mm c5x' = the VM-PASS rename j46 (2021-2023); own name      # own name 'with Sill' is also used by surrogate 285754 (another family, same category): the conservative check refuses it, intended
            chk(ED, S, mk(e, v))


if __name__ == '__main__': unittest.main()
