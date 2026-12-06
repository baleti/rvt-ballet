"""Stateful tests for alias reloads using synthetic configuration files."""

import builtins
import importlib.util
import os
from pathlib import Path
import random
import sys
import types

import pytest


SOURCE = Path(__file__).resolve().parents[1] / "rvtballet" / "aliases.py"
ENV = "RVT_BALLET_ALIASES"
DEFAULT_ALIASES = {
    "z": "fit", "ze": "fit", "f": "find", "sel": "select",
    "i": "isolate", "h": "hide", "sa": "showall", "o": "open", "?": "help",
}


@pytest.fixture
def import_aliases(tmp_path, monkeypatch):
    # The source-only checkout lacks plat. Isolate the relative import without
    # changing the real rvtballet package or consulting the user's config path.
    package = types.ModuleType("_cxl_290")
    package.__path__ = []
    package.plat = types.SimpleNamespace(
        dirs=types.SimpleNamespace(config_dir=lambda name: str(tmp_path / name))
    )
    monkeypatch.setitem(sys.modules, package.__name__, package)
    monkeypatch.delenv(ENV, raising=False)

    def load_module():
        spec = importlib.util.spec_from_file_location("_cxl_290.aliases", SOURCE)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    return load_module


def synthetic_config(rng):
    """Generate bytes and expected records together, without parsing the bytes."""
    key = "A" + str(rng.randrange(10000))
    argument = str(rng.randrange(10000))
    invalid_utf8 = bytes([rng.randrange(0xF5, 0x100)])
    raw = (
        f"{key}, *OPEN Old; ignored\n"
        f" {key.lower()}, *FIND Item,{argument} ; ignored\n"
        "broken line\n, *OPEN\nEmpty, *   \nWrong, OPEN\n"
        "Decode, *SHOW "
    ).encode("ascii") + invalid_utf8 + b"\n"
    return raw, {key.lower(): f"find item,{argument}", "decode": "show \ufffd"}


def container_sizes(module):
    return {
        name: len(value)
        for name, value in vars(module).items()
        # Python owns __builtins__ and the ResourceWarning registry.
        if name not in {"__builtins__", "__warningregistry__"}
        and isinstance(value, (dict, list, set, tuple, frozenset, bytearray))
    }


def exercise_sequence(tmp_path, monkeypatch, import_aliases, seed):
    rng = random.Random(seed)
    paths = (
        tmp_path / "rvt-ballet" / "aliases.pgp",
        tmp_path / "override" / "aliases.pgp",
    )
    module = import_aliases()
    active = pending = paths[0]
    states = dict.fromkeys(paths)
    sizes = container_sizes(module)
    default_bytes = module.DEFAULT.replace("\n", os.linesep).encode("ascii")
    # Each round exercises every transition in a different seeded order.
    # Two loads per transition give 48 calls per sequence.
    for _ in range(4):
        actions = ["write", "reset", "io_error", "repeat", "set_env", "reimport"]
        rng.shuffle(actions)
        for action in actions:
            if action in {"write", "reset", "io_error"}:
                if active.is_dir():
                    active.rmdir()
                elif active.exists():
                    active.unlink()
                if action == "write":
                    states[active] = synthetic_config(rng)
                    active.parent.mkdir(parents=True, exist_ok=True)
                    active.write_bytes(states[active][0])
                elif action == "io_error":
                    active.mkdir(parents=True)
                    states[active] = "directory"
                else:
                    states[active] = None
            elif action == "set_env":
                # FILE is resolved at import time.
                pending = paths[1] if pending == paths[0] else paths[0]
                monkeypatch.setenv(ENV, str(pending) if pending == paths[1] else "")
            elif action == "reimport":
                module = import_aliases()
                active = pending

            state = states[active]
            if state is None:
                state = states[active] = (default_bytes, DEFAULT_ALIASES)
            expected = DEFAULT_ALIASES if state == "directory" else state[1]

            assert Path(module.FILE) == active
            first = module.load()
            assert first == expected, (seed, action, active)
            first.clear()
            assert module.load() == expected, (seed, action, active)
            assert container_sizes(module) == sizes
            if state == "directory":
                assert active.is_dir()
            else:
                assert active.read_bytes() == state[0]


@pytest.mark.parametrize("seed", [290, 29001, 29002])
def test_alias_reload_sequence(tmp_path, monkeypatch, import_aliases, seed):
    exercise_sequence(tmp_path, monkeypatch, import_aliases, seed)


def test_alias_sequence_does_not_leak_file_descriptors(
    tmp_path, monkeypatch, import_aliases
):
    if sys.platform != "linux" or not Path("/proc/self/fd").is_dir():
        pytest.skip("descriptor counting requires Linux procfs")

    before = len(os.listdir("/proc/self/fd"))
    exercise_sequence(tmp_path, monkeypatch, import_aliases, 29003)
    assert len(os.listdir("/proc/self/fd")) == before


@pytest.mark.xfail(strict=True, reason="basename override never creates the default file")
def test_relative_basename_override_creates_default(tmp_path, monkeypatch, import_aliases):
    rng = random.Random(29004)
    filename = f"aliases-{rng.randrange(10000)}.pgp"
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv(ENV, filename)
    module = import_aliases()

    assert module.load() == DEFAULT_ALIASES
    assert (tmp_path / filename).is_file()
    assert (tmp_path / filename).read_text(encoding="ascii") == module.DEFAULT


@pytest.mark.xfail(strict=True, reason="load does not explicitly close its file handles")
def test_load_closes_handles_before_return(monkeypatch, import_aliases):
    module = import_aliases()
    handles = []

    def track_open(*args, **kwargs):
        handle = builtins.open(*args, **kwargs)
        handles.append(handle)
        return handle

    monkeypatch.setattr(module, "open", track_open, raising=False)
    try:
        result = module.load()
        assert all(handle.closed for handle in handles)
        assert result == DEFAULT_ALIASES
    finally:
        for handle in handles:
            handle.close()
