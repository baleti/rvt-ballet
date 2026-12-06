"""Exercise gzip partition damage using only seeded, in-memory inputs."""
import gzip
import random
import zlib
from types import SimpleNamespace

import pytest

from rvtballet import gzcheck


def member(seed):
    raw = random.Random(seed).randbytes(64)
    return gzip.compress(raw, compresslevel=0, mtime=0)


@pytest.fixture
def partition(tmp_path):
    inputs = []

    def build(*members, gap=32):
        frame = random.Random(219).randbytes(gap)
        original = frame.join(members)
        payload = bytearray(original)
        inputs.append((payload, original))
        return payload

    yield build

    assert list(tmp_path.iterdir()) == []
    for payload, original in inputs:
        assert payload == original


def test_invalid_deflate_stops_before_later_member(partition):
    damaged = bytearray(member(2))
    # Set the first DEFLATE block type to the reserved value (binary 11).
    damaged[10] |= 0b110
    payload = partition(member(1), damaged, member(3))

    with pytest.raises(zlib.error, match="invalid block type"):
        zlib.decompressobj(-15).decompress(damaged[10:])
    # The handler reports the failing member index and discards the message.
    assert gzcheck.member_report(payload) == (1, [], 1)


@pytest.mark.parametrize("error_type", [OSError, PermissionError, KeyboardInterrupt])
def test_non_zlib_failure_propagates(partition, monkeypatch, error_type):
    payload = partition(member(1))
    error = error_type("injected inflate failure")

    def fail(data):
        assert data == payload[10:]
        raise error

    monkeypatch.setattr(
        gzcheck, "zlib",
        SimpleNamespace(
            decompressobj=lambda wbits: SimpleNamespace(decompress=fail),
            error=zlib.error,
        ),
    )
    with pytest.raises(error_type, match="injected inflate failure") as caught:
        gzcheck.member_report(payload)
    assert caught.value is error


@pytest.mark.parametrize(
    "cut", [9, 1], ids=["incomplete-deflate", "incomplete-trailer"],
)
def test_truncated_member_reports_stop_index(partition, cut):
    payload = partition(member(1), member(2)[:-cut])
    assert gzcheck.member_report(payload) == (1, [], 1)


@pytest.mark.parametrize("offset", [-8, -4], ids=["crc32", "isize"])
def test_bad_trailer_is_reported_and_walk_continues(partition, offset):
    damaged = bytearray(member(2))
    damaged[offset] ^= 1
    # NOTE: The walk can resync across a non-32-byte frame despite the docstring.
    payload = partition(member(1), damaged, member(3), gap=40)
    assert gzcheck.member_report(payload) == (3, [1], None)


@pytest.mark.xfail(strict=True, reason="Short gzip member with intact magic is silently skipped")
def test_short_recognizable_member_reports_stop_index(partition):
    payload = partition(member(1), member(2)[:17])
    # NOTE: The current report is (1, [], None) because of the 18-byte guard.
    assert gzcheck.member_report(payload) == (1, [], 1)
