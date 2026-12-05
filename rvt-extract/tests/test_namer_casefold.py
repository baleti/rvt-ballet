import unittest
from rvtx.safepath import Namer


class CaseFold(unittest.TestCase):
    def test_names_differing_by_case_or_trailing_space_never_collide(self):
        n = Namer()
        got = [n.take('d', x, '.rfa') for x in ['Door', 'door', 'DOOR', 'Door ', 'CON', 'con']]
        self.assertEqual(len({g.casefold() for g in got}), len(got))
        self.assertEqual(got[0], 'Door.rfa')
        self.assertTrue(got[4].startswith('CON_'))      # reserved Windows device name is escaped


if __name__ == '__main__':
    unittest.main()
