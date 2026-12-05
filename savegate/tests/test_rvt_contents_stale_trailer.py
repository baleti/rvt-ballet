"""c7x-rvtread queue 78: documents the CURRENT gate behaviour for a Contents gzip block whose trailer is stale (trailer size < inflated length, crc matches no prefix). 4 of 18 big real local files look like this (queue 75); the rule refuses them. Synthetic edit of an Autodesk sample, no client data. If the savegate owner relaxes the rule, flip STALE_IS_FLAGGED."""
import os, sys, struct, zlib, pytest
sys.path[:0] = [os.path.expanduser('~/rvt-research/write-lab'), os.path.expanduser('~/rvt-research')]
from savegate import adapters
import cfb
F = os.path.expanduser('~/rvt-research/corpus/2024/71_Construction-DefaultMetric.rte')
STALE_IS_FLAGGED = True
def _mut(tmp_path, fn):
    c = cfb.CFB(open(F, 'rb').read()); st = c.streams()['Contents']; h = bytearray(st.data)
    j = 16 + int.from_bytes(h[12:16], 'little') if h[4] == 28 else 82 + int.from_bytes(h[12:16], 'little')
    o = zlib.decompressobj(-15); r = o.decompress(bytes(h[j + 18:])); t0 = len(h[j + 18:]) - len(o.unused_data)
    st.data = fn(bytes(h), j, r, t0); p = str(tmp_path / 'x.rte'); cfb.write(c, p)
    return [e for e in adapters.RvtAdapter().source_damage(open(p, 'rb').read()) if 'Contents' in e]
@pytest.mark.skipif(not os.path.exists(F), reason='no corpus sample')
def test_stale_trailer_current_behaviour(tmp_path):
    def stale(h, j, r, t0):      # trailer claims a shorter payload than the stream inflates to
        return h[:j + 18 + t0] + struct.pack('<II', 0xdeadbeef, len(r) - 5) + h[j + 18 + t0 + 8:]
    assert bool(_mut(tmp_path, stale)) == STALE_IS_FLAGGED
@pytest.mark.skipif(not os.path.exists(F), reason='no corpus sample')
def test_equal_size_crc_mismatch_always_flagged(tmp_path):
    def bad(h, j, r, t0):
        return h[:j + 18 + t0] + struct.pack('<II', 0xdeadbeef, len(r)) + h[j + 18 + t0 + 8:]
    assert _mut(tmp_path, bad)
