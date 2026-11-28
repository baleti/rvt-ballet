"""elemindex copy choice (c3x-opusdiag 2026-11-28, queue 35). An element with records in several partitions is read by Revit from its
current copy (row f1 partition, VM-proven on 2025); on the Autodesk 2020-2026 samples that is always the NEWEST partition holding a copy
(survey2: 0 wrong of 475 ids with a unique f1 copy). The old first-copy rule showed the OLD body for 115 ids of the 2025 Electrical sample
(copies in Partitions/31 and /33). Now every id with body candidates in both (97) resolves to /33; 7 ids whose /33 copy the candidate
search does not find remain a known gap (bounded here); the cache key carries the rule version.
Autodesk 2025 Electrical sample; skipped when absent. ~2 GB."""
import os, shutil, sys, tempfile, glob
import numpy as np, pytest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from rvtballet import elemindex as X
S = sorted(glob.glob(os.path.expanduser('~/rvt-research/corpus/2025/*Electrical.rvt')))

def test_partition_order_is_numeric():
    assert sorted(['Partitions/10', 'Partitions/9', 'Partitions/100'], key=X.part_num) == ['Partitions/9', 'Partitions/10', 'Partitions/100']

@pytest.mark.skipif(not S, reason='sample absent')
def test_multi_copy_ids_resolve_to_newest_partition():
    d = tempfile.mkdtemp(prefix='ei-newest-'); p = os.path.join(d, 's.rvt'); shutil.copyfile(S[0], p); X.CACHE = os.path.join(d, 'cache')
    try:
        ix = X.build(p); pns = [str(x) for x in ix['pns']]; i31, i33 = pns.index('Partitions/31'), pns.index('Partitions/33')
        # real multi-copy elements = ElementHeader in both partitions (write-lab header scan, the survey's population); a candidate that is only
        # an id byte look-alike in the other partition (no header there) correctly keeps the tag-matching record
        sys.path.insert(0, os.path.expanduser('~/rvt-research/write-lab')); import vcheck
        P = vcheck._parts(S[0]); hb = P['Partitions/31']['hdr'] & P['Partitions/33']['hdr']; vcheck._PARTS.clear()
        pos = {int(v): k for k, v in enumerate(ix['id'])}; ks = [pos[i] for i in hb if i in pos]
        cand = {k: {int(a[0]) for a in ix['alt'][k] if a[0] >= 0} for k in ks}
        both = [k for k in ks if {i31, i33} <= cand[k]]
        assert len(both) >= 90      # 97 on the sample; first-copy picked /31 (the OLD body) for all of them
        assert all(int(ix['part'][k]) == i33 for k in both), [int(ix['id'][k]) for k in both if int(ix['part'][k]) != i33][:5]
        # known reader gap (open): 7 of the 115 have no body candidate in /33 at all (the /33 copy is not found), so they still show the /31 body
        assert sum(1 for k in ks if i33 not in cand[k]) <= 7
    finally:
        shutil.rmtree(d, ignore_errors=True)
