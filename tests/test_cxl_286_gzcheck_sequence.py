"""Exercise the gzip partition walker using only seeded in-memory data."""

import gzip
import os
import random
import sys

import pytest

from rvtballet import gzcheck


MAGIC = b"\x1f\x8b\x08\x00"
FRAME_SIZE = 32
DEFAULT_GAP = 512
CONTAINER_TYPES = (dict, list, set, tuple, frozenset, bytearray, bytes)


def noise(rng, size):
    # Frame and prefix noise must not introduce an unintended gzip signature.
    return bytes(rng.randrange(32, 256) for _ in range(size))


def member(rng, status):
    raw = rng.randbytes(rng.randrange(12, 80))
    encoded = bytearray(gzip.compress(raw, mtime=0))
    if status == "crc":
        encoded[-8] ^= 1 << rng.randrange(8)
    elif status == "size":
        encoded[-4] ^= 1 << rng.randrange(8)
    elif status == "deflate":
        encoded[10] |= 0b110  # Reserved DEFLATE block type.
    elif status == "trailer":
        del encoded[-rng.randrange(1, 9):]
    return bytes(encoded)


def partition(rng, statuses, frames):
    payload = bytearray(noise(rng, rng.randrange(1, 24)))
    offsets = []
    for index, status in enumerate(statuses):
        if index:
            payload.extend(noise(rng, frames[index - 1]))
        offsets.append(len(payload))
        payload.extend(member(rng, status))
    return bytes(payload), offsets


def expected_report(statuses, frames, first, maxgap):
    """Predict the report from the generated layout and injected faults."""
    bad = []
    for index in range(first, len(statuses)):
        if index > first:
            frame = frames[index - 1]
            # NOTE: Variable frames can be crossed if all four signature
            # bytes fit in the search window, despite the module docstring
            # describing a walk that stops when the 32-byte layout ends.
            if frame != FRAME_SIZE and frame + len(MAGIC) > maxgap:
                return index - first, bad, None
        seen = index - first
        status = statuses[index]
        if status in ("deflate", "trailer"):
            return seen, bad, seen
        if status in ("crc", "size"):
            bad.append(seen)
    # NOTE: Ordinary layout exhaustion returns None, with no stop index.
    return len(statuses) - first, bad, None


def module_containers():
    return {
        name: len(value)
        for name, value in vars(gzcheck).items()
        if not name.startswith("__") and isinstance(value, CONTAINER_TYPES)
    }


def exercise_sequence(seed, monkeypatch):
    rng = random.Random(seed)
    operations = [
        "implicit", "explicit", "crc", "size", "deflate", "trailer",
        "empty", "missing", "off_target", "type_error", "repeat", "reset",
    ]
    baseline = module_containers()
    previous = None
    with monkeypatch.context() as settings:
        gap = DEFAULT_GAP
        for _ in range(2):
            rng.shuffle(operations)
            for operation in operations:
                if operation == "reset":
                    settings.undo()
                    gap = DEFAULT_GAP
                    case = previous
                elif operation == "repeat":
                    case = previous
                else:
                    statuses = ["good"] * rng.randrange(2, 6)
                    frames = [rng.choice((0, 32, 220, 508, 509)) for _ in statuses[1:]]
                    first = 0
                    if operation == "explicit":
                        first = rng.randrange(1, len(statuses))
                    elif operation in ("crc", "size", "deflate", "trailer"):
                        damaged = rng.randrange(len(statuses))
                        statuses[damaged] = operation
                        frames[:damaged] = [FRAME_SIZE] * damaged
                        if operation in ("deflate", "trailer"):
                            statuses = statuses[:damaged + 1]
                    payload, offsets = partition(rng, statuses, frames)
                    start = offsets[first] if operation == "explicit" else None
                    if operation == "empty":
                        payload, statuses = b"", []
                    elif operation == "missing":
                        payload, statuses = noise(rng, 80), []
                    elif operation == "off_target":
                        start = rng.choice((-1, 0, len(payload)))
                        statuses = []
                    elif operation == "type_error":
                        start = str(offsets[0])
                    case = payload, start, statuses, frames, first

                if case is None:
                    case = b"", None, [], [], 0
                if operation == "implicit":
                    gap = rng.choice((32, 224))
                    settings.setattr(gzcheck, "MAXGAP", gap)
                previous = case
                payload, start, statuses, frames, first = case
                if isinstance(start, str):
                    for _ in range(2):
                        with pytest.raises(TypeError):
                            gzcheck.member_report(payload, start)
                else:
                    expected = expected_report(statuses, frames, first, gap)
                    actual = gzcheck.member_report(payload, start)
                    assert actual == expected, (seed, operation, gap, statuses, frames)
                    # Mutating the returned list must not affect an identical call.
                    actual[1].append(-1)
                    assert gzcheck.member_report(payload, start) == expected
                assert module_containers() == baseline
    assert gzcheck.MAXGAP == DEFAULT_GAP


@pytest.mark.parametrize("seed", [286, 1493, 8219])
def test_seeded_member_report_sequence(seed, monkeypatch):
    exercise_sequence(seed, monkeypatch)


@pytest.mark.skipif(sys.platform != "linux", reason="requires Linux /proc/self/fd")
def test_member_report_sequence_does_not_leak_descriptors(monkeypatch):
    fd_path = "/proc/self/fd"
    if not os.path.isdir(fd_path):
        pytest.skip("procfs descriptor directory is unavailable")
    before = len(os.listdir(fd_path))
    exercise_sequence(3481, monkeypatch)
    assert len(os.listdir(fd_path)) == before


@pytest.mark.xfail(
    strict=True,
    raises=AssertionError,
    reason="A truncated member with a complete signature is silently skipped",
)
def test_reports_truncated_member_at_frame_boundary():
    rng = random.Random(286)
    payload, offsets = partition(rng, ["good", "good"], [FRAME_SIZE])
    second_member = offsets[1]
    truncated = payload[:second_member + rng.randrange(10, 18)]
    assert gzcheck.member_report(truncated) == (1, [], 1)
