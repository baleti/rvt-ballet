"""c7x-rvtread 107: an id added to Global/ElemTable without an element record (page ECC and gzip CRC valid) is refused by RvtAdapter.extra_checks;
the untouched copy passes. Run: python3 -m pytest tests/test_rvt_gate_elemtable_ids.py"""
import os, sys, glob, struct, zlib, tempfile, shutil, pytest
from savegate.adapters import RvtAdapter
WL = os.path.expanduser('~/rvt-research/write-lab')
fs = sorted(glob.glob(os.path.expanduser('~/rvtfix/corpus/2023/68_Construction-DefaultMetric.rte')))
pytestmark = pytest.mark.skipif(not fs, reason='corpus absent (local only)')


def _out(b, extra_row):
    sys.path.insert(0, WL); import cfb, rvtw, olefile
    st = rvtw.Stream(cfb.CFB(b).streams()['Global/ElemTable'].data); P = bytes(st.payload); i = P.find(rvtw.GZ)
    a = zlib.decompressobj(-15).decompress(P[i + 10:]); n = struct.unpack_from('<I', a, 2)[0]
    RW = next(rw for rw in (28, 40) if 0 <= len(a) - 6 - rw * n < 64)
    do = zlib.decompressobj(-15); do.decompress(P[i + 10:]); tail = len(do.unused_data); dl = len(P) - i - 10 - tail
    for fresh in range(0x7ffff000, 0x7ffff400):      # same-size edit: last row's id becomes an id without a record; pick the value whose deflate can be padded to the exact length
        a2 = a
        if extra_row:
            a2 = bytearray(a); q = 6 + RW * (n - 1); a2[q:q + 4] = fresh.to_bytes(4, 'little'); a2 = bytes(a2)
        try: z = rvtw.deflate_to_size(a2, dl); break
        except ValueError: continue
    else: pytest.skip('no exact-size deflate found')
    gz = P[i:i + 10] + z + struct.pack('<II', zlib.crc32(a2) & 0xffffffff, len(a2)) + do.unused_data[8:]
    new = st.build(P[:i] + gz)
    p = tempfile.mktemp(suffix='.rte'); open(p, 'wb').write(b)
    o = olefile.OleFileIO(p, write_mode=True)
    sz = len(o.openstream('Global/ElemTable').read())
    if len(new) != sz: o.close(); os.unlink(p); pytest.skip('stream length differs (needs sector-resize writer)')
    o.write_stream('Global/ElemTable', new); o.close(); r = open(p, 'rb').read(); os.unlink(p); return r


def test_table_only_id_refused():
    from savegate.rvt_elements import elements
    b = open(fs[0], 'rb').read()
    ad = RvtAdapter(elements_fn=elements); ad.snapshot(b); ad.snapshot(_out(b, True))
    bad = ad.extra_checks({})
    assert any(k == 'elemtable' for k, _ in bad), bad


def test_untouched_passes():
    from savegate.rvt_elements import elements
    b = open(fs[0], 'rb').read()
    ad = RvtAdapter(elements_fn=elements); ad.snapshot(b); ad.snapshot(b)
    assert ad.extra_checks({}) == []


def test_restored_same_rows_not_elemtable():
    """same rows re-deflated: no ElemTable id finding (c1x-opusadds 11-23: the layer-1 rule still refuses it as restored_unchanged)"""
    from savegate.rvt_elements import elements
    b = open(fs[0], 'rb').read()
    ad = RvtAdapter(elements_fn=elements); ad.snapshot(b); ad.snapshot(_out(b, False))
    kinds = [k for k, _ in ad.extra_checks({})]
    assert 'elemtable' not in kinds and 'restored_unchanged' in kinds, kinds
