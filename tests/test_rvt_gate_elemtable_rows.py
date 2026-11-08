"""c1x-rvtread 2026-11-08 (also: restamped single-bit flips in decompressed Global/PartitionTable and Global/History are refused). Global/ElemTable rows of ids present in source and output must be identical. Swapping the non-id fields of two rows, or flipping one locator bit
(page ECC, gzip CRC and the id sets all valid) was accepted before; an untouched copy still passes. Run: python3 -m pytest tests/test_rvt_gate_elemtable_rows.py"""
import os, sys, glob, struct, zlib, tempfile, pytest
from savegate.adapters import RvtAdapter
WL = os.path.expanduser('~/rvt-research/write-lab')
fs = glob.glob(os.path.expanduser('~/rvt-research/corpus/2024/69_*.rte'))
pytestmark = pytest.mark.skipif(not fs, reason='corpus absent (local only)')


def _checks(mode, stream='Global/ElemTable', kinds=('elemtable',)):
    sys.path.insert(0, WL); import cfb, rvtw, olefile
    from savegate.rvt_elements import elements
    b = open(fs[0], 'rb').read()
    st = rvtw.Stream(cfb.CFB(b).streams()[stream].data); P = bytes(st.payload); i = P.find(rvtw.GZ)
    a = zlib.decompressobj(-15).decompress(P[i + 10:]); n = struct.unpack_from('<I', a, 2)[0] if stream == 'Global/ElemTable' else 0
    RW = next((rw for rw in (28, 40) if 0 <= len(a) - 6 - rw * n < 64), 40); W = 4 if RW == 28 else 8
    do = zlib.decompressobj(-15); do.decompress(P[i + 10:]); dl = len(P) - i - 10 - len(do.unused_data)
    a2 = bytearray(a); r1, r2 = 6 + RW * 10, 6 + RW * 11
    if mode == 'swap': a2[r1 + W:r1 + RW], a2[r2 + W:r2 + RW] = a[r2 + W:r2 + RW], a[r1 + W:r1 + RW]
    elif mode == 'locator': a2[r1 + RW - 3] ^= 1
    a2 = bytes(a2)
    for off in range(len(a2) // 2, len(a2) // 2 + 64) if mode == 'flip' else (0,):      # a flipped byte whose deflate can be padded to the exact original length
        if mode == 'flip': a2 = bytearray(a); a2[off] ^= 1; a2 = bytes(a2)
        try: z = rvtw.deflate_to_size(a2, dl); break
        except ValueError: continue
    else: pytest.skip('no exact-size deflate found')
    gz = P[i:i + 10] + z + struct.pack('<II', zlib.crc32(a2) & 0xffffffff, len(a2)) + do.unused_data[8:]
    new = st.build(P[:i] + gz)
    p = tempfile.mktemp(suffix='.rte'); open(p, 'wb').write(b)
    o = olefile.OleFileIO(p, write_mode=True); assert len(new) == len(o.openstream(stream).read()); o.write_stream(stream, new); o.close()
    out = open(p, 'rb').read(); os.unlink(p)
    ad = RvtAdapter(elements_fn=elements); ad.snapshot(b); ad.snapshot(out)
    return [x for x in ad.extra_checks({}) if x[0] in kinds]


def test_swapped_locators_refused(): assert _checks('swap')
def test_locator_bit_refused(): assert _checks('locator')
def test_untouched_passes(): assert _checks('none') == []
def test_history_flip_refused(): assert _checks('flip', 'Global/History', ('frozen_stream',))
def test_partitiontable_flip_refused(): assert _checks('flip', 'Global/PartitionTable', ('frozen_stream',))
def test_docincrement_flip_refused(): assert _checks('flip', 'Global/DocumentIncrementTable', ('frozen_stream',))
def test_formats_latest_flip_refused(): assert _checks('flip', 'Formats/Latest', ('frozen_stream',))
def test_contentdocuments_flip_refused(): assert _checks('flip', 'Global/ContentDocuments', ('frozen_stream',))
