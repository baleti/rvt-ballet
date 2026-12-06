"""Synthetic error-path tests for fastquery."""

import copy
import ctypes
import ctypes.util
import errno
import gzip
import os
import random
import zlib
from types import SimpleNamespace

import pytest

from rvtballet import fastquery as fq


@pytest.fixture(autouse=True)
def isolated_query(monkeypatch, tmp_path):
    monkeypatch.setattr(fq, "_G", {})
    yield
    assert not list(tmp_path.iterdir())


@pytest.fixture
def source(tmp_path):
    path = tmp_path / "input.bin"
    data = random.Random(207).randbytes(64)
    path.write_bytes(data)
    before = path.stat()
    try:
        yield path
    finally:
        assert path.read_bytes() == data
        after = path.stat()
        assert (after.st_size, after.st_mtime_ns, after.st_ino) == (
            before.st_size, before.st_mtime_ns, before.st_ino
        )
        assert list(tmp_path.iterdir()) == [path]
        path.unlink()


def raises_error(error):
    def fail(*args, **kwargs):
        raise error

    return fail


@pytest.mark.parametrize(
    "fault, message",
    [
        ("fstat", "cannot stat it any more: synthetic stat denial"),
        ("stat", "cannot stat it any more: synthetic stat denial"),
        ("open-size", "size/modification time of the open file changed"),
        ("path-size", "the path now points at a different file"),
        ("path-inode", "the path now points at a different file"),
    ],
)
def test_consistent_detects_stat_failures(source, monkeypatch, fault, message):
    with source.open("rb") as handle:
        st0 = fq._stamp(os.fstat(handle.fileno()))
        state = {"fd": handle.fileno(), "path": source, "st0": st0}
        before = state.copy()
        stamp = dict(zip(("st_size", "st_mtime_ns", "st_ino", "st_dev"), st0))
        with monkeypatch.context() as patch:
            if fault in ("stat", "fstat"):
                patch.setattr(
                    fq.os, fault, raises_error(PermissionError("synthetic stat denial"))
                )
            else:
                key = "st_ino" if fault == "path-inode" else "st_size"
                observed = SimpleNamespace(**{**stamp, key: stamp[key] + 1})
                target = "fstat" if fault == "open-size" else "stat"
                patch.setattr(fq.os, target, lambda _: observed)
            with pytest.raises(fq.FileChanged, match=message) as caught:
                fq.consistent(state)
        if fault in ("stat", "fstat"):
            assert isinstance(caught.value.__context__, PermissionError)
        assert state == before


@pytest.fixture
def schema(monkeypatch):
    state = {
        "W": 8,
        "cls": [{"name": "ArcWall"}],
        "cnames": {12: "ArcWall"},
        "catnames": {-200: "Synthetic Unmapped"},
    }
    before = copy.deepcopy(state)
    monkeypatch.setattr(fq, "_setup", lambda path, log: state)
    fq._G.update(state)
    yield state
    assert state == before


@pytest.mark.parametrize(
    "options, message",
    [
        ({"category": "Missing"}, "unknown category 'Missing'"),
        ({"category": "Synthetic Unmapped"}, "needs --class"),
        ({"cls": ["Missing"]}, "no schema class matches"),
    ],
)
def test_collect_rejects_invalid_selectors(source, schema, options, message):
    before = copy.deepcopy(options)
    with pytest.raises(ValueError, match=message):
        fq.collect(source, workers=1, **options)
    assert options == before


def test_engine_reraises_worker_error_and_closes_walk_handle(source, monkeypatch):
    error = OSError("synthetic worker read failure")
    walked = []

    def segments(fd, *, every, cb):
        walked.append(fd)
        return []

    class Pool:
        def apply_async(self, func, args, *, callback, error_callback):
            try:
                func(*args)
            except OSError as exc:
                error_callback(exc)
            else:
                pytest.fail("expected the worker read to fail")

    monkeypatch.setattr(fq, "_winit", lambda: None)
    engine = fq.Engine(1, lambda _: None)
    engine.pool = Pool()
    streams = {
        "main": SimpleNamespace(size=2, segments=segments),
        "worker": SimpleNamespace(size=1, segments=raises_error(error)),
    }
    partitions = list(streams)
    fq._G.update(path=source, pns=partitions, streams=streams, fd=None)
    wanted = [12]
    with pytest.raises(OSError, match="synthetic worker read failure") as caught:
        engine.walk_and_decode(wanted, False)
    assert caught.value is error
    assert wanted == [12]
    assert partitions == ["main", "worker"]
    assert len(walked) == 1
    with pytest.raises(OSError, match=os.strerror(errno.EBADF)) as closed:
        os.fstat(walked[0])
    assert closed.value.errno == errno.EBADF


