"""c7x-rvtread 115: an id in a Global/Latest id-list that has no element record (page ECC + gzip CRC valid) is refused by RvtAdapter.extra_checks; untouched passes.
Local only (write-lab 2024 scene). Run: python3 -m pytest tests/test_rvt_gate_latest_ids.py"""
import os, sys, struct, zlib, tempfile, pytest
from savegate.adapters import RvtAdapter
WL = os.path.expanduser('~/rvt-research/write-lab')
RTE = WL + '/scenes/classtests/2024_writer_cols2.rte'
pytestmark = pytest.mark.skipif(not os.path.exists(RTE), reason='write-lab scene absent (local only)')


def _out(b, mutate):
    sys.path.insert(0, WL); import cfb, rvtw, olefile
    from savegate.rvt_elements import elements
    st = rvtw.Stream(cfb.CFB(b).streams()['Global/Latest'].data); P = bytes(st.payload); i = P.find(rvtw.GZ)
    do = zlib.decompressobj(-15); raw = do.decompress(P[i + 10:]); un = do.unused_data
    known = {int(str(k)) for k in elements(b)}
    if mutate:
        k = 0; raw = bytearray(raw)
        while True:      # first >= 3 list starting with a known id: last id -> a larger unknown id
            c = struct.unpack_from('<I', raw, k)[0]
            if 3 <= c <= 5000 and k + 4 + 8 * c <= len(raw) and struct.unpack_from('<Q', raw, k + 4)[0] in known:
                ids = struct.unpack_from('<%dQ' % c, raw, k + 4)
                if all(a < b for a, b in zip(ids, ids[1:])) and ids[-1] < 1 << 40 and all(x in known for x in ids): break
            k += 1
        for add in range(1, 400):
            new = ids[-1] + 1000 + add
            if new in known: continue
            raw[k + 4 + 8 * (c - 1):k + 4 + 8 * c] = struct.pack('<Q', new)
            try: z = rvtw.deflate_to_size(bytes(raw), len(P) - i - 10 - len(un)); break
            except ValueError: continue
        else: pytest.skip('no exact-size deflate found')
        raw = bytes(raw)
    else: z = None
    gz = P[:i + 10] + z + struct.pack('<II', zlib.crc32(raw) & 0xffffffff, len(raw)) + un[8:] if z else P
    new = st.build(gz); p = tempfile.mktemp(suffix='.rte'); open(p, 'wb').write(b)
    o = olefile.OleFileIO(p, write_mode=True)
    if len(new) != len(o.openstream('Global/Latest').read()): o.close(); os.unlink(p); pytest.skip('length differs')
    o.write_stream('Global/Latest', new); o.close(); r = open(p, 'rb').read(); os.unlink(p); return r


def _run(mutate):
    from savegate.rvt_elements import elements
    b = open(RTE, 'rb').read(); ad = RvtAdapter(elements_fn=elements); ad.snapshot(b); ad.snapshot(_out(b, mutate))
    return ad.extra_checks({})


def test_unknown_list_id_refused():
    bad = _run(True); assert any(k == 'latest_ids' for k, _ in bad), bad


def test_untouched_passes():
    assert _run(False) == []
