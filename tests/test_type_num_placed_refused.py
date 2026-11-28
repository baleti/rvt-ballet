"""c4x-opusyears 120 (semantic ESCAPE on an opt-in op): set_type_num on a PLACED type was accepted and saved, but Revit does not regenerate the
instances from the stored type value: Revit VM, Autodesk Snowdon Structural 2024, column type 605926 h 2 -> 3, placed instance 606069 kept its old
volume and element hash (c4x-rvtdiff 2026-11-16 ledger FAIL). The writer now refuses a type number edit when any element uses the type (or a symbol
derived from it). Note: HVAC 2024 symbol 1379030 (Slot Width, earlier VM PASS rows said 'no placed instance') IS placed: air terminal 1379181
uses it, so it is refused too; RVTBALLET_TYPENUM_PLACED=1 lifts the guard (research only). Fails before the guard (the placed edits were accepted)."""
import os, sys, glob, unittest
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, R)
ST = (glob.glob(os.path.expanduser('~/rvt-research/corpus/2024/*Snowdon*Structural*.rvt')) or [''])[0]
HV = (glob.glob(os.path.expanduser('~/rvt-research/corpus/2024/*Snowdon*HVAC*.rvt')) or [''])[0]
ENV = {'RVTBALLET_EDIT_BACKEND': 'rvtedit', 'RVTBALLET_ENABLE_TYPEPARAM': '1'}


class T(unittest.TestCase):
    def setUp(self):
        self._old = {k: os.environ.get(k) for k in list(ENV) + ['RVTBALLET_TYPENUM_PLACED', 'RVTBALLET_TYPEPARAM_DERIVED', 'RVTBALLET_TYPEPARAM_REFS']}
        os.environ.update(ENV); os.environ.pop('RVTBALLET_TYPENUM_PLACED', None)

    def tearDown(self):
        for k, v in self._old.items():
            if v is None: os.environ.pop(k, None)
            else: os.environ[k] = v

    def _apply(self, f, eid, pid=None, param=None, value=None):
        from rvtballet import edit
        op = {'op': 'set_type_num', 'eid': eid, 'value': value}
        if pid is not None: op['pid'] = pid
        else: op['param'] = param
        try: edit.apply_full(open(f, 'rb').read(), [edit.validate_op(op)]); return 'ACCEPTED'
        except edit.EditError as x: return 'REFUSED ' + str(x)

    @unittest.skipUnless(os.path.exists(ST), 'Structural 2024 sample absent')
    def test_placed_column_type_refused(self):
        r = self._apply(ST, 605926, param='h', value=3.0)
        self.assertIn('is used by', r)
        self.assertIn('placed element', r)

    @unittest.skipUnless(os.path.exists(HV), 'HVAC 2024 sample absent')
    def test_placed_air_terminal_type_refused_unless_overridden(self):
        self.assertIn('is used by 1 placed element', self._apply(HV, 1379030, param='Slot Width', value=0.2))
        os.environ.update(RVTBALLET_TYPENUM_PLACED='1', RVTBALLET_TYPEPARAM_DERIVED='1', RVTBALLET_TYPEPARAM_REFS='1')      # 147/149: 1379030 also has a derived symbol (1530089) and referrers
        self.assertEqual(self._apply(HV, 1379030, param='Slot Width', value=0.2), 'ACCEPTED')


    def test_placed_types_refused_2025_2026(self):      # c3x-opusjudge 2026-11-28 (item 208): the guard is year-independent; same Autodesk Snowdon samples in 2025 and 2026
        n = 0
        for y in (2025, 2026):
            for pat, eid, prm, v in (('*Snowdon*Structural*', 605926, 'h', 3.0), ('*Snowdon*HVAC*', 1379030, 'Slot Width', 0.2)):
                f = (glob.glob(os.path.expanduser('~/rvt-research/corpus/%d/%s.rvt' % (y, pat))) or [''])[0]
                if not f: continue
                r = self._apply(f, eid, param=prm, value=v); n += 1
                self.assertTrue(r.startswith('REFUSED') and 'placed element' in r, (y, eid, r[:200]))
        if not n: self.skipTest('no 2025/2026 samples')


if __name__ == '__main__': unittest.main()
