"""Characterize the gzip partition walk with deterministic in-memory data."""

import random
import struct
import zlib

import pytest

from rvtballet.gzcheck import member_report


def _random_bytes(rng, size):
    return bytes(rng.getrandbits(8) for _ in range(size))


def _member(rng, *, crc_delta=0, size_delta=0):
    raw = _random_bytes(rng, 24)
    compressor = zlib.compressobj(wbits=-15)
    deflate = compressor.compress(raw) + compressor.flush()
    header = b"\x1f\x8b\x08\x00" + _random_bytes(rng, 6)
    trailer = struct.pack("<II", zlib.crc32(raw) ^ crc_delta, len(raw) + size_delta)
    return header + deflate + trailer


def _assert_report(report, expected):
    assert type(report) is tuple
    assert report == expected
    seen, bad, stop = report
    assert type(seen) is int
    assert type(bad) is list
    assert all(type(index) is int for index in bad)
    assert type(stop) is type(expected[2])


def test_member_report_checks_trailers_and_resynchronizes():
    rng = random.Random(5501)
    first = _member(rng)
    bad_crc = _member(rng, crc_delta=1)
    bad_size = _member(rng, size_delta=1)
    payload = (
        _random_bytes(rng, 11)
        + first
        + _random_bytes(rng, 32)
        + bad_crc
        + _random_bytes(rng, 508)
        + bad_size
    )

    # NOTE: The module docstring describes a 32-byte layout, but the walk
    # resynchronizes when the entire next signature fits in its search window.
    _assert_report(member_report(payload), (3, [1, 2], None))


def test_member_report_leaves_signature_crossing_search_boundary_unvisited():
    rng = random.Random(5502)
    payload = _member(rng) + _random_bytes(rng, 509) + _member(rng)

    _assert_report(member_report(payload), (1, [], None))


def test_member_report_empty_payload():
    _assert_report(member_report(b""), (0, [], None))


def test_member_report_missing_trailer_at_explicit_start():
    rng = random.Random(5503)
    first = _member(rng)
    truncated = _member(rng)[:-1]
    payload = first + truncated

    _assert_report(member_report(payload, start=len(first)), (0, [], 0))


def test_member_report_rejects_noninteger_start():
    rng = random.Random(5504)

    with pytest.raises(TypeError, match="slice indices"):
        member_report(_member(rng), start=0.5)


@pytest.fixture
def short_framed_member():
    rng = random.Random(5505)
    return _member(rng) + _random_bytes(rng, 32) + _member(rng)[:17]


def test_member_report_silently_ignores_short_framed_member(short_framed_member):
    # NOTE: A recognizable second member with fewer than 18 bytes is skipped
    # without a stop index, even at the expected offset after the frame.
    _assert_report(member_report(short_framed_member), (1, [], None))


@pytest.mark.xfail(
    strict=True,
    raises=AssertionError,
    reason="A recognized truncated member should set stop_index",
)
def test_member_report_should_flag_short_framed_member(short_framed_member):
    _assert_report(member_report(short_framed_member), (1, [], 1))