@pytest.mark.parametrize("entry", [fq.classes, fq.sheets, fq.collect, fq.scan, fq.walls_red_material])
def test_query_closes_engine_after_interrupt(source, schema, monkeypatch, entry):
    closed = []
    monkeypatch.setattr(fq, "_winit", lambda: None)
    monkeypatch.setattr(
        fq.Engine, "walk_and_decode", raises_error(KeyboardInterrupt("synthetic interrupt"))
    )
    monkeypatch.setattr(fq.Engine, "close", lambda self: closed.append(self))
    options = {"counts": False} if entry is fq.scan else {}
    args = {fq.classes: (["ArcWall"],), fq.collect: ("Wall",)}.get(entry, ())
    before = copy.deepcopy(args)
    with pytest.raises(KeyboardInterrupt, match="synthetic interrupt"):
        entry(source, *args, workers=1, **options)
    assert len(closed) == 1
    assert args == before


def corrupt_member(payload):
    rng = random.Random(208)
    # Reserved DEFLATE block type, while preserving the gzip header and trailer.
    invalid_block = bytes([(rng.getrandbits(8) & 0xF8) | 7])
    member = gzip.compress(payload, mtime=0)
    padding = rng.randbytes(max(0, 26 - len(member)))
    return member[:10] + invalid_block + member[11:-8] + padding + member[-8:] + rng.randbytes(8)


@pytest.fixture(params=["zlib", "native-fallback"])
def inflate_backend(request, monkeypatch):
    if request.param == "zlib":
        monkeypatch.setattr(fq, "_libdeflate", lambda: None)
    else:
        # Emulate libdeflate rejecting a member so the real zlib fallback runs.
        lib = SimpleNamespace(
            libdeflate_alloc_decompressor=lambda: 1,
            libdeflate_deflate_decompress_ex=lambda *args: 1,
        )
        monkeypatch.setattr(fq, "_libdeflate", lambda: (lib, ctypes))


def test_inflate_marks_invalid_deflate(inflate_backend):
    member = corrupt_member(random.Random(209).randbytes(48))
    segs = [(17, len(member), 48)]
    with pytest.raises(zlib.error, match="invalid block type"):
        fq._inflate(member)
    sizes, bad = [], []
    assert fq.inflate_run(member, 17, segs, sizes, bad) == b""
    assert sizes == [0]
    assert bad == [17]
    assert segs == [(17, len(member), 48)]
    assert member == corrupt_member(random.Random(209).randbytes(48))


@pytest.mark.xfail(strict=True, reason="inflate error is hidden when the stored CRC is zero")
def test_inflate_must_flag_invalid_deflate_even_with_zero_crc(inflate_backend):
    member = corrupt_member(b"")
    # The segment header claims one decoded byte. The gzip trailer claims zero.
    segs = [(17, len(member), 1)]
    with pytest.raises(zlib.error, match="invalid block type"):
        fq._inflate(member)
    sizes, bad = [], []
    assert fq.inflate_run(member, 17, segs, sizes, bad) == b""
    assert sizes == [0]
    assert member == corrupt_member(b"")
    assert segs == [(17, len(member), 1)]
    assert bad == [17]


