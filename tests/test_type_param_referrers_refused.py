"""c4x-opusyears 149: the placed-type census (type_id of instances, tags, mullions, hosts...) misses FamilySymbols used through other fields: profile
symbols (WallSweep/BasicWallType/FloorAttributes/HandRailType... m_profileId), stair nosing profiles, room tags (RoomTag.m_symbolId), view-type tags,
structural connections and duct/pipe routing fittings. On Autodesk samples every census-'unused' symbol is named by another record (2020 Residential
27/27, 2024 Structural 387/387, 2024 HVAC 70/70). Reproducer: 2020 Residential room-tag symbol 84095, used by 17 RoomTags, had set_type_num accepted
(census 0 users); now refused unless RVTBALLET_TYPEPARAM_REFS=1 (research). Fails before the guard."""
import os, sys, glob, unittest
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, R)
RES = (glob.glob(os.path.expanduser('~/rvt-research/corpus/2020/20_Residential*.rvt')) or [''])[0]
ENV = {'RVTBALLET_EDIT_BACKEND': 'rvtedit', 'RVTBALLET_ENABLE_TYPEPARAM': '1', 'RVTBALLET_TYPENUM_ANY_YEAR': '1'}


class T(unittest.TestCase):
    def setUp(self):
        self._old = {k: os.environ.get(k) for k in list(ENV) + ['RVTBALLET_TYPEPARAM_REFS']}
        os.environ.update(ENV); os.environ.pop('RVTBALLET_TYPEPARAM_REFS', None)

    def tearDown(self):
        for k, v in self._old.items():
            if v is None: os.environ.pop(k, None)
            else: os.environ[k] = v

    def _apply(self):
        from rvtballet import edit
        try: edit.apply_full(open(RES, 'rb').read(), [edit.validate_op({'op': 'set_type_num', 'eid': 84095, 'pid': 118384, 'value': 0.1})]); return 'ACCEPTED'
        except edit.EditError as x: return 'REFUSED ' + str(x)

    @unittest.skipUnless(os.path.exists(RES), 'Autodesk 2020 Residential sample absent')
    def test_room_tag_symbol_refused(self):
        r = self._apply()
        self.assertIn('referred to by 17 other record', r)
        self.assertIn('RoomTag.m_symbolId', r)
        os.environ['RVTBALLET_TYPEPARAM_REFS'] = '1'
        self.assertEqual(self._apply(), 'ACCEPTED')


if __name__ == '__main__': unittest.main()
