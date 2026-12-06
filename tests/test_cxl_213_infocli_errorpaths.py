"""Exercise infocli's exception handlers with synthetic files and faults."""
import builtins
import errno
import importlib.util
import io
import json
import os
from pathlib import Path
import random
import sys
from types import ModuleType, SimpleNamespace

import pytest

import rvtballet
from rvtballet import fastquery, rvtfile


@pytest.fixture
def subject(monkeypatch, tmp_path):
    # This source-only checkout omits the platform and reader modules.
    # Load fresh copies so other test modules cannot supply stale stand-ins.
    monkeypatch.setenv("RVT_CAPPED", "1")
    monkeypatch.setenv("RVTBALLET_NO_STABLE", "1")
    monkeypatch.delenv("RVT_INFO_TRACE", raising=False)
    monkeypatch.delenv("RVT_INFO_MEM_GB", raising=False)
    monkeypatch.setenv("RVT_ALLREC_MB", "120")
    monkeypatch.setenv("RVT_CHECK_MB", "150")
    for name in ("plat", "reader"):
        module = ModuleType(f"rvtballet.{name}")
        monkeypatch.setitem(sys.modules, module.__name__, module)
        monkeypatch.setattr(rvtballet, name, module, raising=False)
    rvtballet.reader.CACHE_DIR = str(tmp_path / "cache")

    root = Path(rvtballet.__file__).parent
    for name in ("cli", "infocli"):
        spec = importlib.util.spec_from_file_location(
            f"rvtballet.{name}", root / f"{name}.py"
        )
        module = importlib.util.module_from_spec(spec)
        monkeypatch.setitem(sys.modules, module.__name__, module)
        monkeypatch.setattr(rvtballet, name, module, raising=False)
        spec.loader.exec_module(module)
    return module


@pytest.fixture
def sample(tmp_path):
    path = tmp_path / "sample.rvt"
    path.write_bytes(random.Random(213).randbytes(64))
    return path


@pytest.fixture
def command(subject, sample, monkeypatch):
    # These are opaque input bytes. Backend fault injection bypasses the
    # container signature check so no decoder needs to open a project.
    monkeypatch.setattr(rvtballet.cli, "check_input", lambda path: None)

    def run(*args):
        output = []
        status = subject.main([args[0], str(sample), *args[1:]], output.append)
        assert output == []
        return status

    return run


def snapshot(root):
    return {
        path.relative_to(root): (path.read_bytes(), path.stat().st_mtime_ns)
        for path in root.rglob("*")
        if path.is_file()
    }


def fail_with(error):
    def fail(*args, **kwargs):
        raise error

    return fail


def test_main_reraises_argparse_exit(command, sample, capsys):
    before = snapshot(sample.parent)
    with pytest.raises(SystemExit, match="^2$") as caught:
        command("counts", "--by", "unsupported")
    assert caught.value.code == 2
    assert "invalid choice: 'unsupported'" in capsys.readouterr().err
    assert snapshot(sample.parent) == before


@pytest.mark.parametrize(
    "error,trace",
    [(KeyboardInterrupt("synthetic interrupt"), False),
     (OSError("synthetic read failure"), True)],
)
def test_main_reraises_original_error(command, sample, monkeypatch, capsys, error, trace):
    before = snapshot(sample.parent)
    if trace:
        monkeypatch.setenv("RVT_INFO_TRACE", "1")
    monkeypatch.setattr(rvtfile, "file_info", fail_with(error))
    with pytest.raises(type(error), match=str(error)) as caught:
        command("info")
    assert caught.value is error
    assert capsys.readouterr().err == ""
    assert snapshot(sample.parent) == before


@pytest.mark.parametrize(
    "kind,status,message",
    [
        (MemoryError, 1, "out of memory while reading this file"),
        (PermissionError, 1, "cannot read sample.rvt: PermissionError: synthetic fault"),
        (fastquery.FileChanged, 75, "sample.rvt changed during read (synthetic fault)"),
    ],
)
def test_main_translates_backend_exceptions(
    command, sample, monkeypatch, capsys, kind, status, message
):
    before = snapshot(sample.parent)
    error = (
        kind(str(sample), "synthetic fault")
        if kind is fastquery.FileChanged
        else kind("synthetic fault")
    )
    seen = []

    def fail(path):
        seen.append(error)
        raise error

    monkeypatch.setattr(rvtfile, "file_info", fail)
    # NOTE: FileChanged returns 75, whereas the main docstring describes exit 1.
    assert command("info") == status
    assert len(seen) == 1 and type(seen[0]) is kind
    assert "synthetic fault" in str(seen[0])
    diagnostic = capsys.readouterr().err
    assert message in diagnostic
    assert len(diagnostic.splitlines()) == 1
    assert snapshot(sample.parent) == before


def test_cache_file_propagates_missing_input(subject, sample):
    before = snapshot(sample.parent)
    with pytest.raises(FileNotFoundError, match="missing.rvt") as caught:
        subject.cache_file(sample.with_name("missing.rvt"))
    assert caught.value.errno == errno.ENOENT
    assert snapshot(sample.parent) == before


