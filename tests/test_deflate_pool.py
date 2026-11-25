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
