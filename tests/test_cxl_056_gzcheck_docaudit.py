"""Audit the partition gzip walk with in-memory, seeded fixtures."""

import gzip
import random
import struct
import zlib

import pytest

from rvtballet.gzcheck import member_report


MAGIC = bytes.fromhex("1f8b0800")


@pytest.fixture
def rng():
    return random.Random(56)


def frame(rng, length):
    data = rng.randbytes(length)
    assert MAGIC not in data
    return data


def member(rng, *, size=73, crc_flip=0, size_flip=0, level=6):
    raw = rng.randbytes(size)
    # RFC 1952 fields surround seed-derived raw DEFLATE and trailer values.
    header = MAGIC + rng.randbytes(4) + bytes((0, 255))
    compressor = zlib.compressobj(level=level, wbits=-15)
    body = compressor.compress(raw) + compressor.flush()
    trailer = struct.pack(
        "<II", zlib.crc32(raw) ^ crc_flip, len(raw) ^ size_flip
    )
    return header + body + trailer


def test_member_layout_and_normal_32_byte_walk(rng):
    first = member(rng, size=0)
    second = member(rng, size=513)
    for encoded in (first, second):
        assert encoded[:4] == MAGIC
        raw = gzip.decompress(encoded)
        assert zlib.decompress(encoded[10:-8], -15) == raw
        assert struct.unpack("<II", encoded[-8:]) == (zlib.crc32(raw), len(raw))
    payload = frame(rng, 41) + first + frame(rng, 32) + second
    assert member_report(payload) == (2, [], None)


def test_reports_each_bad_trailer_once_in_walk_order(rng):
    members = [
        member(rng),
        member(rng, crc_flip=1),
        member(rng),
        member(rng, size_flip=1 << 31),
        member(rng, crc_flip=1 << 31, size_flip=1),
    ]
    payload = frame(rng, 32).join(members)
    assert member_report(payload) == (5, [1, 3, 4], None)


def test_flipped_stored_deflate_byte_is_detected_by_crc(rng):
    encoded = bytearray(member(rng, level=0))
    # Skip the 10-byte gzip header and the 5-byte stored-block header.
    encoded[15] ^= 1
    assert member_report(bytes(encoded)) == (1, [0], None)


@pytest.mark.parametrize(
    "gap, expected",
    [(0, 2), (31, 2), (32, 2), (33, 2), (220, 2), (508, 2),
     (509, 1), (510, 1), (511, 1), (512, 1)],
)
def test_resync_window_and_unreached_members(rng, gap, expected):
    payload = member(rng) + frame(rng, gap) + member(rng, crc_flip=1)
    # NOTE: The walk resyncs off the 32-byte layout. All four magic bytes
    # must fit inside the 512-byte slice, so starts at 509-511 are missed.
    assert member_report(payload) == (expected, [1] if expected == 2 else [], None)


def test_preferred_32_byte_offset_bypasses_earlier_magic(rng):
    gap = frame(rng, 7) + MAGIC + frame(rng, 21)
    assert member_report(member(rng) + gap + member(rng)) == (2, [], None)


def test_fallback_takes_first_magic_even_when_it_is_in_frame_data(rng):
    decoy = member(rng)
    payload = member(rng) + frame(rng, 40) + decoy + frame(rng, 32) + member(rng)
    # NOTE: Relative to a fixture with two intended members, a valid member
    # embedded in frame data is indistinguishable and can raise the count.
    assert member_report(payload) == (3, [], None)


def test_explicit_start_is_a_byte_offset_and_resets_indexes(rng):
    first = member(rng)
    second = member(rng, crc_flip=1)
    payload = first + frame(rng, 32) + second
    assert member_report(payload, start=len(first) + 32) == (1, [0], None)
    assert member_report(payload, start=1) == (0, [], None)


def test_clean_layout_end_and_missing_magic_have_no_stop_index(rng):
    unrelated = frame(rng, 100)
    assert member_report(b"") == (0, [], None)
    assert member_report(unrelated) == (0, [], None)
    # NOTE: Ordinary layout end does not identify a failed member.
    assert member_report(member(rng) + unrelated) == (1, [], None)


def test_deflate_error_stops_and_does_not_resync_past_failure(rng):
    bad = bytearray(member(rng))
    bad[10] |= 0x06  # Reserved DEFLATE block type, guaranteed zlib.error.
    with pytest.raises(zlib.error):
        zlib.decompress(bad[10:-8], -15)
    gap = frame(rng, 32)
    payload = gap.join((member(rng, crc_flip=1), bad, member(rng, size_flip=1)))
    assert member_report(payload) == (1, [0], 1)


@pytest.mark.parametrize("ending", ["unfinished-deflate", "short-trailer"])
def test_incomplete_candidates_have_stop_index(rng, ending):
    encoded = member(rng, level=0)
    tail = encoded[:18] if ending == "unfinished-deflate" else encoded[:-1]
    decoder = zlib.decompressobj(-15)
    decoder.decompress(tail[10:])
    assert decoder.eof == (ending == "short-trailer")
    # NOTE: These failures share a stop index even though the latter inflates.
    assert member_report(member(rng) + frame(rng, 32) + tail) == (1, [], 1)


@pytest.fixture
def short_tail(rng):
    encoded = member(rng, size=0)
    assert len(encoded) == 20
    return member(rng) + frame(rng, 32) + encoded[:17]


def test_short_recognizable_candidate_actual_behavior(short_tail):
    # NOTE: With fewer than 18 bytes left, a recognized candidate is skipped.
    assert member_report(short_tail) == (1, [], None)


@pytest.mark.xfail(strict=True, reason="Recognizable truncated member disappears from report")
def test_short_recognizable_candidate_should_report_damage(short_tail):
    assert member_report(short_tail) == (1, [], 1)
