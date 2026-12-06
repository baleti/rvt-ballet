"""Boundary tests for the PGP text parser, with in-memory input only."""

import importlib.util
import io
from pathlib import Path
import random
import string
import types

import pytest

import rvtballet


@pytest.fixture
def aliases(monkeypatch):
    plat = types.ModuleType("rvtballet.plat")
    monkeypatch.setattr(rvtballet, "plat", plat, raising=False)
    monkeypatch.setenv("RVT_BALLET_ALIASES", "synthetic/aliases.pgp")
    source = Path(rvtballet.__file__).with_name("aliases.py")
    spec = importlib.util.spec_from_file_location("rvtballet.aliases", source)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.setattr(
        module, "os", types.SimpleNamespace(path=types.SimpleNamespace(exists=lambda _: True))
    )
    return module


@pytest.fixture
def pgp(aliases, monkeypatch):
    def parse(text):
        raw = text.encode("ascii")

        def open_text(path, *, encoding, errors):
            assert path == aliases.FILE
            return io.TextIOWrapper(io.BytesIO(raw), encoding=encoding, errors=errors)

        monkeypatch.setattr(aliases, "open", open_text, raising=False)
        return aliases.load()

    return parse


def token(length):
    rng = random.Random(289)
    return "".join(rng.choice(string.ascii_uppercase) for _ in range(length))


@pytest.mark.parametrize("length", [0, 1, 2])
def test_trimmed_command_length(pgp, length):
    body = token(max(0, length - 1))
    field = ("*" + body) if length else ""
    expected = {"x": body.lower()} if length == 2 else {}
    assert pgp(f"X,  {field}  ") == expected


@pytest.mark.parametrize("length", [0, 1, 2])
def test_trimmed_alias_length(pgp, length):
    key = token(length)
    assert pgp(f"  {key}  , *GO") == ({key.lower(): "go"} if key else {})


@pytest.mark.parametrize(
    "commas, expected", [(0, {}), (1, {"x": "go"}), (2, {"x": "go,next"})]
)
def test_comma_split_count(pgp, commas, expected):
    assert pgp("X" + ["", ",*GO", ",*GO,NEXT"][commas]) == expected


@pytest.mark.parametrize("semicolons", [0, 1, 2])
def test_first_comment_boundary(pgp, semicolons):
    suffix = "; IGNORE" * semicolons
    assert pgp(f"X,*GO{suffix}\n; Y,*HIDE; IGNORED\n") == {"x": "go"}


@pytest.mark.parametrize("prefix", ["", "*", "**"])
def test_star_is_required_and_only_one_is_removed(pgp, prefix):
    expected = {"*": "go", "**": "*go"}
    assert pgp(f"X,{prefix}GO") == ({"x": expected[prefix]} if prefix else {})


@pytest.mark.parametrize("value", [0, 1, 2, -1, 2**31 - 1, 2**31, 2**32 - 1, 2**32, 2**63])
def test_decimal_tokens_preserved_verbatim(pgp, value):
    argument = token(6)
    assert pgp(f"{value},*GO {argument} {value}") == {
        str(value): f"go {argument.lower()} {value}"
    }


partial_write_xfail = pytest.mark.xfail(
    strict=True,
    raises=AssertionError,
    reason="Failed default write leaves a truncated alias that the next load accepts",
)


@pytest.mark.parametrize(
    "missing_command_chars",
    [0, pytest.param(1, marks=partial_write_xfail), pytest.param(2, marks=partial_write_xfail)],
)
def test_partial_default_write_does_not_change_next_load(
    aliases, monkeypatch, missing_command_chars
):
    key = token(2)
    command = token(4)
    aliases.DEFAULT = f"{key},*{command}\n"
    files = {}

    class PartialWriter(io.StringIO):
        def write(self, content):
            files[aliases.FILE] = content[: -1 - missing_command_chars]
            raise OSError("synthetic disk full")

    def open_text(path, mode="r", **kwargs):
        return PartialWriter() if mode == "w" else io.StringIO(files[path])

    aliases.os.path.exists = files.__contains__
    aliases.os.path.dirname = lambda path: path.rpartition("/")[0]
    aliases.os.makedirs = lambda path, *, exist_ok: None
    monkeypatch.setattr(aliases, "open", open_text, raising=False)

    expected = {key.lower(): command.lower()}
    assert aliases.load() == expected
    assert aliases.load() == expected
