"""Offline link-add stream builders reproduce the Revit-made pairs (Autodesk Snowdon sample derived, local only: skips when the pair files are absent).
Pair la_a1 -> la_a2 comes from the offline Revit VM (see ~/demo-state/rvt-edit/linkadd-layout.md)."""
import os, sys, pytest
pytest.importorskip('olefile')
FL = os.path.expanduser('~/c5x-link/fl/')
A, B = FL + 'la_a1.rvt', FL + 'la_a2.rvt'
pytestmark = pytest.mark.skipif(not (os.path.exists(A) and os.path.exists(B)), reason='local la_a1/la_a2 pair absent')
sys.path[:0] = [os.path.expanduser('~/rvt-research'), os.path.join(os.path.dirname(__file__), '..', 'tools'), os.path.expanduser('~/pubprep/rvt-ballet/tools')]
def _g(f, s):
    import olefile, rvtfmt
    return rvtfmt.inflate_stream(olefile.OleFileIO(f).openstream(s).read())[1]
def test_instance_add_streams_exact():
    import rvt_linkadd_build as LB
    hist_guid = _g(B, 'Global/History')[938:954]
    r = LB.instance_add(_g(A, 'Global/ElemTable'), _g(A, 'Global/Latest'), _g(A, 'Global/DocumentIncrementTable'), _g(A, 'Global/History'), 1542985, 1542986, 1542987, 1542988, 1100, (3694359, 3694393), 0, hist_guid)
    names = ('Global/ElemTable', 'Global/Latest', 'Global/DocumentIncrementTable', 'Global/History')
    for got, n in zip(r, names):
        want = _g(B, n)
        if n == 'Global/DocumentIncrementTable':      # clock word is the caller's: two 4-byte T words may differ
            diff = [i for i in range(len(want)) if got[i] != want[i]]
            assert len(got) == len(want) and len(diff) <= 8, diff
        else: assert got == want, n
def test_increment_wrong_input_refused():
    import rvt_incr_append as R
    with pytest.raises(ValueError): R.increment_append(b'\x00' * 100, 2, 0)