def test_cache_file_propagates_source_read_error(subject, sample, monkeypatch):
    before = snapshot(sample.parent)
    opened = []

    def open_source(path, mode):
        assert mode == "rb"
        opened.append(path)
        if path == rvtfile.__file__:
            raise PermissionError("synthetic cache fingerprint denial")
        return io.BytesIO(random.Random(214).randbytes(32))

    monkeypatch.setattr(subject, "open", open_source, raising=False)
    with pytest.raises(PermissionError, match="cache fingerprint denial"):
        subject.cache_file(sample)
    assert opened == [fastquery.__file__, rvtfile.__file__]
    assert snapshot(sample.parent) == before


def test_check_reports_savegate_import_failure(command, sample, monkeypatch, capsys):
    before = snapshot(sample.parent)
    monkeypatch.setattr(rvtfile, "_paths", lambda: None)
    monkeypatch.setattr(sys, "path", sys.path.copy())
    original_import = builtins.__import__
    errors = []

    def import_module(name, *args, **kwargs):
        if name == "savegate":
            error = ImportError("synthetic missing savegate")
            errors.append(error)
            raise error
        return original_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", import_module)
    assert command("check") == 2
    assert len(errors) == 1 and type(errors[0]) is ImportError
    assert "save gate library is not installed: synthetic missing savegate" in (
        capsys.readouterr().err
    )
    assert snapshot(sample.parent) == before


@pytest.mark.parametrize(
    "old,kind,message",
    [("'old'", ValueError, "could not convert"),
     (None, TypeError, "real number")],
)
def test_ops_handles_non_numeric_values(
    subject, sample, monkeypatch, old, kind, message
):
    before = snapshot(sample.parent)
    new = random.Random(218).randrange(100)
    changes = {"differing": {"1": {
        "fields_changed": 1, "changed": {".name": [old, new]}
    }}}
    ops = [{"id": 1, "path": ".name", "old": old, "new": new}]
    errors = []

    def convert(value):
        try:
            return float(value)
        except (TypeError, ValueError) as error:
            errors.append(error)
            raise

    monkeypatch.setattr(subject, "float", convert, raising=False)
    assert subject._ops(changes, ops) == {
        "requested": 1, "matched": 1, "unmatched_changes": [], "missing_ops": []
    }
    assert len(errors) == 1 and type(errors[0]) is kind
    assert message in str(errors[0])
    assert snapshot(sample.parent) == before


@pytest.fixture
def cache(subject, monkeypatch):
    path = Path(subject.reader.CACHE_DIR) / "info-test.json"
    monkeypatch.setattr(subject, "cache_file", lambda _: str(path))
    return path


def test_scan_cached_swallows_cache_read_error(
    subject, cache, sample, monkeypatch, capsys
):
    cache.parent.mkdir()
    cache.write_bytes(random.Random(215).randbytes(32))
    before = snapshot(sample.parent)
    calls = []
    error = PermissionError("synthetic cache read denial")

    def deny_cache(path):
        assert Path(path) == cache
        calls.append(error)
        raise error

    monkeypatch.setattr(subject, "open", deny_cache, raising=False)
    # Stop the fallback before it can write, and verify the original cache
    # error was discarded in favor of the scanner's own error.
    monkeypatch.setattr(fastquery, "scan", fail_with(OSError("synthetic rescan failure")))
    with pytest.raises(OSError, match="synthetic rescan failure") as caught:
        subject._scan_cached(str(sample))
    assert type(caught.value) is OSError
    assert len(calls) == 1 and type(calls[0]) is PermissionError
    assert "cache read denial" in str(calls[0])
    assert capsys.readouterr().err == ""
    assert snapshot(sample.parent) == before


@pytest.mark.xfail(
    strict=True, raises=AssertionError,
    reason="failed JSON publication leaves a temporary JSON and an orphaned NPZ",
)
def test_scan_cached_cleans_up_failed_publication(
    subject, cache, sample, monkeypatch
):
    np = pytest.importorskip("numpy")
    before = snapshot(sample.parent)
    payload = random.Random(216).randbytes(32)
    monkeypatch.setattr(
        fastquery, "scan",
        lambda *args, **kwargs: {"arrays": {"id": np.frombuffer(payload, dtype="uint8")}},
    )

    def replace(src, dst):
        if Path(dst) == cache:
            raise PermissionError("synthetic JSON publication denial")
        os.replace(src, dst)

    monkeypatch.setattr(subject, "os", SimpleNamespace(
        makedirs=os.makedirs, path=os.path, getpid=os.getpid, replace=replace
    ))
    with pytest.raises(PermissionError, match="JSON publication denial"):
        subject._scan_cached(str(sample))
    after = snapshot(sample.parent)
    assert after[Path(sample.name)] == before[Path(sample.name)]
    assert after == before


@pytest.mark.xfail(
    strict=True, raises=AssertionError,
    reason="valid cache JSON is accepted despite a missing companion NPZ",
)
def test_scan_cached_rejects_incomplete_cache(subject, cache, sample, monkeypatch):
    cache.parent.mkdir()
    cache.write_text(json.dumps({"counts": {"Walls": random.Random(217).randrange(100)}}))
    before = snapshot(sample.parent)
    error = OSError("synthetic rescan failure")
    monkeypatch.setattr(fastquery, "scan", fail_with(error))
    caught = None
    try:
        subject._scan_cached(str(sample))
    except OSError as exc:
        caught = exc
    assert snapshot(sample.parent) == before
    assert caught is error, "returned cached metadata without its arrays"
    assert "rescan failure" in str(caught)
