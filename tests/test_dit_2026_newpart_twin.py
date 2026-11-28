"""c3x-opusdiag 2026-11-28: Revit 2026 Duplicate+Save that writes a new partition (Electrical sample, Revit twin): its DocumentIncrementTable =
dit_next superseding the newest pair (old_key 2, new record count = elements of the new partition, user 'User'), with every counter that did
not move since the previous episode kept (counter 13 = 411). Before: 1 byte off (412). Local Autodesk sample + twin; skipped when absent."""
import os, sys, struct, pytest
T = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tools'); sys.path[:0] = [T, os.path.expanduser('~/rvt-research/write-lab'), os.path.expanduser('~/rvt-research')]
S = os.path.expanduser('~/rvt-research/corpus/2026/56_Snowdon_Towers_Sample_Electrical.rvt')
TW = os.path.expanduser('~/c5x-opus/twin26/revit_duptype_2026_56_Snowdon_Towers_Sample_Electrical.rvt')

@pytest.mark.skipif(not (os.path.exists(S) and os.path.exists(TW)), reason='sample or twin absent')
def test_dit_2026_newpart_twin_exact():
    import adiff, rvt_dit_episode as D
    x = adiff.graw(S, 'Global/DocumentIncrementTable'); y = adiff.graw(TW, 'Global/DocumentIncrementTable')
    r = D._recs(y)[1]; o = r + 12 + 4 * D._name_words(struct.unpack_from('<I', y, r + 12)[0])
    now, cnt = struct.unpack_from('<I', y, o + 12)[0], struct.unpack_from('<I', y, o + 20)[0]
    old = struct.unpack_from('<I', x, D._recs(x)[1] + 12 + 4 * D._name_words(struct.unpack_from('<I', x, D._recs(x)[1] + 12)[0]) + 20)[0]
    p = D.dit_next(x, now, drows=cnt - old, newname='User', old_key=2)
    assert p == y, [i for i in range(min(len(p), len(y))) if p[i] != y[i]][:6]
