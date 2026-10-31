"""name bloom filter in the Revit catalog: no false negatives, absent words are filtered, missing entity rows store no filter"""
import unittest
from rvtreader import catalog


class NameBloom(unittest.TestCase):
    def test_no_false_negatives_and_absent_word(self):
        b = catalog.trigram_bloom(['Level 1', 'Ground Floor', 'Basic Wall: Generic - 200mm', 'Fire Escape Stair'])
        for w in ('level', 'ground', 'wall', 'generic', 'ESCAPE', 'stair', '200mm'):
            self.assertTrue(catalog.bloom_may_contain(b, w), w)
        self.assertFalse(catalog.bloom_may_contain(b, 'zzzqqq'))
        self.assertTrue(catalog.bloom_may_contain(b, 'zz'))      # under 3 characters: undecidable
        self.assertTrue(catalog.bloom_may_contain(b'', 'anything'))

    def test_name_strings_follow_the_query_rows(self):
        res = {'file': '/x/a.rvt', 'version': 2024, 'category_counts': {'Walls': 5}, 'entity_rows': {'levels': [{'name': 'Level 1', 'id': 1}], 'views': [{'name': 'Plan A', 'id': 2}]}}
        self.assertEqual(sorted(catalog.name_strings(res)), ['Level 1', 'Plan A', 'Walls'])
        self.assertIsNone(catalog.name_strings({'file': '/x/a.rvt'}))        # no entity rows: no filter, never pruned
