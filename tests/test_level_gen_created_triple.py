"""rvt_add_level_gen partition-aware path (c4x-opusadds 2026-11-24): the new Level row must take the template partition's newest CREATION
episode. On the vendor Autodesk Snowdon Electrical 2026 sample (local corpus) Partitions/39 has max f0 1258 and max f1 1260; the old pick by
(f1, f0) gave (1236, 1260) and Revit 2026 silently dropped the level (VM b35), the creation pick (1258, 1258) opens with the level (VM b37)."""
import os, sys, unittest
F = os.path.expanduser('~/rvt-research/corpus/2026/56_Snowdon_Towers_Sample_Electrical.rvt')
sys.path[:0] = [os.path.expanduser('~/rvt-research/write-lab'), os.path.expanduser('~/rvt-research')]

@unittest.skipUnless(os.path.exists(F), 'no Snowdon Electrical 2026 sample')
class CreatedTriple(unittest.TestCase):
    def test_creation_episode_pick(self):
        os.environ['RVT_GEOM'] = '1'; import rvtgen
        g = rvtgen.Gen(F, part='Partitions/39')
        self.assertEqual(g.best_triple(own_partition=True, by_created=True)[:2], (1258, 1258))
        self.assertEqual(g.best_triple(own_partition=True)[:2], (1236, 1260))      # old key kept for other callers
if __name__ == '__main__': unittest.main()
