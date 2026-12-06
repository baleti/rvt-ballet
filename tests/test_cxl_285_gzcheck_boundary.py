"""Boundary tests for the in-memory Revit partition gzip walk."""

import random
import struct
from types import SimpleNamespace
import zlib

import pytest

from rvtballet import gzcheck


MAGIC = b"\x1f\x8b\x08\x00"
UINT32 = 2**32
LARGE = (2**31 - 1, 2**31, UINT32 - 1, UINT32, 2**63)


def neighbors(*values):
    return sorted({value + delta for value in values for delta in (-1, 0, 1)})


def noise(size, seed=285):
    rng = random.Random(seed)
    data = bytes(rng.getrandbits(8) for _ in range(size))
    assert MAGIC not in data
    return data


def header():
    # MTIME is arbitrary. Zero XFL and OS keep the fixture's header canonical.
    return MAGIC + noise(4) + bytes(2)


def member(raw=b"", *, crc=None, isize=None, wbits=-15):
    compressor = zlib.compressobj(wbits=wbits)
    deflate = compressor.compress(raw) + compressor.flush()
    trailer = struct.pack(
        "<II",
        zlib.crc32(raw) if crc is None else crc,
        len(raw) if isize is None else isize,
    )
    return header() + deflate + trailer


@pytest.mark.parametrize("start", sorted(set(neighbors(0, 7, 18, *LARGE))))
def test_explicit_start(start):
    empty = member()
    payload = noise(7) + empty
    assert gzcheck.member_report(payload, start) == (
        (1, [], None) if start == 7 else (0, [], None)
    )


@pytest.mark.parametrize("prefix", [0, 1, 3, 4, 5, 9, 10, 11])
def test_auto_start_at_signature(prefix):
    assert gzcheck.member_report(noise(prefix) + member()) == (1, [], None)


@pytest.mark.parametrize("index, delta", [(i, d) for i in range(4) for d in (-1, 0, 1)])
def test_each_signature_byte(index, delta):
    payload = bytearray(member())
    payload[index] = (payload[index] + delta) % 256
    assert gzcheck.member_report(bytes(payload)) == (
        (1, [], None) if delta == 0 else (0, [], None)
    )


@pytest.mark.parametrize("size", sorted(set([0, 1] + neighbors(4, 8, 10, 18, 20))))
@pytest.mark.parametrize("prefix", [0, 7])
def test_member_length_gate(size, prefix):
    empty = member()
    assert len(empty) == 20
    payload = noise(prefix) + (empty + noise(1))[:size]
    # NOTE: Below 18 remaining bytes the loop never attempts inflation,
    # even if a complete signature is present.
    if size < 18:
        expected = (0, [], None)
    elif size < 20:
        expected = (0, [], 0)
    else:
        expected = (1, [], None)
    assert gzcheck.member_report(payload) == expected


@pytest.mark.parametrize("trailer_size", [0, 1, 7, 8, 9])
def test_trailer_length_after_deflate_eof(trailer_size):
    intact = member(noise(41))
    payload = intact[:-8] + (intact[-8:] + noise(1))[:trailer_size]
    assert gzcheck.member_report(payload) == (
        (0, [], 0) if trailer_size < 8 else (1, [], None)
    )


@pytest.mark.parametrize("failure", ["incomplete-deflate", "invalid-deflate"])
@pytest.mark.parametrize("index", [0, 1, 2])
def test_stop_index_after_complete_members(failure, index):
    joined = member(noise(11)) + noise(32)
    if failure == "incomplete-deflate":
        broken = member(noise(41))[:18]
    else:
        # BTYPE 3 is reserved. Set the two BTYPE bits in a seeded byte.
        broken = header() + bytes([noise(1)[0] | 0b110]) + noise(7)
    assert gzcheck.member_report(joined * index + broken) == (index, [], index)


@pytest.mark.parametrize("size", [0, 1] + neighbors(2**14, 2**15, 2**16))
@pytest.mark.parametrize("wbits", [-14, -15])
def test_raw_deflate_near_window_sizes(size, wbits):
    assert gzcheck.member_report(member(noise(size), wbits=wbits)) == (1, [], None)


def test_zlib_wrapper_refused():
    assert gzcheck.member_report(member(noise(41), wbits=15)) == (0, [], 0)


