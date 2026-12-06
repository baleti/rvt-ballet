"""Characterize the CLI without project files, browser, server, or child processes."""

import errno
import hashlib
import importlib.util
import io
import json
import os
import random
import sys
from pathlib import Path
from types import ModuleType, SimpleNamespace
from unittest.mock import Mock

import pytest

import rvtballet


@pytest.fixture
def cli(monkeypatch, tmp_path):
    # Load a fresh module so the absent source-only dependencies and module
    # globals do not leak to or from other CLI tests.
    def dependency(name, **attrs):
        module = ModuleType("rvtballet." + name)
        vars(module).update(attrs)
        monkeypatch.setattr(rvtballet, name, module, raising=False)
        monkeypatch.setitem(sys.modules, module.__name__, module)
        return module

    dependency("reader", CACHE_DIR=str(tmp_path / "cache"),
               reader_stamp=lambda: "reader-v1", viewer_stamp=lambda: "viewer-v1")
    dependency("plat", browser=SimpleNamespace(app_command=Mock(), open_app=Mock()))
    dependency("build", convert=Mock())
    dependency("server", Models=Mock(), serve=Mock())
    dependency("fastquery", main=Mock(return_value=7))
    for key in list(os.environ):
        if key.startswith(("RVT_", "HYPRLAND_INSTANCE_SIGNATURE", "XDG_RUNTIME_DIR")):
            monkeypatch.delenv(key)
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path / "run"))
    spec = importlib.util.spec_from_file_location(
        "rvtballet.cli", Path(rvtballet.__file__).with_name("cli.py")
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def filesystem(cli, monkeypatch, **overrides):
    """Override selected filesystem calls only as seen by the CLI."""
    path = SimpleNamespace(**vars(os.path))
    vars(path).update(overrides)
    monkeypatch.setattr(cli, "os", SimpleNamespace(**dict(vars(os), path=path)))


def fail(error):
    def raise_error(*args, **kwargs):
        raise error
    return raise_error


@pytest.mark.parametrize("name,mtime,size", [
    ("model.rvt", 17.25, 1024),
    ("nested/model.alpha.rfa", 0, 0),
    (".rvt", 17.25, 1024),
])
def test_model_dir(cli, monkeypatch, name, mtime, size):
    filesystem(cli, monkeypatch, getmtime=lambda _: mtime, getsize=lambda _: size)
    material = f"{os.path.abspath(name)}|{mtime}|{size}|reader-v1viewer-v1"
    key = hashlib.md5(material.encode()).hexdigest()[:12]
    stem = os.path.splitext(os.path.basename(name))[0]
    result = cli.model_dir(name)
    assert type(result) is str
    assert result == os.path.join(cli.reader.CACHE_DIR, "models", stem + "-" + key)


def test_model_dir_missing(cli, monkeypatch):
    filesystem(cli, monkeypatch, getmtime=fail(FileNotFoundError("model vanished")))
    with pytest.raises(FileNotFoundError) as exc:
        cli.model_dir("absent.rvt")
    assert "model vanished" in str(exc.value)


# The OLE signature is a protocol constant. All arbitrary binary payloads
# come from a seeded generator and are kept in memory.
OLE_MAGIC = bytes.fromhex("D0CF11E0A1B11AE1")


@pytest.mark.parametrize("kind,fragment", [
    ("missing", "file not found"),
    ("readable-prefix", None),
    ("empty", "empty (0 bytes)"),
    ("short", "no OLE2 header"),
    ("denied", "cannot read sample.rvt: synthetic denial"),
])
def test_check_input(cli, monkeypatch, kind, fragment):
    rng = random.Random(34)
    data = rng.randbytes(7 if kind == "short" else 0)
    if kind == "readable-prefix":
        data = OLE_MAGIC
    reader = Mock(return_value=io.BytesIO(data))
    if kind == "denied":
        reader.side_effect = PermissionError(errno.EACCES, "synthetic denial")
    monkeypatch.setattr(cli, "open", reader, raising=False)
    filesystem(cli, monkeypatch, exists=lambda _: kind != "missing",
               isdir=lambda _: False,
               getsize=lambda _: 4096 if kind == "readable-prefix" else len(data))
    result = cli.check_input("sample.rvt")
    if kind == "readable-prefix":
        assert result is None
    else:
        assert type(result) is str
        assert fragment in result
    if kind == "missing":
        reader.assert_not_called()
    else:
        reader.assert_called_once_with("sample.rvt", "rb")


# NOTE: A bare signature is accepted as readable despite having no OLE header body.
@pytest.mark.xfail(strict=True, raises=AssertionError, reason="check_input accepts a bare OLE signature")
def test_check_input_rejects_signature_without_container(cli, monkeypatch):
    filesystem(cli, monkeypatch, exists=lambda _: True,
               isdir=lambda _: False, getsize=lambda _: len(OLE_MAGIC))
    monkeypatch.setattr(cli, "open", lambda *_: io.BytesIO(OLE_MAGIC), raising=False)
    assert isinstance(cli.check_input("signature-only.rvt"), str)


@pytest.mark.parametrize("error,expected", [
    (ValueError(), "ValueError: "),
    (ValueError("x" * 210), ("ValueError: " + "x" * 210)[:200]),
    (RuntimeError("TRUNCATED " + "x" * 130),
     "the file looks truncated or corrupted (" + ("RuntimeError: TRUNCATED " + "x" * 130)[:120] + ")"),
    (ValueError("NotOleFile"), "not a Revit file (ValueError: NotOleFile)"),
    (MemoryError(), "out of memory while reading this file"),
    (MemoryError("gzip"), "the file looks truncated or corrupted (MemoryError: gzip)"),
])
def test_friendly_error(cli, error, expected):
    result = cli.friendly_error(error)
    assert type(result) is str
    assert result.startswith(expected)
    assert len(result) == len(expected)


@pytest.fixture
def cache(cli, monkeypatch, tmp_path):
    source = str(tmp_path / "sample.rvt")
    filesystem(cli, monkeypatch, getsize=lambda _: 80, getmtime=lambda _: 32.0)
    root = Path(cli.reader.CACHE_DIR) / "models"

    def entry(suffix, phase="done", **summary):
        path = root / ("sample-" + suffix)
        path.mkdir(parents=True)
        (path / "summary.json").write_text(json.dumps(
            dict({"src": source, "size": 80, "mtime": 32.0}, **summary)
        ), encoding="ascii")
        (path / "meta.json").write_text(json.dumps({"phase": phase}), encoding="ascii")
        return path

    return source, entry


def test_best_cached_picks_newest_matching_complete(cli, cache):
    source, entry = cache
    entry("older", built=1)
    expected = entry("current", built=2, mtime=32.0005)
    entry("partial", phase="building", built=8)
    entry("temp.tmp", built=9)
    entry("other-size", built=10, size=81)
    entry("other-source", built=11, src=source + ".bak")
    entry("other-mtime", built=12, mtime=32.0015)
    result = cli.best_cached(source)
    assert type(result) is str
    assert result == str(expected)


@pytest.mark.parametrize("case", ["no-cache", "invalid-json", "missing-source"])
def test_best_cached_no_match(cli, cache, case):
    source, entry = cache
    if case == "invalid-json":
        (entry("broken") / "summary.json").write_text("{", encoding="ascii")
    if case == "missing-source":
        cli.os.path.getsize = fail(FileNotFoundError("model vanished"))
    assert cli.best_cached(source) is None


def test_best_cached_accepts_legacy_missing_mtime(cli, cache):
    source, entry = cache
    path = entry("legacy")
    summary_file = path / "summary.json"
    summary = json.loads(summary_file.read_text(encoding="ascii"))
    del summary["mtime"]
    summary_file.write_text(json.dumps(summary), encoding="ascii")
    # NOTE: The docstring promises the same mtime, but an absent mtime is accepted.
    assert cli.best_cached(source) == str(path)


@pytest.mark.parametrize("case", ["cold", "cached", "force", "conversion-error"])
def test_ensure(cli, monkeypatch, tmp_path, case):
    dest = tmp_path / "model"
    temp = tmp_path / "model.tmp"
    monkeypatch.setattr(cli, "model_dir", lambda _: str(dest))
    if case in ("cached", "force", "conversion-error"):
        dest.mkdir()
        (dest / "meta.json").write_text('{"phase": "done"}', encoding="ascii")
    temp.mkdir()
    (temp / "leftover").touch()
    log = Mock()

    def convert(path, target, report):
        assert path == "sample.rvt"
        assert target == str(temp)
        assert report is log
        assert not temp.exists()
        if case == "conversion-error":
            raise RuntimeError("synthetic converter failure")
        temp.mkdir()
        (temp / "fresh").touch()

    converter = rvtballet.build.convert
    converter.side_effect = convert
    if case == "conversion-error":
        with pytest.raises(RuntimeError) as exc:
            cli.ensure("sample.rvt", force=True, log=log)
        assert "synthetic converter failure" in str(exc.value)
        assert (dest / "meta.json").is_file()
        return
    result = cli.ensure("sample.rvt", force=case == "force", log=log)
    assert type(result) is str
    assert result == str(dest)
    if case == "cached":
        converter.assert_not_called()
        assert "cache hit:" in log.call_args.args[0]
        assert (temp / "leftover").is_file()
    else:
        converter.assert_called_once()
        assert (dest / "fresh").is_file()
        assert not temp.exists()
        log.assert_not_called()


# NOTE: Failed or in-progress cache metadata is enough to suppress conversion.
@pytest.mark.xfail(strict=True, raises=AssertionError, reason="ensure treats incomplete metadata as a cache hit")
def test_ensure_rebuilds_incomplete_cache(cli, monkeypatch, tmp_path):
    dest = tmp_path / "model"
    dest.mkdir()
    (dest / "meta.json").write_text('{"phase": "error"}', encoding="ascii")
    monkeypatch.setattr(cli, "model_dir", lambda _: str(dest))
    rvtballet.build.convert.side_effect = lambda _, target, log: Path(target).mkdir()
    assert cli.ensure("sample.rvt", log=Mock()) == str(dest)
    rvtballet.build.convert.assert_called_once()


@pytest.mark.parametrize("case", ["preset", "empty", "latest", "unreadable"])
def test_hypr_env(cli, monkeypatch, tmp_path, case):
    runtime = tmp_path / "run" / "hypr"
    runtime.mkdir(parents=True)
    if case == "preset":
        monkeypatch.setenv("HYPRLAND_INSTANCE_SIGNATURE", "explicit")
    if case == "latest":
        for name, mtime in [("older", 10), ("alpha", 20), ("omega", 20), ("no-socket", 30)]:
            folder = runtime / name
            folder.mkdir()
            if name != "no-socket":
                (folder / ".socket.sock").touch()
            os.utime(folder, (mtime, mtime))
    if case == "unreadable":
        monkeypatch.setattr(cli.os, "listdir", fail(PermissionError("synthetic denial")))
    original = dict(os.environ)
    result = cli.hypr_env()
    assert type(result) is dict
    assert result == (dict(original, HYPRLAND_INSTANCE_SIGNATURE="omega")
                      if case == "latest" else original)
    assert dict(os.environ) == original


@pytest.mark.parametrize("case", ["plain", "cdp", "hypr-command", "hypr-fallback", "launch-error"])
def test_open_browser(cli, monkeypatch, case):
    url = "http://example.invalid/model?q=two words"
    profile = os.path.join(cli.reader.CACHE_DIR, "chromium-profile")
    extra = ["--enable-unsafe-webgpu", "--ignore-gpu-blocklist"]
    browser = cli.plat.browser
    in_workspace = case.startswith("hypr")
    monkeypatch.setattr(cli, "sys", SimpleNamespace(platform="linux"))
    monkeypatch.setattr(cli.shutil, "which", lambda _: "/fake/hyprctl" if in_workspace else None)
    run = Mock()
    monkeypatch.setattr(cli.subprocess, "run", run)
    monkeypatch.setattr(cli, "hypr_env", lambda: {"SYNTHETIC": "yes"})
    browser.app_command.return_value = ["test-browser", "--app=" + url] if case == "hypr-command" else None
    if case == "cdp":
        monkeypatch.setenv("RVT_BALLET_CDP", "9222")
        extra.append("--remote-debugging-port=9222")
    if case == "launch-error":
        browser.open_app.side_effect = OSError("synthetic browser failure")
        with pytest.raises(OSError) as exc:
            cli.open_browser(url)
        assert "synthetic browser failure" in str(exc.value)
        return
    assert cli.open_browser(url, workspace="4" if in_workspace else None) is None
    if in_workspace:
        import shlex

        browser.app_command.assert_called_once_with(url, profile, extra=extra)
        browser.open_app.assert_not_called()
        command = browser.app_command.return_value or [
            "chromium", "--app=" + url, "--user-data-dir=" + profile, *extra
        ]
        payload = json.dumps("[workspace 4 silent] " + shlex.join(command))
        run.assert_called_once_with(
            ["hyprctl", "eval", f"hl.dispatch(hl.dsp.exec_cmd({payload}))"],
            env={"SYNTHETIC": "yes"},
        )
    else:
        browser.open_app.assert_called_once_with(url, profile, extra=extra)
        run.assert_not_called()


# NOTE: The public headless argument currently launches a normal browser window.
@pytest.mark.xfail(strict=True, raises=AssertionError, reason="open_browser ignores headless=True")
def test_open_browser_honors_headless(cli):
    cli.open_browser("http://example.invalid", headless=True)
    assert "--headless" in cli.plat.browser.open_app.call_args.kwargs["extra"]


@pytest.mark.parametrize("meta,expected", [
    ('{"stamps":{"reader":"reader-v1","viewer":"viewer-v1"}}', ""),
    ('{"stamps":{"reader":"reader-v1","viewer":"old"}}', " (stale: reader/viewer changed"),
    ('{}', " (stale: reader/viewer changed"),
    ('{', ""),
    (None, ""),
])
def test_stale_mark(cli, tmp_path, meta, expected):
    if meta is not None:
        (tmp_path / "meta.json").write_text(meta, encoding="ascii")
    result = cli.stale_mark(tmp_path)
    assert type(result) is str
    if expected:
        assert result.startswith(expected)
        assert "reopen the .rvt to reconvert" in result
    else:
        assert result == ""


@pytest.mark.parametrize("case", ["nested", "empty", "missing", "stat-error"])
def test_dir_size(cli, monkeypatch, tmp_path, case):
    directory = tmp_path / "model"
    if case != "missing":
        directory.mkdir()
    if case in ("nested", "stat-error"):
        nested = directory / "nested"
        nested.mkdir()
        rng = random.Random(34)
        (directory / "blob").write_bytes(rng.randbytes(19))
        (nested / "blob").write_bytes(rng.randbytes(3))
        (nested / "empty").touch()
    if case == "stat-error":
        filesystem(cli, monkeypatch, getsize=fail(FileNotFoundError("cache entry vanished")))
        with pytest.raises(FileNotFoundError) as exc:
            cli.dir_size(directory)
        assert "cache entry vanished" in str(exc.value)
    else:
        result = cli.dir_size(directory)
        assert type(result) is int
        assert result == (22 if case == "nested" else 0)


@pytest.mark.parametrize("case", ["empty", "missing", "cached", "converted", "failed", pytest.param(
    "invalid-meta", marks=pytest.mark.xfail(
        strict=True, raises=AssertionError, reason="prepare aborts on invalid cache metadata"
    )
)])
def test_prepare(cli, monkeypatch, tmp_path, capsys, case):
    source = str(tmp_path / "sample.rvt")
    dest = tmp_path / "model"
    if case in ("cached", "invalid-meta"):
        dest.mkdir()
        (dest / "meta.json").write_text(
            '{"phase":"done"}' if case == "cached" else "{", encoding="ascii"
        )
    filesystem(cli, monkeypatch, isfile=lambda path: path == source and case != "missing")
    monkeypatch.setattr(cli, "model_dir", lambda _: str(dest))
    monkeypatch.setattr(cli, "time", SimpleNamespace(time=lambda: 100))
    run = Mock(return_value=SimpleNamespace(returncode=5 if case == "failed" else 0))
    monkeypatch.setattr(cli.subprocess, "run", run)

    # NOTE: Invalid meta.json raises JSONDecodeError before prepare can rebuild.
    try:
        result = cli.prepare([] if case == "empty" else [source])
    except json.JSONDecodeError as exc:
        if case != "invalid-meta" or "Expecting property name" not in str(exc):
            raise
        raise AssertionError("prepare should recover from invalid cache metadata") from exc
    assert result is None
    output = capsys.readouterr().out
    assert "Cached:" in output
    assert "sheets cache directory ~/.cache/rvt-sheets: 0 entries" in output
    if case in ("converted", "failed", "invalid-meta"):
        run.assert_called_once()
        assert run.call_args.args[0][1:] == ["convert", source, str(dest)]
        assert run.call_args.kwargs["env"]["RVT_MAT_PY_MB"] == "60"
    else:
        run.assert_not_called()
    if case == "missing":
        assert "not a file: " + source in output
    if case == "failed":
        assert "conversion FAILED (exit 5)" in output
    if case in ("cached", "converted", "invalid-meta"):
        assert ("already cached" if case == "cached" else "converted in 0 s") in output
        assert "rvt-sheets not installed" in output
        assert source + " --sheets" in output
        assert "READY:" in output
    else:
        assert "READY:" not in output


@pytest.mark.parametrize("argv,expected", [
    ([], []),
    (("open", "example.rvt"), ["open", "example.rvt"]),
    (("sheets", "example.rvt"), ["sheets", "example.rvt"]),
    (("a.rvt", "b.rvt", "--sheets"), ["open", "a.rvt", "b.rvt", "--sheets"]),
    (("help",), ["help"]),
])
def test_normalize_argv(cli, argv, expected):
    result = cli.normalize_argv(argv)
    assert type(result) is list
    assert result == expected
    assert result is not argv


def test_normalize_argv_noniterable(cli):
    with pytest.raises(TypeError) as exc:
        cli.normalize_argv(None)
    assert "not iterable" in str(exc.value)


def test_main_uses_system_argv_for_help(cli, monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["rvt-ballet"])
    with pytest.raises(SystemExit) as exc:
        cli.main()
    assert type(exc.value.code) is int and exc.value.code == 0
    output = capsys.readouterr()
    assert "rvt-ballet: read, query, view" in output.out
    assert output.err == ""


def test_main_forwards_query_exit_code(cli):
    with pytest.raises(SystemExit) as exc:
        cli.main(["query", "walls", "sample.rvt", "--json"])
    assert type(exc.value.code) is int and exc.value.code == 7
    rvtballet.fastquery.main.assert_called_once_with(["walls", "sample.rvt", "--json"])


@pytest.mark.parametrize("case", ["at-limit", "above-limit", "forced-error"])
def test_main_convert_size_and_progress(cli, monkeypatch, tmp_path, capsys, case):
    dest = tmp_path / "out"
    dest.mkdir()
    monkeypatch.setenv("RVT_CAPPED", "1")
    monkeypatch.setattr(cli, "BIG_MB", 1.0)
    monkeypatch.setattr(cli, "check_input", lambda _: None)
    size = 1_000_000 if case == "at-limit" else 1_000_001
    filesystem(cli, monkeypatch, exists=lambda _: True, getsize=lambda _: size)
    converter = rvtballet.build.convert
    argv = ["convert", "sample.rvt", str(dest)]
    if case == "at-limit":
        assert cli.main(argv) is None
        converter.assert_called_once_with("sample.rvt", str(dest))
        output = capsys.readouterr()
        assert output.out.strip() == str(dest)
        assert output.err == ""
        return
    if case == "forced-error":
        argv.append("--force")
        converter.side_effect = ValueError("synthetic truncated stream")
    with pytest.raises(SystemExit) as exc:
        cli.main(argv)
    assert type(exc.value.code) is int
    output = capsys.readouterr()
    assert output.out == ""
    if case == "above-limit":
        assert exc.value.code == 3
        assert "geometry conversion needs many GB of RAM" in output.err
        converter.assert_not_called()
    else:
        assert exc.value.code == 1
        assert "cannot convert sample.rvt" in output.err
        converter.assert_called_once_with("sample.rvt", str(dest))
        progress = json.loads((dest / "progress.json").read_text(encoding="ascii"))
        assert progress["stage"] == "error"
        assert progress["pct"] == 0
        assert progress["stages"] == []
        assert "synthetic truncated stream" in progress["msg"]


def test_main_open_filters_bad_input_and_builds_viewer_url(cli, monkeypatch, tmp_path, capsys):
    dest = tmp_path / "sample-cache"
    dest.mkdir()
    (dest / "meta.json").write_text('{"phase":"done"}', encoding="ascii")
    monkeypatch.setattr(cli, "model_dir", lambda _: str(dest))
    monkeypatch.setattr(cli, "check_input", lambda p: "file not found: absent.rvt" if p == "absent.rvt" else None)
    browser = Mock()
    monkeypatch.setattr(cli, "open_browser", browser)
    models = SimpleNamespace(m={})
    models.add = Mock(side_effect=lambda mid, *_: models.m.setdefault(mid, {}))
    rvtballet.server.Models.return_value = models
    rvtballet.server.serve.side_effect = lambda models, port, ready: ready(port or 4321)

    result = cli.main(["open", "absent.rvt", "sample.rvt", "--sheets",
                       "--hide", "Room Tags,Doors", "--workspace", "2"])

    assert result is None
    models.add.assert_called_once_with("sample-cache", str(dest), "sample.rvt")
    assert models.m == {"sample-cache": {"src": "sample.rvt"}}
    url = "http://127.0.0.1:4321/?sheets=1&hide=Room%20Tags%2CDoors#sample-cache"
    browser.assert_called_once_with(url, "2")
    output = capsys.readouterr()
    assert "serving " + url in output.out
    assert "file not found: absent.rvt" in output.err
