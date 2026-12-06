"""Seeded CLI input tests with synthetic files and no external processes."""

import builtins
import importlib.util
import json
import os
from pathlib import Path
import random
import signal
import sys
import types

import pytest


def raw(seed, size):
    rng = random.Random(seed)
    return bytes(rng.getrandbits(8) for _ in range(size))


def samples():
    rng = random.Random(33)
    yield from [
        ("none", None), ("empty-str", ""), ("empty-bytes", bytes()),
        ("list", []), ("dict", {}), ("negative", -rng.randint(2, 100)),
        ("huge", 1 << rng.randint(90, 120)), ("nan", float("nan")),
        ("nul", "bad\0name"),
    ]
    for label, length, alphabet in [
        ("ascii", 12, "abcxyz012"),
        ("unicode", 12, "\u00e9\u03bb\U0001f642"),
        ("long", 8192, "abcxyz"),
    ]:
        value = "".join(rng.choices(alphabet, k=length))
        yield label, value
        yield label + "-bytes", value.encode()


SAMPLES = tuple(samples())


class CallTimeout(BaseException):
    pass


class SandboxViolation(BaseException):
    pass


def call(fn, *args):
    def expired(signum, frame):
        raise CallTimeout(fn.__name__)

    handler = signal.signal(signal.SIGALRM, expired)
    timer = signal.setitimer(signal.ITIMER_REAL, 2)
    try:
        return fn(*args)
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, handler)
        signal.setitimer(signal.ITIMER_REAL, *timer)


def bug(reason, exc=AssertionError):
    return pytest.mark.xfail(strict=True, reason=reason, raises=exc)


@pytest.fixture
def env(monkeypatch, tmp_path):
    package = pytest.importorskip("rvtballet")
    monkeypatch.chdir(tmp_path)
    for key in tuple(os.environ):
        if key.startswith(("RVT_", "HYPRLAND_")):
            monkeypatch.delenv(key)
    monkeypatch.setenv("RVT_CAPPED", "1")
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    monkeypatch.setattr(sys, "argv", ["rvt-ballet"])
    cache = tmp_path / "cache"
    src = tmp_path / "source-\u03bb.rvt"
    src.write_bytes(raw(33, 64))
    calls = []

    def inside(path):
        resolved = Path(os.fsdecode(path)).resolve()
        if not resolved.is_relative_to(tmp_path):
            raise SandboxViolation(path)
        return resolved

    def guarded_open(path, *args, **kwargs):
        inside(path)
        return builtins.open(path, *args, **kwargs)

    def guard(fn):
        def guarded(path, *args, **kwargs):
            inside(path)
            return fn(path, *args, **kwargs)
        return guarded

    def rename(src, dst):
        return os.rename(inside(src), inside(dst))

    def record(name):
        def recorded(*args, **kwargs):
            calls.append((name, args, kwargs))
        return recorded

    def convert(path, out, log=print):
        inside(path)
        out = inside(out)
        record("convert")(path, out, log)
        out.mkdir(parents=True)
        (out / "meta.json").write_text('{"phase":"done"}', encoding="ascii")

    reader = types.SimpleNamespace(
        CACHE_DIR=str(cache), reader_stamp=lambda: "r", viewer_stamp=lambda: "v"
    )
    plat = types.SimpleNamespace(browser=types.SimpleNamespace(
        app_command=lambda *args, **kwargs: None, open_app=record("browser")
    ))
    for name, stub in {
        "reader": reader, "plat": plat,
        "build": types.SimpleNamespace(convert=convert),
        "server": types.SimpleNamespace(
            Models=lambda: types.SimpleNamespace(m={}, add=record("add")),
            serve=record("serve"),
        ),
    }.items():
        monkeypatch.setattr(package, name, stub, raising=False)

    # Load the real source in isolation so other test modules keep their imports.
    spec = importlib.util.find_spec("rvtballet.cli")
    cli = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cli)
    cli.open = guarded_open
    cli.os = types.SimpleNamespace(**vars(os))
    cli.os.rename = rename
    cli.os.makedirs = guard(os.makedirs)
    cli.shutil = types.SimpleNamespace(rmtree=guard(cli.shutil.rmtree), which=lambda _: None)
    cli.subprocess = types.SimpleNamespace(
        run=record("run"), Popen=record("Popen"),
    )
    return cli, src, cache, calls