def test_inflater_uses_raw_deflate_max_window(monkeypatch):
    calls = []

    def decompressobj(wbits):
        calls.append(wbits)
        return zlib.decompressobj(wbits)

    monkeypatch.setattr(
        gzcheck, "zlib",
        SimpleNamespace(decompressobj=decompressobj, crc32=zlib.crc32, error=zlib.error),
    )
    assert gzcheck.member_report(member()) == (1, [], None)
    assert calls == [-15]


@pytest.mark.parametrize(
    "gap, count",
    [(0, 2), (1, 2), (31, 2), (32, 2), (33, 2), (219, 2), (220, 2), (221, 2),
     (507, 2), (508, 2), (512, 1), (513, 1)],
)
def test_frame_gap(gap, count):
    # NOTE: The walker also scans for a signature across non-32-byte frames.
    payload = member() + noise(gap) + member(noise(9))
    assert gzcheck.member_report(payload) == (count, [], None)


@pytest.mark.xfail(
    strict=True, raises=AssertionError,
    reason="The search requires all four magic bytes inside the 512-byte window",
)
@pytest.mark.parametrize("gap", [509, 510, 511])
def test_resync_checks_member_starts_inside_gap_limit(gap):
    first = member()
    second = member(noise(9), isize=10)
    assert gzcheck.member_report(first + noise(gap) + second) == (2, [1], None)


@pytest.mark.xfail(
    strict=True, raises=AssertionError,
    reason="The minimum-size guard silently skips a truncated next member",
)
@pytest.mark.parametrize("remaining", [4, 5, 17])
def test_truncated_next_member_reports_stop(remaining):
    payload = member() + noise(32) + member()[:remaining]
    assert gzcheck.member_report(payload) == (1, [], 1)


@pytest.mark.parametrize("size", sorted(set([0, 1] + neighbors(4, 8, 10, 18, 32, 512))))
def test_matching_trailer_fields(size):
    assert gzcheck.member_report(member(noise(size))) == (1, [], None)


TRAILER_VALUES = [
    value for value in neighbors(0, 2**31 - 1, 2**31, UINT32 - 1, UINT32, 2**63)
    if 0 <= value < UINT32
]


@pytest.mark.parametrize("field", ["crc", "isize"])
@pytest.mark.parametrize("value", TRAILER_VALUES)
def test_uint32_trailer_mismatch(field, value):
    raw = noise(11)
    payload = member(raw, **{field: value})
    assert gzcheck.member_report(payload) == (1, [0], None)


@pytest.mark.parametrize("index", [0, 1, 2])
@pytest.mark.parametrize("field", ["crc", "isize"])
@pytest.mark.parametrize("delta", [-1, 0, 1])
def test_trailer_equality_and_bad_indices(index, field, delta):
    raw = noise(11)
    expected = {"crc": zlib.crc32(raw), "isize": len(raw)}
    parts = [member(raw)] * 3
    parts[index] = member(raw, **{field: expected[field] + delta})
    assert gzcheck.member_report(noise(32).join(parts)) == (
        3, [index] if delta else [], None
    )


def test_bad_indices_survive_a_later_stop():
    raw = noise(11)
    bad_crc = member(raw, crc=zlib.crc32(raw) ^ 1)
    bad_size = member(raw, isize=12)
    truncated = member(raw)[:-8]
    payload = noise(32).join([bad_crc, member(raw), bad_size]) + noise(32) + truncated
    assert gzcheck.member_report(payload) == (3, [0, 2], 3)


@pytest.mark.parametrize("logical_size", sorted({0, 1, *LARGE, *neighbors(*LARGE)}))
def test_isize_wrap_without_large_allocation(monkeypatch, logical_size):
    raw = noise(11)
    payload = member(raw, isize=logical_size % UINT32)
    wrong = member(raw, isize=(logical_size + 1) % UINT32)

    def logical_len(value):
        return logical_size if value == raw else len(value)

    # Exercise real inflation and trailer parsing. Substitute only the
    # reported length of the tiny inflated bytes at the comparison.
    monkeypatch.setattr(gzcheck, "len", logical_len, raising=False)
    assert gzcheck.member_report(payload) == (1, [], None)
    assert gzcheck.member_report(wrong) == (1, [0], None)
