"""deflate_blocks.final_type: 0 for a stream ending in an empty stored final block, 1/2 otherwise (synthetic; c4x-opusadds 2026-11-23)."""
import os, sys, zlib
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import deflate_blocks, rvtw
def test_final_types():
    raw = b'revit ' * 4000
    co = zlib.compressobj(9, zlib.DEFLATED, -15); z = co.compress(raw) + co.flush(zlib.Z_FULL_FLUSH)
    assert deflate_blocks.final_type(z + b'\x01\x00\x00\xff\xff') == 0
    assert deflate_blocks.final_type(z + b'\x03\x00') is None
    co = zlib.compressobj(9, zlib.DEFLATED, -15); assert deflate_blocks.final_type(co.compress(raw) + co.flush()) in (None, 1, 2)
    B, n = deflate_blocks.blocks(z + rvtw._FIXED_TAILS[3]); assert n == len(raw) and B[-1][0] == 1
if __name__ == '__main__': test_final_types(); print('ok')
