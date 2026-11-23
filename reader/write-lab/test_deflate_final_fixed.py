"""rvtw.deflate_to_size (exact-size re-deflate) must end with an empty FIXED final block like Revit's own streams, never an empty STORED
final block: c4x-opusadds 2026-11-23, 11 re-stored Global/Latest outputs judged in the Revit VM: 8/8 with a stored final block FAIL,
3/3 with a fixed final block PASS. Synthetic data; fails on the old padder (stored ending picked whenever size mod 5 allowed it)."""
import os, sys, zlib
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rvtw
def test_every_size_ends_fixed_final():
    raw = bytes(range(256)) * 300 + os.urandom(3000)
    base = len(zlib.compress(raw, 9)) + 2
    for tgt in range(base, base + 15):
        z = rvtw.deflate_to_size(raw, tgt)
        assert len(z) == tgt and zlib.decompressobj(-15).decompress(z) == raw
        assert not z.endswith(b'\x01\x00\x00\xff\xff'), (tgt, z[-6:].hex())
        assert any(z.endswith(t) for t in rvtw._FIXED_TAILS), (tgt, z[-6:].hex())
if __name__ == '__main__': test_every_size_ends_fixed_final(); print('ok')
