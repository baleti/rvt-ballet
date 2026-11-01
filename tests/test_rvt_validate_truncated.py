"""RvtAdapter.validate must refuse a CFB cut at a sector boundary whose streams became shorter than declared (c4x-rvtwrite2).
Uses an Autodesk sample from the local research corpus when present; skipped otherwise."""
import os, sys, glob, pytest
sys.path.insert(0, os.path.expanduser('~/rvt-research/write-lab'))
from savegate import adapters
F = os.path.expanduser('~/rvt-research/corpus/2024/71_Construction-DefaultMetric.rte')
@pytest.mark.skipif(not os.path.exists(F), reason='no corpus sample')
def test_end_cut_refused_and_clean_ok():
    b = open(F, 'rb').read(); a = adapters.RvtAdapter()
    assert a.validate(b).startswith('ok')
    with pytest.raises(adapters.VerifyFailed): a.validate(b[:-4096])
