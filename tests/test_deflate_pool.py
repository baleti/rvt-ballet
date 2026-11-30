"""deflate_to_size: pooled compression gives the same bytes as serial, exact size, round trip (c4x-rvtdiff 396)."""
import os, sys, zlib, random
sys.path[:0] = [os.path.expanduser('~/rvt-research'), os.path.expanduser('~/rvt-research/write-lab')]
import pytest
rvtw = pytest.importorskip('rvtw')

def test_pool_equals_serial(monkeypatch):
    random.seed(3); raw = bytes(random.choice(b'abcdefgh') for _ in range(1_200_000))
    co = zlib.compressobj(6, zlib.DEFLATED, -15); n = len(co.compress(raw) + co.flush())
    for t in (n + 40, n + 3000):
        monkeypatch.setenv('WL_DEFLATE_THREADS', '1'); a = rvtw.deflate_to_size(raw, t)
        monkeypatch.setenv('WL_DEFLATE_THREADS', '4'); b = rvtw.deflate_to_size(raw, t)
        assert a == b and len(b) == t and zlib.decompress(b, -15) == raw


def test_streaming_matches_reference_and_pick(monkeypatch):
    """c4x-rvtdiff 396b: streaming best-candidate selector returns the same bytes as the old keep-all-36 list"""
    random.seed(5); raw = bytes(random.choice(b'abcdefghij') for _ in range(1_100_000))
    n = len(zlib.compressobj(9, zlib.DEFLATED, -15).compress(raw))
    target = n + 500
    combos = [(l, m, s) for l in range(1, 10) for m in (8, 9) for s in (zlib.Z_DEFAULT_STRATEGY, zlib.Z_FILTERED)]
    cands = []
    for l, m, s in combos:
        co = zlib.compressobj(l, zlib.DEFLATED, -15, m, s); z = co.compress(raw) + co.flush(zlib.Z_FULL_FLUSH)
        for fin in rvtw._FIXED_TAILS:
            pad = target - len(z) - len(fin)
            if pad >= 0 and pad % 5 == 0: cands.append((pad, l, m, s, fin, z))
    cands.sort(key=lambda x: x[:5]); c = cands[0]
    ref = c[5] + b'\x00\x00\x00\xff\xff' * (c[0] // 5) + c[4]
    monkeypatch.setenv('WL_DEFLATE_THREADS', '4'); got = rvtw.deflate_to_size(raw, target, pick=0)
    assert got == ref
    c1 = cands[1]; ref1 = c1[5] + b'\x00\x00\x00\xff\xff' * (c1[0] // 5) + c1[4]
    assert rvtw.deflate_to_size(raw, target, pick=1) == ref1
