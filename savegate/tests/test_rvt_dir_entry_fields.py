"""c3x-rvtread: directory-entry field flips (colour, CLSID, state, times, stream child, size high dword, name padding) were not flagged by source_damage. Autodesk sample from the local corpus; skipped when absent."""
import os, sys, struct, pytest
sys.path[:0] = [os.path.expanduser('~/rvt-research/write-lab'), os.path.expanduser('~/rvt-research')]
from savegate import adapters
F = os.path.expanduser('~/rvt-research/corpus/2024/71_Construction-DefaultMetric.rte')
FIELDS = {'color': 67, 'clsid': 85, 'state': 97, 'times': 105, 'stream_child': 77, 'size_hi': 125}
@pytest.mark.skipif(not os.path.exists(F), reason='no corpus sample')
@pytest.mark.parametrize('field', sorted(FIELDS))
def test_stream_entry_field_flip_detected(field):
    b = open(F, 'rb').read(); a = adapters.RvtAdapter()
    assert a.source_damage(b) == []
    i = b.find('BasicFileInfo'.encode('utf-16-le')); i -= i % 128
    assert b[i + 66] == 2
    x = bytearray(b); x[i + FIELDS[field]] ^= 0x04
    assert a.source_damage(bytes(x))
