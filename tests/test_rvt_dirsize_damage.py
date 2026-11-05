"""c6x-rvtread queue 65: a directory size field lowered/raised by damage on a small (mini-stream) stream used to pass source_damage (BasicFileInfo 1999 -> 1995 saved with damage carried). Autodesk sample from the local corpus; skipped when absent."""
import os, sys, struct, pytest
sys.path[:0] = [os.path.expanduser('~/rvt-research/write-lab'), os.path.expanduser('~/rvt-research')]
from savegate import adapters
F = os.path.expanduser('~/rvt-research/corpus/2024/71_Construction-DefaultMetric.rte')
@pytest.mark.skipif(not os.path.exists(F), reason='no corpus sample')
@pytest.mark.parametrize('delta', [-4, -1000])
def test_small_stream_size_flip_detected(delta):
    b = open(F, 'rb').read(); a = adapters.RvtAdapter()
    assert a.source_damage(b) == []
    i = b.find('BasicFileInfo'.encode('utf-16-le')); sz = struct.unpack_from('<I', b, i + 120)[0]
    x = bytearray(b); struct.pack_into('<I', x, i + 120, sz + delta)
    assert a.source_damage(bytes(x))
