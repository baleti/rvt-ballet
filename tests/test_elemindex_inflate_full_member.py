"""elemindex.Part.inflate must return the WHOLE gzip member even when the 24-byte segment header's inflated-length field is smaller
(c3x-opusdiag 2026-11-28, queue 43: on the Autodesk 2025 Electrical sample a Partitions/33 member inflates to 123761 B while its header
says 122001; the old il + 64 cap dropped the newest copies of 7 elements, so the viewer showed their OLD bodies). Synthetic, no sample."""
import os, sys, zlib
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from rvtballet import elemindex as X


class _Stub(X.Part):
    def __init__(s, blob): s.blob = blob
    def payload(s, a, n): return s.blob[a:a + n]


def _member(raw):
    c = zlib.compressobj(6, zlib.DEFLATED, -15); body = c.compress(raw) + c.flush()
    return b"\x1f\x8b\x08\x00\x00\x00\x00\x00\x00\x0b" + body + zlib.crc32(raw).to_bytes(4, "little") + len(raw).to_bytes(4, "little")


def test_inflate_ignores_short_header_length():
    raw = os.urandom(4000) + b"TAILRECORD" * 200       # the last 2000 bytes lie past the declared length
    m = _member(raw); P = _Stub(m)
    assert P.inflate((0, len(m), 4000)) == raw


def test_inflate_exact_header_length_unchanged():
    raw = bytes(range(256)) * 50; m = _member(raw)
    assert _Stub(m).inflate((0, len(m), len(raw))) == raw
