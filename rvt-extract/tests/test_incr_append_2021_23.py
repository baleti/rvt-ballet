import os, sys, pytest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'tools'))
import rvt_incr_append as R
def test_synthetic_header_refused():
    with pytest.raises(ValueError): R.increment_append(b'\x99\x99' + b'\0' * 200, 2, 0)
@pytest.mark.parametrize('y', ['21', '22', '23'])
def test_matches_revit_made_pair_except_clock(y):
    d = os.path.expanduser('~/c5x-link/fl/'); a, b = d + 'la%s_noop.rvt' % y, d + 'la%s_added.rvt' % y
    if not (os.path.exists(a) and os.path.exists(b)): pytest.skip('local Revit-made pair absent')
    sys.path[:0] = [os.path.expanduser('~/rvt-research')]
    import olefile, rvtfmt
    g = lambda f: rvtfmt.inflate_stream(olefile.OleFileIO(f).openstream('Global/DocumentIncrementTable').read())[1]
    x, w = R.increment_append(g(a), 3, 0), g(b)
    assert len(x) == len(w) and sum(1 for i in range(len(x)) if x[i] != w[i]) == 8      # the two 4-byte clock words
