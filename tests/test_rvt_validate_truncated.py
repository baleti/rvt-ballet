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


@pytest.mark.skipif(not os.path.exists(F), reason='no corpus sample')
def test_unused_difat_entry_flip_refused():
    """Revit 2024 (offline VM, 2026-11-01) refuses a file whose UNUSED header DIFAT entry has a flipped bit: 'docfile has been corrupted'"""
    import struct
    b = bytearray(open(F, 'rb').read()); nfat = struct.unpack('<I', b[44:48])[0]
    assert nfat < 109
    b[76 + 4 * nfat + 2] ^= 0x10
    with pytest.raises(adapters.VerifyFailed): adapters.RvtAdapter().validate(bytes(b))
