"""c4x-opusyears 147 (defence in depth on opt-in type ops): a derived FamilySymbol (FamilySymbol.m_masterId = master) stores its OWN copy of the
master's NamedParam values (Autodesk 2020 Residential: 4/4 master/derived pairs carry 9-15 identical copies). set_type_num / set_type_eid wrote only
the master, so a derived copy would keep the old value. On the public samples every master with derived symbols is also placed (2020 Residential 59,
2021 Arch_Link 40, 2024/2026 Snowdon HVAC 16 each: all used), so the placed-type guard (item 120) already refuses them, and the two-step route
(delete the last instance, then edit) is blocked by the delete guards (2020 FI delete year gate; 2024 HVAC 1379181 hosted). The new refusal is reached
when the placed guard is lifted (RVTBALLET_TYPENUM_PLACED=1, research): it then still refuses unless RVTBALLET_TYPEPARAM_DERIVED=1.
Fails before the guard (the master edit was accepted with only the placed override)."""
import os, sys, glob, unittest
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, R)
HV = (glob.glob(os.path.expanduser('~/rvt-research/corpus/2024/*Snowdon*HVAC*.rvt')) or [''])[0]
ENV = {'RVTBALLET_EDIT_BACKEND': 'rvtedit', 'RVTBALLET_ENABLE_TYPEPARAM': '1', 'RVTBALLET_TYPENUM_PLACED': '1'}


class T(unittest.TestCase):
    def setUp(self):
        self._old = {k: os.environ.get(k) for k in list(ENV) + ['RVTBALLET_TYPEPARAM_DERIVED', 'RVTBALLET_TYPEPARAM_REFS']}
        os.environ.update(ENV); os.environ.pop('RVTBALLET_TYPEPARAM_DERIVED', None); os.environ.pop('RVTBALLET_TYPEPARAM_REFS', None)

    def tearDown(self):
        for k, v in self._old.items():
            if v is None: os.environ.pop(k, None)
            else: os.environ[k] = v

    def _apply(self):
        from rvtballet import edit
        try: edit.apply_full(open(HV, 'rb').read(), [edit.validate_op({'op': 'set_type_num', 'eid': 1379030, 'param': 'Slot Width', 'value': 0.2})]); return 'ACCEPTED'
        except edit.EditError as x: return 'REFUSED ' + str(x)

    @unittest.skipUnless(os.path.exists(HV), 'Snowdon HVAC 2024 sample absent')
    def test_master_with_derived_symbol_refused_even_with_placed_override(self):
        r = self._apply()      # 1379030 has derived symbol 1530089 (empty name, same NamedParam copies)
        self.assertIn('derived symbol', r)
        self.assertIn('1530089', r)
        os.environ.update(RVTBALLET_TYPEPARAM_DERIVED='1', RVTBALLET_TYPEPARAM_REFS='1')      # 149 referrer guard measured separately
        self.assertEqual(self._apply(), 'ACCEPTED')


if __name__ == '__main__': unittest.main()
