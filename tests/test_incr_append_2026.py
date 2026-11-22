"""c1x-rvtlink 156: rvt_incr_append reproduces the Revit-made 2026 DocumentIncrementTable of a 3-id link add byte-exactly (2026 header word 0x3c05, 2024 0x0305). Needs the local la26 pair."""
import os, sys, struct, pytest
N = os.path.expanduser('~/c5x-link/fl/la26_noop.rvt'); A = os.path.expanduser('~/c5x-link/fl/la26_added.rvt')
pytestmark = pytest.mark.skipif(not (os.path.exists(N) and os.path.exists(A)), reason='needs local la26 pair')

def test_2026_increment_append_equals_revit():
    for p in ('~/rvt-research', '~/rvt-research/write-lab', os.path.join(os.path.dirname(__file__), '..', 'tools')): sys.path.insert(0, os.path.expanduser(p))
    import olefile, rvtfmt, rvt_incr_append as R
    def tab(f):
        d = rvtfmt.inflate_stream(olefile.OleFileIO(f).openstream('Global/DocumentIncrementTable').read()); return bytes(d[1] if isinstance(d, tuple) else d)
    a, b = tab(N), tab(A)
    assert R.increment_append(a, 3, struct.unpack_from('<I', b, 7129 + 40)[0]) == b
    with pytest.raises(ValueError): R.increment_append(b'\x01\x05' + a[2:], 3, 0)
