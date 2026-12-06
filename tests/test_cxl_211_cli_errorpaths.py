"""Exercise the real CLI handlers with synthetic inputs and local stand-ins."""

import errno
import importlib.util
import json
import os
from pathlib import Path
import random
import sys
import threading
from types import ModuleType, SimpleNamespace
from unittest.mock import MagicMock, Mock

import pytest

import rvtballet


@pytest.fixture
def cli(monkeypatch, tmp_path):
    def stub(name, **attrs):
        module = ModuleType(f"rvtballet.{name}")
        vars(module).update(attrs)
        monkeypatch.setitem(sys.modules, module.__name__, module)
        monkeypatch.setattr(rvtballet, name, module, raising=False)

    stub(
        "reader",
        CACHE_DIR=str(tmp_path / "cache"),
        reader_stamp=lambda: "reader",
        viewer_stamp=lambda: "viewer",
    )
    stub("plat")
    stub("build", convert=Mock(side_effect=AssertionError("unexpected conversion")))
    stub("server")
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    monkeypatch.setenv("RVT_BIG_MB", "300")
    monkeypatch.setenv("RVT_CAPPED", "1")
    monkeypatch.delenv("HYPRLAND_INSTANCE_SIGNATURE", raising=False)

    # Execute cli.py with local stand-ins without reusing or replacing its
    # canonical module instance, which other test fixtures may have imported.
    path = Path(rvtballet.__file__).with_name("cli.py")
    spec = importlib.util.spec_from_file_location("rvtballet._cxl_211_cli", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def source(tmp_path):
    path = tmp_path / "synthetic.bin"
    path.write_bytes(random.Random(211).randbytes(64))
    return path


def snapshot(root):
    return {
        path.relative_to(root): (
            None if path.is_dir() else (path.read_bytes(), path.stat().st_mtime_ns)
        )
        for path in root.rglob("*")
    }


def cache_entry(cli, name):
    path = Path(cli.reader.CACHE_DIR) / "models" / name
    path.mkdir(parents=True)
    return path


def write_json(path, value):
    path.write_text(json.dumps(value), encoding="ascii")


def write_bad_json(path):
    payload = "".join(random.Random(212).choices("ABCDEFG", k=24))
    with pytest.raises(json.JSONDecodeError, match="Expecting value"):
        json.loads(payload)
    path.write_text(payload, encoding="ascii")


def test_check_input_read_failure(cli, source, tmp_path, monkeypatch):
    before = snapshot(tmp_path)
    read = Mock(side_effect=PermissionError(errno.EACCES, "synthetic read denial"))
    stream = MagicMock()
    stream.__enter__.return_value = SimpleNamespace(read=read)
    opener = Mock(return_value=stream)
    monkeypatch.setattr(cli, "open", opener, raising=False)

    assert cli.check_input(source) == f"cannot read {source}: synthetic read denial"
    opener.assert_called_once_with(source, "rb")
    read.assert_called_once_with(8)
    stream.__exit__.assert_called_once()
    error_type, error, _ = stream.__exit__.call_args.args
    assert error_type is PermissionError
    assert "synthetic read denial" in str(error)
    assert snapshot(tmp_path) == before


def test_best_cached_stat_failure(cli, source, tmp_path, monkeypatch, capsys):
    before = snapshot(tmp_path)
    getmtime = Mock(side_effect=OSError(errno.EIO, "synthetic stat failure"))
    path_api = SimpleNamespace(
        join=os.path.join, abspath=os.path.abspath, splitext=os.path.splitext,
        basename=os.path.basename, getsize=os.path.getsize, getmtime=getmtime,
    )
    monkeypatch.setattr(cli, "os", SimpleNamespace(path=path_api))

    assert cli.best_cached(source) is None
    getmtime.assert_called_once_with(source)
    assert capsys.readouterr() == ("", "")
    assert snapshot(tmp_path) == before


def test_best_cached_skips_corrupt_candidate(cli, source, tmp_path, capsys):
    older = cache_entry(cli, "synthetic-older")
    broken = cache_entry(cli, "synthetic-newer")
    summary = {
        "src": str(source), "size": source.stat().st_size,
        "mtime": source.stat().st_mtime, "built": 1,
    }
    write_json(older / "summary.json", summary)
    write_json(older / "meta.json", {"phase": "done"})
    write_json(broken / "summary.json", dict(summary, built=2))
    write_bad_json(broken / "meta.json")
    before = snapshot(tmp_path)

    assert cli.best_cached(source) == str(older)
    assert capsys.readouterr() == ("", "")
    assert snapshot(tmp_path) == before


def test_hypr_env_list_failure(cli, tmp_path, monkeypatch, capsys):
    before = snapshot(tmp_path)
    listdir = Mock(side_effect=PermissionError(errno.EACCES, "synthetic listing denial"))
    monkeypatch.setattr(cli, "os", SimpleNamespace(
        environ=os.environ, path=os.path, getuid=lambda: 1, listdir=listdir,
    ))

    env = cli.hypr_env()
    assert "HYPRLAND_INSTANCE_SIGNATURE" not in env
    assert env["XDG_RUNTIME_DIR"] == str(tmp_path)
    listdir.assert_called_once_with(str(tmp_path / "hypr"))
    assert capsys.readouterr() == ("", "")
    assert snapshot(tmp_path) == before


def test_stale_mark_corrupt_metadata(cli, tmp_path, capsys):
    cached = cache_entry(cli, "synthetic-cached")
    write_bad_json(cached / "meta.json")
    before = snapshot(tmp_path)

    assert cli.stale_mark(cached) == ""
    assert capsys.readouterr() == ("", "")
    assert snapshot(tmp_path) == before


def test_prepare_corrupt_summary(cli, source, tmp_path, capsys):
    cached = Path(cli.model_dir(source))
    cached.mkdir(parents=True)
    write_json(cached / "meta.json", {"phase": "done"})
    write_bad_json(cached / "summary.json")
    before = snapshot(tmp_path)

    cli.prepare([str(source)])

    output = capsys.readouterr()
    # NOTE: The docstring describes conversion and warming. An existing
    # done marker yields READY even if the cached summary cannot be decoded.
    assert "already cached" in output.out
    assert "None elements" in output.out
    assert "READY:" in output.out
    assert output.err == ""
    assert snapshot(tmp_path) == before


@pytest.fixture
def convert_args(cli, source, tmp_path, monkeypatch):
    # Input validation has its own coverage. The converter is a stand-in
    # and does not need a CFB header or a real Revit container.
    monkeypatch.setattr(cli, "check_input", lambda path: None)
    return ["convert", str(source), str(tmp_path / "output")]


def assert_conversion_error(cli, args, capsys):
    with pytest.raises(SystemExit, match="^1$") as caught:
        cli.main(args)
    assert caught.value.code == 1
    diagnostic = capsys.readouterr().err
    assert "cannot convert synthetic.bin" in diagnostic
    assert "OSError: synthetic converter failure" in diagnostic


def test_convert_failure_and_denied_progress(cli, convert_args, tmp_path, monkeypatch, capsys):
    before = snapshot(tmp_path)
    failure = Mock(side_effect=OSError("synthetic converter failure"))
    monkeypatch.setattr(rvtballet.build, "convert", failure)
    opener = Mock(side_effect=PermissionError(errno.EACCES, "synthetic progress denial"))
    monkeypatch.setattr(cli, "open", opener, raising=False)

    assert_conversion_error(cli, convert_args, capsys)
    failure.assert_called_once_with(*convert_args[1:])
    opener.assert_called_once_with(str(tmp_path / "output" / "progress.json"), "w")
    assert snapshot(tmp_path) == before


@pytest.mark.xfail(strict=True, reason="failed progress write leaves truncated JSON")
def test_convert_interrupted_progress_write(cli, convert_args, source, tmp_path, monkeypatch, capsys):
    out = Path(convert_args[2])
    out.mkdir()
    before = snapshot(tmp_path)

    def write_then_fail(value, stream):
        with stream:
            stream.write(str(random.Random(213).randrange(1000)))
            stream.write("[")
        raise OSError(errno.ENOSPC, "synthetic progress write failure")

    dump = Mock(side_effect=write_then_fail)
    monkeypatch.setattr(cli, "json", SimpleNamespace(dump=dump))
    monkeypatch.setattr(
        rvtballet.build, "convert", Mock(side_effect=OSError("synthetic converter failure")),
    )

    assert_conversion_error(cli, convert_args, capsys)
    dump.assert_called_once()
    after = snapshot(tmp_path)
    relative_source = source.relative_to(tmp_path)
    assert after[relative_source] == before[relative_source]
    assert after == before


@pytest.mark.xfail(strict=True, reason="failed background job leaves partial output without status")
def test_background_progress_denied(cli, source, tmp_path, monkeypatch, capsys):
    before = snapshot(tmp_path)
    tmp = Path(cli.model_dir(source) + ".tmp")
    progress = tmp / "progress.json"

    def add(mid, directory, label, *, building):
        models.m[mid] = {"dir": directory, "building": building}

    models = SimpleNamespace(m={}, add=add)
    serve = Mock()
    monkeypatch.setattr(rvtballet.server, "Models", lambda: models, raising=False)
    monkeypatch.setattr(rvtballet.server, "serve", serve, raising=False)
    monkeypatch.setattr(cli, "check_input", lambda path: None)
    monkeypatch.setattr(threading, "Thread", lambda *, target, daemon: SimpleNamespace(start=target))

    def child_wait():
        (tmp / "partial.glb").write_bytes(random.Random(214).randbytes(16))
        return 1

    popen = Mock(return_value=SimpleNamespace(wait=child_wait))
    monkeypatch.setattr(cli, "subprocess", SimpleNamespace(Popen=popen))
    opener = Mock(side_effect=PermissionError(errno.EACCES, "synthetic background progress denial"))
    monkeypatch.setattr(cli, "open", opener, raising=False)

    cli.main(["open", str(source), "--rebuild", "--no-browser"])

    popen.assert_called_once()
    opener.assert_called_once_with(str(progress), "w")
    serve.assert_called_once()
    assert capsys.readouterr() == ("", "")
    assert not progress.exists()
    assert snapshot(tmp_path)[source.relative_to(tmp_path)] == before[source.relative_to(tmp_path)]
    assert snapshot(tmp_path) == before


@pytest.mark.xfail(strict=True, reason="ensure leaves a partial conversion directory")
@pytest.mark.parametrize("error_type", [OSError, KeyboardInterrupt])
def test_ensure_cleans_up_failed_conversion(cli, source, tmp_path, monkeypatch, error_type):
    before = snapshot(tmp_path)
    destination = Path(cli.model_dir(source))

    def fail(path, out, log):
        temp = Path(out)
        temp.mkdir(parents=True)
        (temp / "partial.glb").write_bytes(random.Random(215).randbytes(16))
        raise error_type("synthetic conversion interrupted")

    monkeypatch.setattr(rvtballet.build, "convert", fail)
    with pytest.raises(error_type, match="synthetic conversion interrupted"):
        cli.ensure(source)

    after = snapshot(tmp_path)
    assert after[source.relative_to(tmp_path)] == before[source.relative_to(tmp_path)]
    assert not destination.exists()
    assert not destination.with_name(destination.name + ".tmp").exists()


@pytest.mark.xfail(strict=True, reason="best_cached accepts a same-size replacement when cached mtime is missing")
def test_best_cached_rejects_unverified_mtime(cli, source, tmp_path):
    cached = cache_entry(cli, "synthetic-old")
    write_json(cached / "summary.json", {"src": str(source), "size": source.stat().st_size})
    write_json(cached / "meta.json", {"phase": "done"})
    old = source.stat()
    source.write_bytes(random.Random(216).randbytes(old.st_size))
    os.utime(source, ns=(old.st_atime_ns, old.st_mtime_ns + 2_000_000_000))
    before = snapshot(tmp_path)

    # NOTE: The docstring requires a matching mtime. The current lookup
    # accepts this entry because the missing field disables that comparison.
    result = cli.best_cached(source)

    assert snapshot(tmp_path) == before
    assert result is None


@pytest.mark.xfail(strict=True, reason="ensure deletes the old cache before promotion can fail")
def test_ensure_keeps_old_cache_on_rename_failure(cli, source, tmp_path, monkeypatch):
    destination = Path(cli.model_dir(source))
    destination.mkdir(parents=True)
    write_json(destination / "meta.json", {"phase": "done"})
    before = snapshot(tmp_path)

    def convert(path, out, log):
        staged = Path(out)
        staged.mkdir()
        write_json(staged / "meta.json", {"phase": "done"})

    monkeypatch.setattr(rvtballet.build, "convert", convert)
    rename = Mock(side_effect=PermissionError(errno.EACCES, "synthetic rename denial"))
    monkeypatch.setattr(cli, "os", SimpleNamespace(path=os.path, rename=rename))

    with pytest.raises(PermissionError, match="synthetic rename denial"):
        cli.ensure(source, force=True)

    rename.assert_called_once_with(str(destination) + ".tmp", str(destination))
    after = snapshot(tmp_path)
    assert after[source.relative_to(tmp_path)] == before[source.relative_to(tmp_path)]
    assert after == before
