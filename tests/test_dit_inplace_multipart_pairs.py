"""c4x-opusadds 2026-11-30 (queue 104/106): Revit in-place Document.Save (one wall added) on two multi-partition Autodesk Snowdon
Electrical samples. Revit 2026 keeps the old top partition with 2 records (old_key 2); Revit 2025 drops the empty old top partition
(0 records, old_key 0) and writes a new one. In both, dit_next with old_key = records left in the old top layer and drows = new top
record count minus the old one is byte-exact (time word taken from Revit's record). Local Revit witness pairs; skipped when absent."""
import os, sys, struct, pytest
T = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tools'); sys.path[:0] = [T, os.path.expanduser('~/rvt-research/write-lab'), os.path.expanduser('~/rvt-research')]
D2 = os.path.expanduser('~/c2x-diff')
PAIRS = [('c1xtw_elec26ip', 2), ('c4x_elec25ip', 0)]      # (pair dir, records Revit left in the old top partition)

def _newest(D, y):
    o_ = lambda r: r + 12 + 4 * D._name_words(struct.unpack_from('<I', y, r + 12)[0])      # newest (epB, save) as dit_next picks it: the 2025 base holds two saves in epB 1253
    r = max(D._recs(y), key=lambda r: (struct.unpack_from('<I', y, o_(r) + 4)[0], struct.unpack_from('<I', y, o_(r) + 16)[0])); o = o_(r)
    return struct.unpack_from('<I', y, o + 12)[0], struct.unpack_from('<I', y, r + 8)[0]

@pytest.mark.parametrize('pair,old_key', PAIRS)
def test_dit_inplace_multipart_exact(pair, old_key):
    a, b = os.path.join(D2, pair, 'base.rvt'), os.path.join(D2, pair, 'after.rvt')
    if not (os.path.exists(a) and os.path.exists(b)): pytest.skip('local Revit witness pair absent')
    import adiff, rvt_dit_episode as D
    x = adiff.graw(a, 'Global/DocumentIncrementTable'); y = adiff.graw(b, 'Global/DocumentIncrementTable')
    now, cnt = _newest(D, y); _, old = _newest(D, x)
    p = D.dit_next(x, now, drows=cnt - old, newname='User', old_key=old_key)
    assert p == y, [i for i in range(min(len(p), len(y))) if p[i] != y[i]][:8]
    for wrong in {0, 1, 2} - {old_key}:      # the leftover count is not a free constant on these files
        assert D.dit_next(x, now, drows=cnt - old, newname='User', old_key=wrong) != y
