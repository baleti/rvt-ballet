"""c7x-fam2020: damage inside Formats/Latest (raw gzip, no checksum) must be reported by RvtAdapter.source_damage via the strict schema parse. Autodesk sample from the local corpus; skipped when absent."""
import os, sys, zlib, pytest
sys.path[:0] = [os.path.expanduser('~/rvt-research/write-lab'), os.path.expanduser('~/rvt-research')]
from savegate import adapters
import cfb
F = os.path.expanduser('~/rvt-research/corpus/2024/71_Construction-DefaultMetric.rte')
@pytest.mark.skipif(not os.path.exists(F), reason='no corpus sample')
def test_formats_latest_overwrite_detected():
    b = open(F, 'rb').read(); a = adapters.RvtAdapter()
    assert a.source_damage(b) == []
    d = cfb.CFB(b).streams()['Formats/Latest'].data
    seg = d[20000:20032]; pos = b.find(seg); assert pos > 0 and b.count(seg) == 1
    bad = b[:pos] + os.urandom(512) + b[pos + 512:]
    assert any('Formats/Latest' in e for e in a.source_damage(bad))
