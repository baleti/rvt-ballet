"""Synthetic type and value coverage for the gzip partition walk."""

import gzip
import os
import random
import signal
import sys

import pytest

from rvtballet import gzcheck


class UnexpectedInputError(AssertionError):
    """A malformed argument escaped through a low-level operation."""


class UnreportedDamage(AssertionError):
    """Malformed input produced a clean-looking validation report."""


def _timeout(_signum, _frame):
    raise AssertionError("member_report exceeded the two-second call limit")


@pytest.fixture(scope="module")
def write_guard():
    # Audit hooks cannot be removed. This hook is inert outside a checked call.
    state = {"active": False, "attempt": None}
    write_flags = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND
    mutations = {
        "os.chmod", "os.chown", "os.link", "os.mkdir", "os.remove",
        "os.rename", "os.rmdir", "os.symlink", "os.truncate", "os.utime",
    }

    def audit(event, args):
        if not state["active"]:
            return
        # The in-memory validator has no reason to mutate even tmp_path.
        if event in mutations or (event == "open" and args[2] & write_flags):
            state["attempt"] = (event, args)
            raise AssertionError(f"member_report attempted filesystem mutation: {event}")

    sys.addaudithook(audit)
    return state


@pytest.fixture
def report(tmp_path, monkeypatch, write_guard):
    monkeypatch.chdir(tmp_path)
    previous = signal.signal(signal.SIGALRM, _timeout)
    try:
        def call(payload, start=None):
            write_guard.update(active=True, attempt=None)
            try:
                signal.setitimer(signal.ITIMER_REAL, 2)
                try:
                    return gzcheck.member_report(payload, start)
                except (AttributeError, TypeError, IndexError) as exc:
                    # The module documents no escaping exceptions. zlib.error
                    # is caught internally and represented by stop_index.
                    raise UnexpectedInputError(f"{type(exc).__name__}: {exc}") from exc
            finally:
                signal.setitimer(signal.ITIMER_REAL, 0)
                write_guard["active"] = False
                assert write_guard["attempt"] is None

        yield call
    finally:
        signal.signal(signal.SIGALRM, previous)


@pytest.fixture
def member():
    rng = random.Random(54)
    return gzip.compress(rng.randbytes(48), mtime=0)


def _exception_case(value, label, reason):
    return pytest.param(
        value, id=label,
        marks=pytest.mark.xfail(strict=True, raises=UnexpectedInputError, reason=reason),
    )


def _text_cases():
    rng = random.Random(5401)
    unicode_text = "".join(chr(rng.randrange(0x370, 0x400)) for _ in range(32))
    long_text = rng.randbytes(65536).hex()
    return [("empty-text", ""), ("unicode", unicode_text), ("long-text", long_text)]


@pytest.mark.parametrize("payload", [
    _exception_case(value, label, reason)
    for label, value, reason in [
        ("none", None, "None has no find method"),
        ("list", [], "list has no find method"),
        ("dict", {}, "dict has no find method"),
        ("memoryview", memoryview(b""), "memoryview has no find method"),
        *((label, value, "numeric payload has no find method") for label, value in [
            ("negative", -1), ("huge", 10**100), ("nan", float("nan")),
        ]),
        *((label, value, "str.find rejects the bytes signature")
          for label, value in _text_cases()),
    ]
])
def test_payload_types(report, payload):
    report(payload)


@pytest.mark.parametrize("start", [
    _exception_case(value, label, "start leaks TypeError from comparison or slicing")
    for label, value in [
        ("list", []), ("dict", {}), ("empty-bytes", b""), ("bytes", b"0"),
        ("fraction", 0.5),
        *_text_cases(),
    ]
])
def test_start_types(report, member, start):
    report(member, start)


@pytest.mark.parametrize("start", [
    pytest.param(value, id=label, marks=pytest.mark.xfail(
        strict=True, raises=UnreportedDamage, reason="invalid start bypasses validation"
    ))
    for label, value in [
        ("negative", -1), ("huge", 10**100), ("nan", float("nan")),
        ("positive-infinity", float("inf")), ("negative-infinity", -float("inf")),
    ]
])
def test_invalid_start_cannot_hide_member(report, member, start):
    if report(member, start) == (0, [], None):
        raise UnreportedDamage("invalid start returned a clean empty report")


@pytest.mark.xfail(strict=True, raises=UnreportedDamage,
                   reason="explicit start bypasses payload type checking")
def test_explicit_start_does_not_accept_empty_list(report):
    if report([], 0) == (0, [], None):
        raise UnreportedDamage("list payload returned a clean empty report")


@pytest.mark.parametrize("container", [bytes, bytearray])
def test_binary_inputs(report, member, container):
    assert report(container()) == (0, [], None)
    assert report(container(member), None) == (1, [], None)
    assert report(container(member), 0) == (1, [], None)
    assert report(container(member), len(member)) == (0, [], None)


def test_seeded_binary_walk(report):
    rng = random.Random(5402)
    for _ in range(24):
        noise = rng.randbytes(rng.randrange(128))
        assert report(noise) == (0, [], None)
        raw = rng.randbytes(rng.randrange(96))
        valid = gzip.compress(raw, mtime=0)
        broken = bytearray(valid)
        broken[-rng.choice((8, 4))] ^= 1 << rng.randrange(8)
        frame = rng.randbytes(rng.choice((32, 80)))
        # NOTE: The implementation resyncs across non-32-byte frames too.
        assert report(noise + valid + frame + broken) == (2, [1], None)

    assert report(rng.randbytes(65536)) == (0, [], None)


def test_recognized_member_with_missing_trailer(report, member):
    assert report(member[:-1]) == (0, [], 0)


def test_invalid_deflate_reports_stop(report, member):
    broken = bytearray(member)
    broken[10] |= 0b110  # Set the first deflate block type to the reserved value.
    assert report(broken) == (0, [], 0)


def test_end_of_layout_after_valid_member(report, member):
    tail = random.Random(5403).randbytes(32)
    # NOTE: The module doc groups layout end with inflate failure. An
    # ordinary layout end after a valid member actually leaves stop_index None.
    assert report(member + tail) == (1, [], None)


@pytest.mark.parametrize("length", [4, 10, 17])
@pytest.mark.xfail(strict=True, raises=UnreportedDamage,
                   reason="short recognized member is skipped without a stop index")
def test_short_next_member_is_flagged(report, member, length):
    frame = random.Random(5404).randbytes(32)
    if report(member + frame + member[:length]) != (1, [], 1):
        raise UnreportedDamage("truncated second member was not reported at index 1")
