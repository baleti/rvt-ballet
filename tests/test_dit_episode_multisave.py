"""c3x-opusdiag 2026-11-23: rvt_dit_episode.dit_next on a file whose DocumentIncrementTable holds TWO saves with the newest epB in each
mirrored half (Autodesk 2025 Electrical sample: saves 34 and 35). Before: AssertionError 'expected the mirrored pair, got 4'.
Now byte-equal to Revit's own incremental save of that sample (Revit-made twin from the offline VM, local file; skipped when absent),
given Revit's timestamp, its element count 2818 and the user name 'User'."""
import os, sys, struct, pytest
H = os.path.expanduser('~'); sys.path[:0] = [os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tools'), H + '/rvt-research/write-lab', H + '/rvt-research']
BASE = H + '/rvt-research/corpus/2025/50_Snowdon_Towers_Sample_Electrical.rvt'
TWIN = H + '/c5x-opus/twin_inc/revit_duptype_2025_50_Snowdon_Towers_Sample_Electrical.rvt'
@pytest.mark.skipif(not (os.path.exists(BASE) and os.path.exists(TWIN)), reason='local Autodesk sample / Revit twin absent')
def test_multisave_dit_matches_revit():
    import adiff, rvt_dit_episode as D
    x = adiff.graw(BASE, 'Global/DocumentIncrementTable'); y = adiff.graw(TWIN, 'Global/DocumentIncrementTable')
    r = 4491; nw = D._name_words(struct.unpack_from('<I', y, r + 12)[0]); now = struct.unpack_from('<18I', y, r + 12 + 4 * nw)[3]
    assert D.dit_next(x, now, drows=2818, newname='User') == y
