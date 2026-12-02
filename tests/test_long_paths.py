import os, unittest
from rvtx import safepath


class LongPaths(unittest.TestCase):
    def test_flags_only_paths_over_limit(self):
        root = '/' + 'd' * 100
        short = 'families/C/N.rfa'; long_ = 'families/' + 'C' * 80 + '/' + 'N' * 100 + '.rfa'
        self.assertEqual(safepath.long_paths(root, [short, None, long_]), [long_])
        self.assertEqual(safepath.long_paths(root, [short]), [])

    def test_normal_budget_keeps_full_path_under_limit(self):
        root = '/' + 'd' * 120
        cat, stem = safepath.rfa_target(root, 'C' * 100, 'N' * 150)
        self.assertLessEqual(len(os.path.join(root, 'families', cat, stem + ' (99).rfa')), 240)


if __name__ == '__main__': unittest.main()
