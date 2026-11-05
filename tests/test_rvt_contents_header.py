"""c6x-rvtread queue 105: a flipped bit in the fixed header of the Contents stream (which offline Revit 2024 refuses to open, VM-judged) is reported by source_damage. Autodesk sample from the local corpus; skipped when absent."""
import os, sys, pytest
sys.path[:0] = [os.path.expanduser('~/rvt-research/write-lab'), os.path.expanduser('~/rvt-research')]
from savegate import adapters
import cfb
F = os.path.expanduser('~/rvt-research/corpus/2024/71_Construction-DefaultMetric.rte')
@pytest.mark.skipif(not os.path.exists(F), reason='no corpus sample')
@pytest.mark.parametrize('off,bit', [(5, 3), (6, 0), (9, 2), (10, 1), (11, 4), (12, 1), (24, 2), (33, 0), (50, 6), (140, 3), (120, 7)])
def test_contents_header_flip_detected(tmp_path, off, bit):
    b = open(F, 'rb').read(); a = adapters.RvtAdapter()
    c = cfb.CFB(b); st = c.streams()['Contents']; x = bytearray(st.data); x[off] ^= 1 << bit; st.data = bytes(x)
    p = str(tmp_path / 'x.rte'); cfb.write(c, p)
    assert a.source_damage(open(p, 'rb').read())
@pytest.mark.skipif(not os.path.exists(F), reason='no corpus sample')
def test_clean_contents_not_flagged():
    assert not any('Contents' in e for e in adapters.RvtAdapter().source_damage(open(F, 'rb').read()))
