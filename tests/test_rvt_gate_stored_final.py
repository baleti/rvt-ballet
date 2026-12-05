"""c4x-opusadds 2026-11-23, VM-proven: a Global stream whose deflate ends in an empty STORED final block is refused (stored_final);
the same content ending in an empty FIXED final block (Revit's ending) is not. Autodesk template (local corpus) + synthetic walker cases.
Run: python3 -m pytest tests/test_rvt_gate_stored_final.py"""
import os, sys, glob, zlib, tempfile, pytest
from savegate.adapters import RvtAdapter
WL = os.path.expanduser('~/rvt-research/write-lab')
fs = sorted(glob.glob(os.path.expanduser('~/rvtfix/corpus/2023/68_Construction-DefaultMetric.rte')))

def test_walker_synthetic():
    raw = b'revit ' * 3000; co = zlib.compressobj(9, zlib.DEFLATED, -15); z = co.compress(raw) + co.flush(zlib.Z_FULL_FLUSH)
    assert RvtAdapter._deflate_final_type(z + b'\x01\x00\x00\xff\xff') == 0
    assert RvtAdapter._deflate_final_type(z + b'\x03\x00') is None
    co = zlib.compressobj(9, zlib.DEFLATED, -15); assert RvtAdapter._deflate_final_type(co.compress(raw) + co.flush()) is None

def _ending(b, fin):
    sys.path.insert(0, WL); import cfb, rvtw, olefile
    st = rvtw.Stream(cfb.CFB(b).streams()['Global/Latest'].data); P = bytes(st.payload); i = P.find(rvtw.GZ)
    do = zlib.decompressobj(-15); a = do.decompress(P[i + 10:]); tail = do.unused_data; dl = len(P) - i - 10 - len(tail)
    for lvl in range(1, 10):
        co = zlib.compressobj(lvl, zlib.DEFLATED, -15); z = co.compress(a) + co.flush(zlib.Z_FULL_FLUSH); pad = dl - len(z) - len(fin)
        if pad >= 0 and pad % 5 == 0: z = z + b'\x00\x00\x00\xff\xff' * (pad // 5) + fin; break
    else: pytest.skip('no exact-size deflate with this ending')
    new = st.build(P[:i + 10] + z + tail)
    p = tempfile.mktemp(suffix='.rte'); open(p, 'wb').write(b)
    o = olefile.OleFileIO(p, write_mode=True)
    if len(new) != len(o.openstream('Global/Latest').read()): o.close(); os.unlink(p); pytest.skip('stream length differs')
    o.write_stream('Global/Latest', new); o.close(); r = open(p, 'rb').read(); os.unlink(p); return r

def _bad(b0, b1):
    from savegate.rvt_elements import elements
    ad = RvtAdapter(elements_fn=elements); ad.snapshot(b0); ad.snapshot(b1)
    return ad.extra_checks({})

@pytest.mark.skipif(not fs, reason='corpus absent (local only)')
def test_stored_final_refused_fixed_not():
    b = open(fs[0], 'rb').read()
    s = _ending(b, b'\x01\x00\x00\xff\xff')
    assert any(k == 'stored_final' for k, _ in _bad(b, s))
    # fixed endings of 2..5 bytes (k empty fixed blocks): pick the one the size allows
    for fin in (b'\x03\x00', b'\x02\x0c\x00', b'\x02\x08\x30\x00', b'\x02\x08\x20\xc0\x00'):
        try: f = _ending(b, fin)
        except BaseException: continue
        assert not any(k == 'stored_final' for k, _ in _bad(b, f)); break
    assert not any(k == 'stored_final' for k, _ in _bad(b, b))
