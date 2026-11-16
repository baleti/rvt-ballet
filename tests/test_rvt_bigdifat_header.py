"""c1x-rvtread item 190: genuine >450 MB files (nfat > 109) have header DIFAT start/count set; the helper must accept them and still reject a normal file's flipped DIFAT fields. Header-only, synthetic bytes."""
import struct
from savegate import adapters
def hdr(nf, ds, nd):
    h = bytearray(512); struct.pack_into('<I', h, 44, nf); struct.pack_into('<I', h, 68, ds); struct.pack_into('<I', h, 72, nd); return bytes(h)
def test_genuine_large_header():
    assert adapters._bigdifat(hdr(241, 0x3c2a5, 1))       # shape of a genuine 1.0 GB local file
    assert adapters._bigdifat(hdr(228, 0x38cb1, 1))
def test_small_or_inconsistent_header_rejected():
    assert not adapters._bigdifat(hdr(100, 0x10, 1))      # <= 109 FAT sectors never have a DIFAT chain
    assert not adapters._bigdifat(hdr(241, 0xFFFFFFFE, 1))
    assert not adapters._bigdifat(hdr(241, 0x3c2a5, 0))
    assert not adapters._bigdifat(hdr(241, 0x3c2a5, 5))
