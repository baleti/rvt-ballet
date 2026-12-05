"""c2x-crossplat: a flipped header FAT sector count (bytes 44-47) is rejected by Revit 2024 VM ('docfile has been corrupted') but was accepted by RvtAdapter.validate. Autodesk sample from the local corpus; skipped when absent."""
import os, sys, struct, pytest
sys.path[:0] = [os.path.expanduser('~/rvt-research/write-lab'), os.path.expanduser('~/rvt-research')]
from savegate import adapters
from savegate.errors import VerifyFailed
F = os.path.expanduser('~/rvt-research/corpus/2024/71_Construction-DefaultMetric.rte')
@pytest.mark.skipif(not os.path.exists(F), reason='no corpus sample')
def test_fat_count_flip_refused():
    b = open(F, 'rb').read(); a = adapters.RvtAdapter(); a.validate(b)
    n = struct.unpack_from('<I', b, 44)[0]
    for v in (n ^ 1, n + 1, n - 1, 0):
        x = bytearray(b); struct.pack_into('<I', x, 44, v)
        with pytest.raises(Exception): a.validate(bytes(x))


@pytest.mark.skipif(not os.path.exists(F), reason='no corpus sample')
def test_minicutoff_flip_refused():
    b = open(F, 'rb').read(); a = adapters.RvtAdapter()
    for v in (4097, 4095, 0, 8192):
        x = bytearray(b); struct.pack_into('<I', x, 56, v)
        with pytest.raises(Exception): a.validate(bytes(x))


@pytest.mark.skipif(not os.path.exists(F), reason='no corpus sample')
def test_minifat_count_flip_refused():
    b = open(F, 'rb').read(); a = adapters.RvtAdapter()
    n = struct.unpack_from('<I', b, 64)[0]
    for v in (n ^ 1, n + 1, 0):
        x = bytearray(b); struct.pack_into('<I', x, 64, v)
        with pytest.raises(Exception): a.validate(bytes(x))
