"""c4x-opusyears 139 (synthetic): set_type_num's placed-type guard (3b4a79f) counted users in the SOURCE file only, so one save with
change_type (instance -> unplaced type X) followed by set_type_num on X passed and left that instance at the old size. The guard now counts
change_type ops of the same batch. Fails before the fix (0 users)."""
import os, sys, unittest
from types import SimpleNamespace
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, R)


class T(unittest.TestCase):
    def test_same_batch_change_type_counts_as_user(self):
        from rvtballet import edit, fastquery
        old = fastquery.collect; fastquery.collect = lambda *a, **k: []
        try:
            ed = SimpleNamespace(_batch_ops=[{'op': 'change_type', 'eid': 5, 'type_eid': 777}, {'op': 'set_type_num', 'eid': 777, 'pid': 9, 'value': 1.0}])
            self.assertEqual(edit._type_users(ed, 'unused.rvt', 777), 1)
            self.assertEqual(edit._type_users(ed, 'unused.rvt', 778), 0)
        finally: fastquery.collect = old


if __name__ == '__main__': unittest.main()


class T2(unittest.TestCase):
    def test_host_elements_count_as_type_users(self):      # c4x-opusyears 143: walls/floors/roofs/ceilings using a type are users too
        from rvtballet import edit, fastquery
        old = fastquery.collect
        fastquery.collect = lambda src, cls=None, **k: [{'id': 1, 'type_id': 777}] if cls in ('Wall', 'Floor') else []
        try: self.assertEqual(edit._type_users(SimpleNamespace(), 'unused.rvt', 777), 2)
        finally: fastquery.collect = old