PATH_FUNCTIONS = ("model_dir", "check_input", "best_cached", "ensure", "stale_mark", "dir_size")


def path_cases():
    for name in PATH_FUNCTIONS:
        for label, value in (*SAMPLES, ("existing", None), ("existing-bytes", None)):
            marks = []
            if (name == "best_cached" and (isinstance(value, bytes) or label == "existing-bytes")
                    or name in ("model_dir", "ensure") and label == "existing-bytes"):
                marks.append(bug("bytes basename is concatenated with str", TypeError))
            if name == "check_input" and label == "huge":
                marks.append(bug("oversized integer is interpreted as a descriptor", OverflowError))
            if name == "dir_size" and label in ("empty-str", "empty-bytes", "long", "long-bytes"):
                marks.append(bug("invalid directory silently reports zero size", pytest.fail.Exception))
            yield pytest.param(name, label, value, marks=marks, id=f"{name}-{label}")


@pytest.mark.parametrize("name,label,value", list(path_cases()))
def test_path_inputs(env, name, label, value):
    cli, src, cache, calls = env
    if label.startswith("existing"):
        value = os.fsencode(src) if label.endswith("bytes") else str(src)
    fn = getattr(cli, name)
    if not isinstance(value, (str, bytes)):
        if name == "check_input" and type(value) is int:
            # exists() treats integers as descriptors. These are outside the valid range.
            assert call(fn, value).startswith("file not found:")
        elif name == "stale_mark":
            assert call(fn, value) == ""
        else:
            # The immediate stdlib path protocol rejects these argument types.
            with pytest.raises(TypeError):
                call(fn, value)
        return
    if name == "check_input":
        result = call(fn, value)
        assert isinstance(result, str) and result
        assert ("no OLE2 header" if label.startswith("existing") else "file not found:") in result
    elif name == "stale_mark":
        assert call(fn, value) == ""
    elif name == "best_cached":
        if label == "nul":
            with pytest.raises(ValueError):
                call(fn, value)
        else:
            assert call(fn, value) is None
    elif name == "dir_size":
        if label == "nul":
            with pytest.raises(ValueError):
                call(fn, value)
        elif label in ("empty-str", "empty-bytes", "long", "long-bytes"):
            with pytest.raises((OSError, ValueError)):
                call(fn, value)
        else:
            assert call(fn, value) == 0
    elif label == "existing":
        result = call(fn, value)
        assert Path(result).parent == cache / "models"
        assert bool(calls) == (name == "ensure")
    elif label == "existing-bytes":
        assert Path(call(fn, value)).parent == cache / "models"
    else:
        # stat() raises OSError for missing/overlong names and ValueError for NUL.
        with pytest.raises(ValueError if label == "nul" else OSError):
            call(fn, value)


@pytest.mark.parametrize("label,value", SAMPLES, ids=[label for label, _ in SAMPLES])
def test_friendly_error(env, label, value):
    cli, _, _, _ = env
    text = call(cli.friendly_error, value)
    assert text == ("%s: %s" % (type(value).__name__, value))[:200]


@pytest.mark.parametrize("label,value", SAMPLES, ids=[label for label, _ in SAMPLES])
def test_hypr_env(env, monkeypatch, label, value):
    cli, _, _, _ = env
    # Environment values are strings. Bytes and numbers enter via their text form.
    text = os.fsdecode(value) if isinstance(value, bytes) else str(value)
    if value is None:
        monkeypatch.delenv("HYPRLAND_INSTANCE_SIGNATURE", raising=False)
    elif label == "nul":
        with pytest.raises(ValueError):
            monkeypatch.setenv("HYPRLAND_INSTANCE_SIGNATURE", text)
    else:
        monkeypatch.setenv("HYPRLAND_INSTANCE_SIGNATURE", text)
    expected = dict(os.environ)
    assert call(cli.hypr_env) == expected


