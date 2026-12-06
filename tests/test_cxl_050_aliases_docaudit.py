import importlib.util
import io
import os
from pathlib import Path
import random
import string
import sys
from types import ModuleType, SimpleNamespace

import pytest


@pytest.fixture
def load_module(monkeypatch):
    config_root = "/synthetic/config"
    config_calls = []
    plat = ModuleType("rvtballet.plat")

    def config_dir(app):
        config_calls.append(app)
        return config_root

    plat.dirs = SimpleNamespace(config_dir=config_dir)
    monkeypatch.setitem(sys.modules, "rvtballet.plat", plat)

    def load(override=None):
        if override is None:
            monkeypatch.delenv("RVT_BALLET_ALIASES", raising=False)
        else:
            monkeypatch.setenv("RVT_BALLET_ALIASES", override)
        path = Path(__file__).resolve().parents[1] / "rvtballet" / "aliases.py"
        spec = importlib.util.spec_from_file_location("rvtballet.aliases", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    return load, config_root, config_calls


@pytest.fixture
def alias_text():
    rng = random.Random(50)
    alias, argument, comment, hidden = (
        "".join(rng.choices(string.ascii_lowercase, k=12)) for _ in range(4)
    )
    return SimpleNamespace(
        key=alias,
        argument=argument.title() + ".rvt",
        comment=comment,
        hidden=hidden,
    )


class MemoryFiles:
    def __init__(self, module, monkeypatch):
        self.files = {}
        self.directories = []
        self.opens = []
        self.before_mkdir = lambda: None
        monkeypatch.setattr(module, "open", self.open, raising=False)
        monkeypatch.setattr(module, "os", SimpleNamespace(
            path=SimpleNamespace(exists=self.files.__contains__, dirname=os.path.dirname),
            makedirs=self.makedirs,
        ))

    def makedirs(self, path, *, exist_ok):
        self.before_mkdir()
        if not path:
            raise FileNotFoundError(path)
        self.directories.append((path, exist_ok))

    def open(self, path, mode="r", **kwargs):
        self.opens.append((path, mode))
        if mode in ("w", "x"):
            if mode == "x" and path in self.files:
                raise FileExistsError(path)
            self.files[path] = ""
            return SimpleNamespace(write=lambda text: self.files.__setitem__(path, text))
        if path not in self.files:
            raise FileNotFoundError(path)
        return io.StringIO(self.files[path])


@pytest.mark.parametrize("override", [None, "", "/synthetic/custom.pgp"])
def test_config_path_uses_platform_provider_or_environment(load_module, override):
    load, config_root, calls = load_module
    module = load(override)
    # NOTE: The documented home-directory path depends on the platform provider
    # and can be bypassed entirely by the environment override.
    assert module.FILE == (override or os.path.join(config_root, "aliases.pgp"))
    assert calls == ([] if override else ["rvt-ballet"])


def test_first_call_creates_exact_defaults_and_next_call_reads_only(load_module, monkeypatch):
    load, _, _ = load_module
    module = load()
    disk = MemoryFiles(module, monkeypatch)
    assert disk.files == {}
    expected = {
        "z": "fit", "ze": "fit", "f": "find", "sel": "select", "i": "isolate",
        "h": "hide", "sa": "showall", "o": "open", "?": "help",
    }
    assert module.load() == expected
    assert disk.files == {module.FILE: module.DEFAULT}
    assert disk.directories == [(os.path.dirname(module.FILE), True)]
    assert module.load() == expected
    assert disk.opens == [(module.FILE, "w"), (module.FILE, "r"), (module.FILE, "r")]


def test_pgp_lines_comments_and_edit_visibility(load_module, monkeypatch, alias_text):
    load, _, _ = load_module
    module = load()
    disk = MemoryFiles(module, monkeypatch)
    data = alias_text
    original = (
        f"; {data.hidden}, *HELP\r\n"
        f" {data.key.upper()}, *OPEN {data.argument} ; {data.comment}, *FIT\r\n"
        " ?, *HELP"
    )
    disk.files[module.FILE] = original

    # NOTE: load lowercases the entire command string, including its argument.
    assert module.load() == {data.key: f"open {data.argument.lower()}", "?": "help"}
    assert disk.files[module.FILE] == original

    edited = f"{data.key}, *FIT\n"
    disk.files[module.FILE] = edited
    # NOTE: The next load sees the edit directly. Page reload is outside this module.
    assert module.load() == {data.key: "fit"}
    assert disk.files[module.FILE] == edited
    assert disk.opens == [(module.FILE, "r"), (module.FILE, "r")]


@pytest.mark.xfail(strict=True, reason="load lowercases case-sensitive command arguments")
def test_open_argument_preserves_path_case(load_module, monkeypatch, alias_text):
    load, _, _ = load_module
    module = load()
    disk = MemoryFiles(module, monkeypatch)
    data = alias_text
    disk.files[module.FILE] = f"{data.key}, *OPEN {data.argument}\n"
    assert module.load() == {data.key: f"open {data.argument}"}


@pytest.mark.parametrize("expected_to_preserve", [
    False,
    pytest.param(True, marks=pytest.mark.xfail(
        strict=True, reason="nonexclusive first-use write overwrites a newly created file"
    )),
])
def test_file_created_between_check_and_write(
    load_module, monkeypatch, alias_text, expected_to_preserve
):
    load, _, _ = load_module
    module = load()
    disk = MemoryFiles(module, monkeypatch)
    user_text = f"{alias_text.key}, *HELP\n"

    def create_user_file():
        disk.files[module.FILE] = user_text

    disk.before_mkdir = create_user_file
    result = module.load()

    if expected_to_preserve:
        assert disk.files[module.FILE] == user_text
        assert result == {alias_text.key: "help"}
    else:
        # NOTE: A file created after exists() is overwritten with the defaults.
        assert disk.files[module.FILE] == module.DEFAULT
        assert alias_text.key not in result


@pytest.mark.xfail(strict=True, reason="a bare filename override attempts to create an empty directory")
def test_first_call_creates_bare_filename_override(load_module, monkeypatch):
    load, _, _ = load_module
    module = load("aliases.pgp")
    disk = MemoryFiles(module, monkeypatch)
    assert module.load()["z"] == "fit"
    assert disk.files == {"aliases.pgp": module.DEFAULT}
