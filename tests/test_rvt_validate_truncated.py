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


@pytest.mark.skipif(not os.path.exists(F), reason='no corpus sample')
def test_header_dir_sector_count_zero_refused():
    """Revit 2024 (offline VM, 2026-11-02, 22 MB Autodesk HVAC sample): header directory sector count 1 -> 0 is refused ('docfile has been corrupted'); CLSID, minor version, reserved, tx signature and DIFAT-start flips open fine"""
    import struct
    b = bytearray(open(F, 'rb').read())
    if b[0x1A] != 4: pytest.skip('v3 container')
    assert struct.unpack('<I', b[40:44])[0] >= 1
    b[40:44] = struct.pack('<I', 0)
    with pytest.raises(adapters.VerifyFailed): adapters.RvtAdapter().validate(bytes(b))
    for pos in (0x10, 0x18, 0x24, 0x34):                       # Revit tolerates these (VM 2026-11-02) but no genuine file differs: the gate refuses an output carrying them (strict cfbhdr rule, c1x-rvtread item 22)
        g = bytearray(open(F, 'rb').read()); g[pos] ^= 1
        with pytest.raises(adapters.VerifyFailed, match='container header'): adapters.RvtAdapter().validate(bytes(g))
