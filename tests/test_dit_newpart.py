"""DocumentIncrementTable of a save that ADDS a partition stream (c3x-opusdiag 2026-11-28, VM cases83 abl25: the old model wrote the new
episode with the OLD partition's element count -> Revit 2025 CorruptModel 'too many elements missing'). Both Revit 2025 Duplicate twins
are reproduced byte-exact: HVAC (no stub: one record inserted, dit_next_newpart) and Electrical (empty /34 stub superseded, dit_next with the
new partition's count). Autodesk samples + Revit twins made in the offline VM; skipped when absent."""
import os, struct, sys
import pytest
H = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(H, 'tools'), os.path.expanduser('~/rvt-research/write-lab')]
C = os.path.expanduser('~/rvt-research/corpus/2025'); T = os.path.expanduser('~/c5x-opus')
CASES = [('48_Snowdon_Towers_Sample_HVAC', 'd48/revit_duptype_2025_48_Snowdon_Towers_Sample_HVAC.rvt', 'Partitions/25'),
         ('50_Snowdon_Towers_Sample_Electrical', 'twin_inc/revit_duptype_2025_50_Snowdon_Towers_Sample_Electrical.rvt', 'Partitions/35')]


def _load(seed, twin, pn):
    import adiff, cfb
    a = adiff.graw(seed, 'Global/DocumentIncrementTable'); t = adiff.graw(twin, 'Global/DocumentIncrementTable')
    ne = struct.unpack_from('<I', bytes(cfb.CFB(open(twin, 'rb').read()).streams()[pn].data), 14)[0]
    import rvt_dit_episode as D; U = struct.Struct('<I')
    now = max(U.unpack_from(t, r + 12 + 4 * D._name_words(U.unpack_from(t, r + 12)[0]) + 12)[0] for r in D._recs(t))
    return a, t, ne, now


@pytest.mark.parametrize('seed,twin,pn', CASES)
def test_new_partition_dit_matches_revit(seed, twin, pn):
    s, w = os.path.join(C, seed + '.rvt'), os.path.join(T, twin)
    if not (os.path.exists(s) and os.path.exists(w)): pytest.skip('sample or twin absent')
    import rvt_dit_episode as D, rvt_new_episode as N
    a, t, ne, now = _load(s, w, pn)
    p = D.dit_next(a, now, ne, newname='User') if N._top_nelem(a) == 0 else D.dit_next_newpart(a, now, ne)
    assert p == t
    assert D.dit_next(a, now, 0) != t      # the pre-fix path (row delta, no new-partition branch) does not produce Revit's table
