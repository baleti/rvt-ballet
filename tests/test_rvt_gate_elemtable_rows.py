"""c1x-rvtread 2026-11-08: Global/ElemTable rows of ids present in source and output must be identical. Swapping the non-id fields of two rows, or flipping one locator bit
(page ECC, gzip CRC and the id sets all valid) was accepted before; an untouched copy still passes. Run: python3 -m pytest tests/test_rvt_gate_elemtable_rows.py"""
import os, sys, glob, struct, zlib, tempfile, pytest
from savegate.adapters import RvtAdapter
WL = os.path.expanduser('~/rvt-research/write-lab')
fs = glob.glob(os.path.expanduser('~/rvt-research/corpus/2024/69_*.rte'))
pytestmark = pytest.mark.skipif(not fs, reason='corpus absent (local only)')


def _checks(mode):
    sys.path.insert(0, WL); import cfb, rvtw, olefile
    from savegate.rvt_elements import elements
    b = open(fs[0], 'rb').read()
    st = rvtw.Stream(cfb.CFB(b).streams()['Global/ElemTable'].data); P = bytes(st.payload); i = P.find(rvtw.GZ)
    a = zlib.decompressobj(-15).decompress(P[i + 10:]); n = struct.unpack_from('<I', a, 2)[0]
    RW = next(rw for rw in (28, 40) if 0 <= len(a) - 6 - rw * n < 64); W = 4 if RW == 28 else 8
    do = zlib.decompressobj(-15); do.decompress(P[i + 10:]); dl = len(P) - i - 10 - len(do.unused_data)
    a2 = bytearray(a); r1, r2 = 6 + RW * 10, 6 + RW * 11
    if mode == 'swap': a2[r1 + W:r1 + RW], a2[r2 + W:r2 + RW] = a[r2 + W:r2 + RW], a[r1 + W:r1 + RW]
    elif mode == 'locator': a2[r1 + RW - 3] ^= 1
    a2 = bytes(a2)
    z = rvtw.deflate_to_size(a2, dl)
    gz = P[i:i + 10] + z + struct.pack('<II', zlib.crc32(a2) & 0xffffffff, len(a2)) + do.unused_data[8:]
    new = st.build(P[:i] + gz)
    p = tempfile.mktemp(suffix='.rte'); open(p, 'wb').write(b)
    o = olefile.OleFileIO(p, write_mode=True); assert len(new) == len(o.openstream('Global/ElemTable').read()); o.write_stream('Global/ElemTable', new); o.close()
    out = open(p, 'rb').read(); os.unlink(p)
    ad = RvtAdapter(elements_fn=elements); ad.snapshot(b); ad.snapshot(out)
    return [x for x in ad.extra_checks({}) if x[0] == 'elemtable']


def test_swapped_locators_refused(): assert _checks('swap')
def test_locator_bit_refused(): assert _checks('locator')
def test_untouched_passes(): assert _checks('none') == []
