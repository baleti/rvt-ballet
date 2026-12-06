"""Characterize aliases.load with synthetic configuration inputs."""

import importlib.util
import random
import sys
import types
from pathlib import Path

import pytest


DEFAULT_ALIASES = {
    "z": "fit",
    "ze": "fit",
    "f": "find",
    "sel": "select",
    "i": "isolate",
    "h": "hide",
    "sa": "showall",
    "o": "open",
    "?": "help",
}


@pytest.fixture
def aliases(tmp_path, monkeypatch):
    # This source-only checkout lacks plat. The explicit override supplies FILE.
    monkeypatch.setitem(sys.modules, "rvtballet.plat", types.ModuleType("rvtballet.plat"))
    monkeypatch.setenv("RVT_BALLET_ALIASES", str(tmp_path / "aliases.pgp"))
    source = Path(__file__).resolve().parents[1] / "rvtballet" / "aliases.py"
    spec = importlib.util.spec_from_file_location("rvtballet.aliases", source)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_load_keeps_extra_commas_and_internal_spaces(aliases):
    Path(aliases.FILE).write_text(
        "W, *FIND North,  Wing\nS, **SELECT\n", encoding="ascii"
    )

    result = aliases.load()

    assert type(result) is dict
    assert all(type(key) is str and type(value) is str for key, value in result.items())
    # NOTE: Lowercasing also changes the argument text.
    assert result == {"w": "find north,  wing", "s": "*select"}


def test_load_empty_file_has_no_aliases(aliases):
    Path(aliases.FILE).touch()

    result = aliases.load()

    assert type(result) is dict
    assert result == {}


def test_load_replaces_invalid_utf8(aliases):
    rng = random.Random(49)
    invalid = rng.randrange(0x80, 0xC0).to_bytes(1, "big")
    Path(aliases.FILE).write_bytes(b"X, *FIND " + invalid + b"\n")

    result = aliases.load()

    assert type(result) is dict
    assert result == {"x": "find \ufffd"}


def test_load_uses_defaults_when_config_is_a_directory(aliases):
    path = Path(aliases.FILE)
    path.mkdir()

    result = aliases.load()

    assert type(result) is dict
    assert result == DEFAULT_ALIASES
    assert path.is_dir()


def test_load_propagates_non_os_error_for_null_in_path(aliases, monkeypatch):
    monkeypatch.setattr(aliases, "FILE", aliases.FILE + "\x00")

    with pytest.raises(ValueError, match="embedded null byte") as error:
        aliases.load()

    assert error.type is ValueError


@pytest.fixture
def relative_alias_path(aliases, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    path = Path("aliases.pgp")
    monkeypatch.setattr(aliases, "FILE", str(path))
    return path


def test_load_missing_relative_basename_returns_defaults_in_memory(
    aliases, relative_alias_path
):
    result = aliases.load()

    assert type(result) is dict
    assert result == DEFAULT_ALIASES
    # NOTE: An empty directory name prevents the promised first-use write.
    assert not relative_alias_path.exists()


@pytest.mark.xfail(strict=True, reason="load tries to create an empty parent path")
def test_load_creates_missing_relative_basename(aliases, relative_alias_path):
    aliases.load()

    assert relative_alias_path.is_file()
