import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'tools'))
import rvt_judge1, rvt_expect_check as X
def test_twin_string():
    assert rvt_judge1.twin_string([{'eid': 7, 'kind': 'resize', 'dlen': 3.0}]) == 'resize|7|3.0'
def test_evaluate():
    L = lambda x: {'7': 0}
    o = {'loc': {7: {'loc': [1.0, 2.0, 0.0], 'rot': 0.0, 'tf': None}}, 'par': {}}
    same = {'loc': {7: {'loc': [1.0, 2.0, 0.0], 'rot': 0.0, 'tf': None}}, 'par': {}}
    moved = {'loc': {7: {'loc': [2.0, 2.0, 0.0], 'rot': 0.0, 'tf': None}}, 'par': {}}
    e = [{'eid': 7, 'kind': 'resize', 'dlen': 3.0}]
    assert X.evaluate(e, {'orig': o, 'out': same}, emit=lambda *_: None) == (1, 0)
    assert X.evaluate(e, {'orig': o, 'out': moved}, emit=lambda *_: None) == (0, 1)
