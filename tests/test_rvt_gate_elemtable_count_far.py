"""c3x-rvtread 2026-11-14: an ElemTable row count off by far more than 8 rows (valid gzip + page ECC) passed source_damage; +-1 was already refused.
Local corpus only (Autodesk 2024 Construction template). Run: python3 -m pytest tests/test_rvt_gate_elemtable_count_far.py"""
import os, sys, glob, struct, zlib, pytest
from savegate.adapters import RvtAdapter
WL = os.path.expanduser('~/rvt-research/write-lab')
fs = glob.glob(os.path.expanduser('~/rvt-research/corpus/2024/*Construction*.rte'))
pytestmark = pytest.mark.skipif(not fs, reason='corpus absent (local only)')

def _damage(dl):
    sys.path.insert(0, WL); import cfb, rvtw
    import tempfile
    c = cfb.CFB(open(fs[0], 'rb').read()); e = c.streams()['Global/ElemTable']; s = rvtw.Stream(e.data); p = s.payload; i = p.find(b'\x1f\x8b')
    do = zlib.decompressobj(31); raw = bytearray(do.decompress(p[i:])); tail = do.unused_data
    struct.pack_into('<I', raw, 2, struct.unpack_from('<I', raw, 2)[0] + dl)
    co = zlib.compressobj(9, zlib.DEFLATED, 31); gz = co.compress(bytes(raw)) + co.flush()
    e.data = s.build(p[:i] + gz + tail); q = tempfile.mktemp(suffix='.rte'); cfb.write(c, q)
    try: return RvtAdapter().source_damage(open(q, 'rb').read())
    finally: os.unlink(q)

def test_untouched_rebuild_passes(): assert _damage(0) == []
@pytest.mark.parametrize('dl', [1, -1, 9, -9, 1000, -1000])
def test_count_off_refused(dl): assert _damage(dl)

def _flip(off):
    sys.path.insert(0, WL); import cfb, rvtw, tempfile
    c = cfb.CFB(open(fs[0], 'rb').read()); e = c.streams()['Global/ElemTable']; s = rvtw.Stream(e.data); p = s.payload; i = p.find(b'\x1f\x8b')
    do = zlib.decompressobj(31); raw = bytearray(do.decompress(p[i:])); tail = do.unused_data
    raw[off if off >= 0 else len(raw) + off] ^= 1
    co = zlib.compressobj(9, zlib.DEFLATED, 31); gz = co.compress(bytes(raw)) + co.flush()
    e.data = s.build(p[:i] + gz + tail); q = tempfile.mktemp(suffix='.rte'); cfb.write(c, q)
    try: return RvtAdapter().source_damage(open(q, 'rb').read())
    finally: os.unlink(q)

@pytest.mark.parametrize('off', [-1, -5, -19])
def test_tail_flip_refused(off): assert _flip(off)
