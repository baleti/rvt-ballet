import builtins
import importlib.util
import os
from pathlib import Path
import random
import signal
import sys
import types

import pytest


@pytest.fixture
def aliases(tmp_path, monkeypatch):
    path = tmp_path / "config" / "aliases.pgp"
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("RVT_BALLET_ALIASES", str(path))
    plat = types.ModuleType("rvtballet.plat")
    plat.dirs = types.SimpleNamespace(config_dir=lambda name: str(tmp_path))
    monkeypatch.setitem(sys.modules, "rvtballet.plat", plat)
    source = Path(__file__).resolve().parents[1] / "rvtballet" / "aliases.py"
    spec = importlib.util.spec_from_file_location("rvtballet.aliases", source)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    def check_path(value):
        if isinstance(value, int):
            pytest.fail("load attempted to open a file descriptor")
        name = os.fsdecode(value)
        # Check the prefix for confinement and let the real IO reject NUL.
        resolved = Path(os.path.realpath(name.split("\0", 1)[0]))
        if not resolved.is_relative_to(tmp_path.resolve()):
            pytest.fail(f"load attempted IO outside tmp_path: {resolved}")

    def guarded_open(value, *args, **kwargs):
        check_path(value)
        return builtins.open(value, *args, **kwargs)

    def guarded_makedirs(value, *args, **kwargs):
        check_path(value)
        return os.makedirs(value, *args, **kwargs)

    monkeypatch.setattr(module, "open", guarded_open, raising=False)
    monkeypatch.setattr(
        module, "os", types.SimpleNamespace(path=os.path, makedirs=guarded_makedirs)
    )
    return module, path


def timed_load(module):
    def expired(signum, frame):
        pytest.fail("aliases.load exceeded 2 seconds")

    previous = signal.signal(signal.SIGALRM, expired)
    try:
        signal.setitimer(signal.ITIMER_REAL, 2)
        return module.load()
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, previous)


def test_load_seeded_contents(aliases):
    module, path = aliases
    path.parent.mkdir()
    rng = random.Random(4801)

    # Arbitrary bytes without a comma cannot form an alias.
    for size in (0, 1, 31, 4096):
        raw = rng.randbytes(size).replace(b",", b".")
        path.write_bytes(raw)
        assert timed_load(module) == {}
        assert path.read_bytes() == raw

    lines = []
    expected = {}
    for index in range(32):
        key = f"\u039b{index}"
        width = rng.choice((1, 8, 32))
        argument = "".join(rng.choices("ABCxyz012\u00c9\u96ea", k=width))
        lines.extend((f"{key}, FIND {argument}", f"{key}, *FIND {argument}"))
        expected[key.lower()] = f"find {argument.lower()}"
    long_argument = "".join(rng.choices("X\u96ea", k=100_000))
    lines.append(f"LONG, *OPEN {long_argument}")
    expected["long"] = f"open {long_argument.lower()}"
    raw = "\n".join(lines).encode("utf-8")
    path.write_bytes(raw)
    assert timed_load(module) == expected
    assert path.read_bytes() == raw


@pytest.mark.parametrize("representation", [str, os.fsencode, Path])
def test_load_accepts_unicode_path_representations(aliases, representation):
    module, path = aliases
    rng = random.Random(4802)
    name = "\u96ea" + "".join(rng.choices("abcdef0123456789", k=12))
    path = path.with_name(name)
    module.FILE = representation(str(path))
    assert timed_load(module)["z"] == "fit"
    assert path.read_text(encoding="utf-8") == module.DEFAULT


@pytest.mark.parametrize("kind", ["empty-str", "empty-bytes", "long", "directory"])
def test_load_falls_back_on_path_io_error(aliases, kind):
    module, path = aliases
    if kind == "directory":
        path.mkdir(parents=True)
        module.FILE = path
    elif kind == "long":
        rng = random.Random(4803)
        module.FILE = str(path.with_name("".join(rng.choices("abc", k=8192))))
    else:
        module.FILE = "" if kind == "empty-str" else b""
    # NOTE: load returns the defaults even when first-use creation fails.
    assert timed_load(module)["z"] == "fit"
    assert all(child.is_dir() for child in path.parent.parent.rglob("*"))


INVALID_TYPE = pytest.mark.xfail(
    strict=True, raises=TypeError, reason="invalid FILE leaks a path TypeError"
)


@pytest.mark.parametrize("value", [
    pytest.param(None, id="none", marks=INVALID_TYPE),
    pytest.param([], id="empty-list", marks=INVALID_TYPE),
    pytest.param({}, id="empty-dict", marks=INVALID_TYPE),
    pytest.param(["aliases.pgp"], id="nonempty-list", marks=INVALID_TYPE),
    pytest.param(-1, id="negative-int", marks=INVALID_TYPE),
    pytest.param(10**100, id="huge-int", marks=pytest.mark.xfail(
        strict=True, raises=OverflowError, reason="FILE overflows the stat fd conversion"
    )),
    pytest.param(float("nan"), id="nan", marks=INVALID_TYPE),
])
def test_load_invalid_path_type(aliases, value):
    module, path = aliases
    module.FILE = value
    assert timed_load(module)["z"] == "fit"
    assert not path.parent.exists()


@pytest.mark.xfail(strict=True, raises=ValueError, reason="NUL in FILE leaks ValueError")
def test_load_nul_path(aliases):
    module, path = aliases
    module.FILE = str(path.with_name("bad\0name"))
    assert timed_load(module)["z"] == "fit"


@pytest.mark.xfail(strict=True, raises=AssertionError, reason="bare FILE skips creation")
def test_load_creates_bare_relative_path(aliases, tmp_path):
    module, path = aliases
    module.FILE = path.name
    assert timed_load(module)["z"] == "fit"
    assert (tmp_path / path.name).is_file()


@pytest.mark.parametrize("damage", ["invalid-utf8", "embedded-nul"])
@pytest.mark.xfail(strict=True, raises=AssertionError, reason="damaged alias is accepted")
def test_load_ignores_damaged_alias(aliases, damage):
    module, path = aliases
    path.parent.mkdir()
    rng = random.Random(4804)
    command = "".join(rng.choices("abcdef", k=12))
    # A continuation byte alone is invalid UTF-8. It decodes to the same
    # replacement character already used in the valid alias above it.
    bad_key = bytes([rng.randrange(0x80, 0xC0)]) if damage == "invalid-utf8" else bytes(1)
    raw = f"\ufffd, *FIT\n".encode("utf-8") + bad_key + f", *{command}\n".encode("ascii")
    path.write_bytes(raw)
    result = timed_load(module)
    assert path.read_bytes() == raw
    assert result == {"\ufffd": "fit"}