def test_missing_libdeflate_uses_zlib(monkeypatch):
    failures = []

    def cannot_load(name):
        error = OSError("synthetic library load failure")
        failures.append((name, error))
        raise error

    monkeypatch.delenv("RVT_Q_ZLIB", raising=False)
    monkeypatch.setattr(fq, "_LD", [])
    monkeypatch.setattr(ctypes.util, "find_library", lambda _: None)
    monkeypatch.setattr(ctypes, "CDLL", cannot_load)
    data = random.Random(210).randbytes(40)
    footer = random.Random(211).randbytes(8)
    member = gzip.compress(data, mtime=0) + footer
    segs = [(0, len(member), len(data))]
    assert fq.inflate_run(member, 0, segs) == data
    assert len(failures) > 1
    assert all(type(exc) is OSError and "synthetic library load failure" in str(exc)
               for _, exc in failures)
    assert member == gzip.compress(data, mtime=0) + footer
    assert segs == [(0, len(member), len(data))]


def test_engine_can_start_without_allocator_tuning(source, monkeypatch):
    errors = []

    def denied(name):
        assert name == "libc.so.6"
        error = PermissionError("synthetic allocator tuning denial")
        errors.append(error)
        raise error

    with source.open("rb") as handle:
        fq._G.update(fd=handle.fileno(), path=source)
        before = fq._G.copy()
        monkeypatch.setattr(ctypes, "CDLL", denied)
        engine = fq.Engine(1, lambda _: None)
        engine.close()
        assert fq._G == before
    assert len(errors) == 1
    assert isinstance(errors[0], PermissionError)
    assert "synthetic allocator tuning denial" in str(errors[0])


@pytest.fixture
def cli_args(source, monkeypatch):
    monkeypatch.setenv("RVT_Q_RETRIES", "0")
    monkeypatch.delenv("RVT_Q_TRACE", raising=False)
    args = ["sheets", str(source)]
    yield args
    assert args == ["sheets", str(source)]


@pytest.mark.parametrize("error_type", [SystemExit, KeyboardInterrupt, PermissionError])
def test_main_reraises_without_flushing_partial_output(cli_args, monkeypatch, error_type):
    error = error_type("synthetic query failure")

    def query(args, say, log):
        say("partial answer")
        raise error

    monkeypatch.setattr(fq, "_query", query)
    if error_type is PermissionError:
        monkeypatch.setenv("RVT_Q_TRACE", "1")
    output = []
    with pytest.raises(error_type, match="synthetic query failure") as caught:
        fq.main(cli_args, say=output.append)
    assert caught.value is error
    assert output == []


@pytest.mark.parametrize("origin", ["query", "consistency-check"])
@pytest.mark.parametrize("recovers", [False, True])
def test_main_retries_change_without_flushing_failed_attempts(
    cli_args, monkeypatch, capsys, origin, recovers
):
    monkeypatch.setenv("RVT_Q_RETRIES", "1")
    sleeps, attempts, checks = [], [], []
    monkeypatch.setattr(fq.time, "sleep", sleeps.append)
    changed = fq.FileChanged(cli_args[1], "synthetic stat mismatch")
    denied = PermissionError("synthetic read denial")

    def query(args, say, log):
        attempts.append(args.file)
        if len(attempts) == 2 and recovers:
            say("complete answer")
            return 0
        say("partial answer")
        raise changed if origin == "query" else denied

    def consistent():
        checks.append(denied)
        raise changed

    monkeypatch.setattr(fq, "_query", query)
    monkeypatch.setattr(fq, "consistent", consistent)
    output = []
    assert fq.main(cli_args, say=output.append) == (0 if recovers else 75)
    assert output == (["complete answer"] if recovers else [])
    assert attempts == [cli_args[1]] * 2
    assert sleeps == [2]
    assert checks == ([denied] * (1 if recovers else 2) if origin == "consistency-check" else [])
    errors = capsys.readouterr().err.splitlines()
    assert len(errors) == (1 if recovers else 2)
    assert all("synthetic stat mismatch" in line for line in errors)
    assert "retry 1 of 1" in errors[0]


def test_main_reports_collect_missing_class(cli_args, schema, capsys):
    args = ["collect", cli_args[1], "--category", "Synthetic Unmapped"]
    before = args.copy()
    output = []
    assert fq.main(args, say=output.append) == 2
    assert "needs --class" in capsys.readouterr().err
    assert output == []
    assert args == before
