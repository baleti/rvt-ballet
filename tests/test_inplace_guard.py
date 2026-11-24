"""in-place insertion must refuse early when the target member is a piece of a record cut mid-record (frame code 5/6/7)"""
import os, sys, pytest
sys.path.insert(0, os.path.expanduser('~/rvt-research/write-lab'))
rvtgen = pytest.importorskip('rvtgen')
if not hasattr(rvtgen, 'inplace_guard'): pytest.skip('lab has no inplace_guard', allow_module_level=True)

class FakePt:
    def __init__(self, f1): self.mem = [{'f1': 4}, ({'f1': f1} if f1 else {})]
    def locate(self, p): return (1, 0)

@pytest.mark.parametrize('f1', [5, 6, 7])
def test_cut_record_piece_refused(f1):
    with pytest.raises(AssertionError, match='cut mid-record'): rvtgen.inplace_guard(FakePt(f1), 100)

@pytest.mark.parametrize('f1', [0, 4])
def test_regular_member_allowed(f1): rvtgen.inplace_guard(FakePt(f1), 100)