def test_hypr_env_discovers_newest_socket(env, tmp_path):
    cli, _, _, _ = env
    for name, mtime, socket in [("old", 1, True), ("\u03bb", 2, True), ("missing", 3, False)]:
        instance = tmp_path / "hypr" / name
        instance.mkdir(parents=True)
        if socket:
            (instance / ".socket.sock").write_bytes(raw(35, 0))
        os.utime(instance, (mtime, mtime))
    assert call(cli.hypr_env)["HYPRLAND_INSTANCE_SIGNATURE"] == "\u03bb"


def browser_cases():
    for label, value in SAMPLES:
        for arg in ("url", "workspace", "headless"):
            marks = []
            if arg == "url" and not isinstance(value, str):
                marks.append(bug("Hyprland fallback concatenates a non-string URL", TypeError))
            yield pytest.param(arg, value, marks=marks, id=f"{arg}-{label}")


@pytest.mark.parametrize("arg,value", list(browser_cases()))
def test_open_browser_inputs(env, monkeypatch, arg, value):
    cli, _, cache, calls = env
    args = dict(url="http://127.0.0.1/", workspace="1", headless=False)
    args[arg] = value
    assert call(cli.open_browser, *args.values()) is None
    assert calls.pop()[:2] == ("browser", (args["url"], str(cache / "chromium-profile")))
    monkeypatch.setattr(cli, "sys", types.SimpleNamespace(platform="linux"))
    monkeypatch.setattr(cli.shutil, "which", lambda _: "/synthetic/hyprctl")
    assert call(cli.open_browser, *args.values()) is None
    assert calls[-1][0] == ("run" if args["workspace"] else "browser")


@pytest.mark.parametrize("value", [pytest.param(value, id=label) for label, value in SAMPLES])
def test_normalize_argv(env, value):
    cli, _, _, _ = env
    if not isinstance(value, (str, bytes, list, dict)):
        # list(argv) immediately rejects non-iterable arguments.
        with pytest.raises(TypeError):
            call(cli.normalize_argv, value)
    else:
        chars = list(value)
        # NOTE: normalization consumes arbitrary iterables, including bare strings.
        assert call(cli.normalize_argv, value) == (["open", *chars] if chars else [])


@pytest.mark.parametrize(
    "token",
    [pytest.param(value, id=label, marks=(
        bug("argparse receives a non-text argv token", TypeError)
        if not isinstance(value, str) and label != "empty-bytes" else ()
    )) for label, value in SAMPLES],
)
def test_main_malformed_token(env, token):
    cli, _, _, calls = env
    with pytest.raises(SystemExit) as result:
        call(cli.main, ["open", token])
    assert result.value.code == 2
    assert not calls


@pytest.mark.parametrize(
    "argv", [pytest.param(value, id=label) for label, value in SAMPLES
             if isinstance(value, (int, float))]
)
def test_main_noniterable_argv(env, argv):
    cli, _, _, calls = env
    # The immediate list conversion in normalize_argv rejects scalar numbers.
    with pytest.raises(TypeError):
        call(cli.main, argv)
    assert not calls


@pytest.mark.parametrize("argv", [None, [], {}, "", b""])
def test_main_empty_argv(env, argv):
    cli, _, _, calls = env
    with pytest.raises(SystemExit) as result:
        call(cli.main, argv)
    assert result.value.code == 0
    assert not calls


@pytest.mark.parametrize(
    "label,value",
    [pytest.param(label, value, id=label, marks=(
        bug("prepare splits a scalar filename into paths") if isinstance(value, str) and value else ()
    )) for label, value in SAMPLES],
)
def test_prepare_inputs(env, capsys, label, value):
    cli, _, _, calls = env
    if not isinstance(value, (str, bytes, list, dict)):
        # The for-loop rejects non-iterables at the input boundary.
        with pytest.raises(TypeError):
            call(cli.prepare, value)
    elif isinstance(value, bytes) and value:
        with pytest.raises(TypeError):
            call(cli.prepare, value)
    elif value:
        try:
            call(cli.prepare, value)
        except (TypeError, ValueError):
            return
        assert "not a file:" not in capsys.readouterr().out
    else:
        assert call(cli.prepare, value) is None
        assert "READY:" not in capsys.readouterr().out
    assert not calls


