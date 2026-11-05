"""validate(): a polyline vertex whose colour differs from its polyline is refused only when the SOURCE did not already have that mismatch (a drawing with the pre-existing defect used to be unsaveable)."""
import os, sys
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, HERE)
from savegate import adapters as A


class FakeModel:
    def __init__(self, ents): self._e = ents
    def entities(self): return (('', e) for e in self._e)


def mk(*, owner_color, vtx_color):
    return [{'handle': 1, 'kind': 'POLYLINE2D', 'color': owner_color, 'owner': None}, {'handle': 2, 'kind': 'VERTEX2D', 'color': vtx_color, 'owner': 1}]


def main():
    ad = A.DwgAdapter.__new__(A.DwgAdapter)
    ad._pair = (FakeModel(mk(owner_color=250, vtx_color=256)), None)           # source already mismatches
    assert ad._src_vertex_mismatch() == {2}, ad._src_vertex_mismatch()
    ad._pair = (FakeModel(mk(owner_color=250, vtx_color=250)), None)           # clean source: a new mismatch would be caused by the save
    assert ad._src_vertex_mismatch() == frozenset()
    ad2 = A.DwgAdapter.__new__(A.DwgAdapter); assert ad2._src_vertex_mismatch() == frozenset()     # no pair: nothing excused
    p2 = (FakeModel(mk(owner_color=1, vtx_color=2)), None); ad2._pair = p2; assert ad2._src_vertex_mismatch() == {2}
    ad2._pair = (FakeModel(mk(owner_color=1, vtx_color=1)), None); assert ad2._src_vertex_mismatch() == frozenset()      # cache follows the pair
    print('vertex colour preexisting OK')
main()
