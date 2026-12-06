"""Seeded gzip partition properties using synthetic in-memory bytes."""

import gzip
import random
import zlib

import pytest

from rvtballet.gzcheck import member_report


RAW_SIZES = (0, 1, 17, 18, 31, 32, 33, 511, 512, 513, 32767, 32768, 32769,
             65535, 65536, 65537)
FRAME_SIZES = (0, 1, 31, 32, 33, 220, 507, 508)


def padding(rng, size):
    # Keep incidental gzip signatures out of the opaque prefix and frames.
    return bytes(value & 0x7f for value in rng.randbytes(size))


def encode(raw, level):
    # mtime=0 keeps the synthetic stream deterministic.
    return gzip.compress(raw, compresslevel=level, mtime=0)


def flip(payload, offset, mask):
    return payload[:offset] + bytes([payload[offset] ^ mask]) + payload[offset + 1:]


@pytest.mark.parametrize("case", range(300))
def test_seeded_member_roundtrip(case):
    rng = random.Random(220_000 + case)
    size = RAW_SIZES[case] if case < len(RAW_SIZES) else rng.randrange(2049)
    originals = [rng.randbytes(size), rng.randbytes(rng.randrange(257))]
    originals.extend(rng.randbytes(rng.randrange(257)) for _ in range(rng.randrange(5)))
    members = [encode(raw, rng.choice((0, 1, 6, 9))) for raw in originals]

    for raw, member in zip(originals, members):
        assert gzip.decompress(member) == raw

    prefix = padding(rng, case % 35)
    payload = prefix + members[0]
    starts = [len(prefix)]
    ends = [len(payload)]
    # NOTE: The walk also resynchronizes across variable frames, although the
    # module docstring describes a fixed 32-byte frame.
    for index, member in enumerate(members[1:]):
        gap = FRAME_SIZES[(case + index) % len(FRAME_SIZES)]
        frame = padding(rng, gap)
        starts.append(len(payload) + len(frame))
        payload += frame + member
        ends.append(len(payload))

    count = len(members)
    clean = (count, [], None)
    assert member_report(payload) == clean
    assert member_report(payload, start=starts[0]) == clean

    # Separate edits by member so each reported index has an independent oracle.
    crc_index, size_index = rng.sample(range(count), 2)
    crc_offset = ends[crc_index] - rng.randint(5, 8)
    size_offset = ends[size_index] - rng.randint(1, 4)
    crc_mask, size_mask = (1 << rng.randrange(8) for _ in range(2))
    crc_only = flip(payload, crc_offset, crc_mask)
    size_only = flip(payload, size_offset, size_mask)
    assert member_report(crc_only) == (count, [crc_index], None)
    assert member_report(size_only) == (count, [size_index], None)

    damaged = flip(crc_only, size_offset, size_mask)
    assert damaged == flip(size_only, crc_offset, crc_mask)
    bad_indices = sorted((crc_index, size_index))
    expected = (count, bad_indices, None)
    first = member_report(damaged)
    assert first == expected
    assert member_report(damaged) == first
    assert member_report(damaged, start=starts[0]) == first

    # Starting at a known boundary and slicing there yield the same report
    # with indices relative to that boundary.
    index = rng.randrange(count)
    suffix = (count - index, [bad - index for bad in bad_indices if bad >= index], None)
    assert member_report(damaged, start=starts[index]) == suffix
    assert member_report(damaged[starts[index]:]) == suffix

    restored = flip(flip(damaged, crc_offset, crc_mask), size_offset, size_mask)
    assert restored == payload
    assert member_report(restored) == clean

    # Re-encoding the decoded bytes at a fixed level normalizes the members.
    canonical = [encode(raw, 6) for raw in originals]
    normalized = [encode(gzip.decompress(member), 6) for member in members]
    assert normalized == canonical
    assert [encode(gzip.decompress(member), 6) for member in normalized] == normalized
    frame = padding(rng, 32)
    assert member_report(frame.join(normalized)) == clean


@pytest.mark.parametrize("gap,seen", [(508, 2), (509, 1), (511, 1), (512, 1), (513, 1)])
def test_resync_window_edge(gap, seen):
    rng = random.Random(220_301)
    first = encode(rng.randbytes(0), 6)
    second = encode(rng.randbytes(1), 6)
    # NOTE: The full four-byte signature must fit inside the 512-byte window.
    assert member_report(first + padding(rng, gap) + second) == (seen, [], None)


@pytest.mark.parametrize("size", [0, 1, 17, 18, 512])
def test_nonmember_input_is_a_clean_layout_end(size):
    assert member_report(padding(random.Random(220_302), size)) == (0, [], None)


@pytest.mark.parametrize("damage", ["invalid-deflate", "missing-deflate-end", "short-trailer"])
def test_failed_member_stops_walk(damage):
    rng = random.Random(220_303)
    first = encode(rng.randbytes(1), 6)
    target = encode(rng.randbytes(64), 0)
    prefix = first + padding(rng, 32)
    if damage == "invalid-deflate":
        # Set BTYPE to the reserved value 3, keeping later members in the stream.
        damaged = flip(target, 10, (target[10] & 6) ^ 6)
        with pytest.raises(zlib.error):
            gzip.decompress(damaged)
        damaged += padding(rng, 32) + encode(rng.randbytes(1), 6)
    elif damage == "missing-deflate-end":
        damaged = target[:-9]
    else:
        damaged = target[:-1]

    assert member_report(prefix + damaged) == (1, [], 1)
    assert member_report(prefix + target) == (2, [], None)


@pytest.mark.xfail(strict=True, reason="A recognizable short member passes as clean layout end")
@pytest.mark.parametrize("remaining", [10, 17])
def test_short_member_sets_stop_index(remaining):
    rng = random.Random(220_304)
    first = encode(rng.randbytes(1), 6)
    second = encode(rng.randbytes(32), 0)
    payload = first + padding(rng, 32) + second[:remaining]
    assert member_report(payload) == (1, [], 1)