@pytest.mark.xfail(strict=True, reason="prepare misreports an existing scalar filename",
                   raises=AssertionError)
def test_prepare_existing_scalar_filename(env, capsys):
    cli, src, _, _ = env
    try:
        call(cli.prepare, src.name)
    except (TypeError, ValueError):
        return
    output = capsys.readouterr().out
    assert "not a file:" not in output
    assert src.name in output


@pytest.mark.parametrize("encode", [str, os.fsencode])
def test_dir_size_counts_synthetic_file(env, encode):
    cli, src, _, _ = env
    assert call(cli.dir_size, encode(src.parent)) == src.stat().st_size


def cached_entry(src, cache, summary, meta):
    model = cache / "models" / (src.stem + "-previous")
    model.mkdir(parents=True)
    (model / "summary.json").write_text(json.dumps(summary), encoding="ascii")
    (model / "meta.json").write_text(json.dumps(meta), encoding="ascii")
    return model


@pytest.mark.parametrize("mtime", [
    pytest.param(None, marks=bug("missing mtime matches a cached conversion")),
    pytest.param(float("nan"), marks=bug("NaN mtime matches a cached conversion")),
    pytest.param(-1), pytest.param(10**90), pytest.param("wrong"),
])
def test_best_cached_rejects_bad_mtime(env, mtime):
    cli, src, cache, _ = env
    cached_entry(src, cache, {"src": str(src), "size": src.stat().st_size, "mtime": mtime},
                 {"phase": "done"})
    assert call(cli.best_cached, str(src)) is None


def test_best_cached_accepts_matching_mtime(env):
    cli, src, cache, _ = env
    stat = src.stat()
    model = cached_entry(src, cache, {
        "src": str(src), "size": stat.st_size, "mtime": stat.st_mtime,
    }, {"phase": "done"})
    assert call(cli.best_cached, src) == str(model)


@pytest.mark.xfail(strict=True, reason="ensure accepts an incomplete conversion as a cache hit",
                   raises=AssertionError)
def test_ensure_rebuilds_incomplete_cache(env):
    cli, src, _, calls = env
    model = Path(call(cli.model_dir, src))
    model.mkdir(parents=True)
    (model / "meta.json").write_text('{"phase":"building"}', encoding="ascii")
    assert call(cli.ensure, src, False, lambda _: None) == str(model)
    assert len(calls) == 1 and calls[0][0] == "convert"
    assert json.loads((model / "meta.json").read_text())["phase"] == "done"


@pytest.mark.parametrize("force", [
    pytest.param(value, id=label, marks=(
        bug("truthy non-bool force overwrites the cache") if value else ()
    ))
    for label, value in SAMPLES
])
def test_ensure_malformed_force_does_not_replace_cache(env, force):
    cli, src, _, calls = env
    model = Path(call(cli.model_dir, src))
    model.mkdir(parents=True)
    (model / "meta.json").write_text('{"phase":"done"}', encoding="ascii")
    marker = model / "original"
    marker.write_bytes(raw(34, 16))
    try:
        call(cli.ensure, src, force, lambda _: None)
    except (TypeError, ValueError):
        pass
    assert marker.is_file() and marker.read_bytes() == raw(34, 16)
    assert not calls


@pytest.mark.xfail(strict=True, reason="prepare assumes parsed summary JSON is an object",
                   raises=AttributeError)
def test_prepare_handles_non_object_summary(env, capsys):
    cli, src, _, calls = env
    model = Path(call(cli.model_dir, src))
    model.mkdir(parents=True)
    (model / "meta.json").write_text('{"phase":"done"}', encoding="ascii")
    (model / "summary.json").write_text("[]", encoding="ascii")
    call(cli.prepare, [str(src)])
    assert "READY:" in capsys.readouterr().out
    assert not calls
