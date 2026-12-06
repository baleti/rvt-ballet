"""Characterize the six public rvtfile helpers with in-memory inputs."""

from collections import OrderedDict
import io
import random
import struct
import sys
import time
import types
import zipfile

import pytest

import rvtballet
from rvtballet import rvtfile


HISTORY = "Global/DocumentIncrementTable"
PROJECT = "ProjectInformation"


class MemoryOle:
    def __init__(self, streams, entries=()):
        self.streams = streams
        self.entries = entries
        self.opened = []
        self.closed = False

    def openstream(self, name):
        self.opened.append(name)
        value = self.streams[name]
        if isinstance(value, Exception):
            raise value
        return io.BytesIO(value)

    def listdir(self, *, streams):
        assert streams is True
        return list(self.entries)

    def close(self):
        self.closed = True


@pytest.mark.parametrize("case", ["ordering", "unaligned", "no-fields", "read-error"])
def test_basic_info(case):
    rng = random.Random(43)
    if case == "read-error":
        ole = MemoryOle({"BasicFileInfo": PermissionError("synthetic stream denied")})
        with pytest.raises(PermissionError, match="stream denied"):
            rvtfile.basic_info(ole)
        return

    if case == "ordering":
        label = str(rng.randrange(100, 999))
        raw = f" B : {label}\n A : second\n B : updated\n : blank key".encode("utf-16le")
        expected = [("B", "updated"), ("A", "second"), ("", "blank key")]
    elif case == "unaligned":
        raw = rng.randbytes(1) + "Worksharing: Off\nVersion: 2026".encode("utf-16le")
        expected = [("Worksharing", "Off"), ("Version", "2026")]
    else:
        raw = str(rng.randrange(100, 999)).encode("utf-16le")
        expected = []

    result = rvtfile.basic_info(MemoryOle({"BasicFileInfo": raw}))
    assert type(result) is OrderedDict
    assert list(result.items()) == expected


def project_zip(members):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name, content in members:
            archive.writestr(zipfile.ZipInfo(name), content)
    return buffer.getvalue()


@pytest.mark.parametrize("case", ["field-order", "xml-structure", "empty-archive", "bad-names"])
def test_project_information(case):
    number = random.Random(44).randrange(100, 999)
    if case == "field-order":
        members = [("project.xml", f"<Address> Lot {number} </Address>\n"
                    f"<ProjectNumber>{number}</ProjectNumber><title>\nPlan\n</title>")]
        expected = [("title", "Plan"), ("ProjectNumber", str(number)), ("Address", f"Lot {number}")]
    elif case == "xml-structure":
        # NOTE: Attributes and nested content cause recognized fields to be omitted.
        members = [("project.xml", f'<Author role="lead">User{number}</Author>'
                    "<title>Phase <b>One</b></title><ClientName>Owner</ClientName>")]
        expected = [("ClientName", "Owner")]
    else:
        members = []
        expected = []

    ole = MemoryOle({PROJECT: project_zip(members)})
    if case == "bad-names":
        with pytest.raises(TypeError, match="iterable"):
            rvtfile.project_information(ole, None)
        assert ole.opened == []
        return

    result = rvtfile.project_information(ole, [PROJECT])
    assert type(result) is dict
    assert list(result.items()) == expected
    assert ole.opened == [PROJECT]


@pytest.fixture
def decoder(monkeypatch):
    def install(inflate):
        monkeypatch.setitem(sys.modules, "rvtfmt", types.SimpleNamespace(inflate_stream=inflate))

    return install


def save_record(name, timestamp, rng):
    ids = [rng.randrange(1, 2**32) for _ in range(2)]
    return name.encode("utf-16le") + struct.pack("<IIIII", 0, *ids, 0, timestamp)


@pytest.mark.parametrize("case", ["source-order", "punctuation", "empty-inflation", "partial"])
def test_saves(decoder, case):
    rng = random.Random(45)
    name = f"User{rng.randrange(100, 999)}"
    timestamp = rng.randrange(1_600_000_000, 1_700_000_000)
    if case == "source-order":
        raw = save_record(name, timestamp, rng) + save_record("Earlier", timestamp - 1, rng)
        expected = [(name, timestamp), ("Earlier", timestamp - 1)]
    elif case == "punctuation":
        raw = save_record("! 7", timestamp, rng)
        expected = [("! 7", timestamp)]
    elif case == "empty-inflation":
        raw, expected = bytes(), []
    else:
        # NOTE: A payload ending inside a record silently returns the valid prefix.
        raw = save_record(name, timestamp, rng) + save_record("Partial", timestamp, rng)[:-1]
        expected = [(name, timestamp)]

    encoded = rng.randbytes(16)
    calls = []

    def inflate(data):
        calls.append(data)
        return None, raw, None

    decoder(inflate)
    result = rvtfile.saves(MemoryOle({HISTORY: encoded}))
    assert calls == [encoded]
    assert type(result) is list
    assert result == expected
    assert all(type(row) is tuple and type(row[0]) is str and type(row[1]) is int for row in result)


@pytest.mark.parametrize("case", ["frequency", "ascii-boundaries", "no-printable-runs", "bad-payload"])
def test_editors(decoder, case):
    rng = random.Random(46)
    suffix = rng.randrange(100, 999)
    if case == "frequency":
        names = [f"Ada{suffix}", "Bob", "bob", "Bob", "Zed", "Zed"]
        expected = ["Bob", "Zed", f"Ada{suffix}", "bob"]
    elif case == "ascii-boundaries":
        # NOTE: The ASCII-only match loses the leading accented character.
        names = ["Ab", "a1bc", " abc ", "\u00c9lodie"]
        expected = [" abc ", "lodie"]
    else:
        names = [chr(rng.randrange(1, 32)) for _ in range(8)]
        expected = []

    inflated = "\x00".join(names).encode("utf-16le")
    decoder(lambda data: (None, None if case == "bad-payload" else inflated, None))
    result = rvtfile.editors(MemoryOle({HISTORY: rng.randbytes(12)}))
    assert type(result) is list
    assert result == expected
    assert all(type(name) is str for name in result)


@pytest.mark.xfail(strict=True, raises=AssertionError, reason="editors truncates UTF-16 names")
def test_editors_preserves_accented_name(decoder):
    suffix = random.Random(50).randrange(100, 999)
    name = f"\u00c9lodie{suffix}"
    decoder(lambda data: (None, data, None))
    # NOTE: The editor is returned as lodie plus the suffix, losing the first letter.
    assert rvtfile.editors(MemoryOle({HISTORY: name.encode("utf-16le")})) == [name]


@pytest.mark.parametrize("helper", [rvtfile.saves, rvtfile.editors])
def test_history_import_error(monkeypatch, helper):
    monkeypatch.setitem(sys.modules, "rvtfmt", None)
    with pytest.raises(ModuleNotFoundError, match="rvtfmt"):
        helper(MemoryOle({}))


@pytest.fixture
def file_backend(monkeypatch, decoder):
    rng = random.Random(47)
    path = "memory-only.rvt"
    mtime = rng.randrange(1_600_000_000, 1_700_000_000)
    size = rng.randrange(4096, 8192)

    def install(ole):
        def open_ole(actual_path):
            assert actual_path == path
            if isinstance(ole, Exception):
                raise ole
            return ole

        monkeypatch.setattr(rvtfile, "_paths", lambda: None)
        monkeypatch.setitem(sys.modules, "olefile", types.SimpleNamespace(OleFileIO=open_ole))
        monkeypatch.setattr(rvtfile, "os", types.SimpleNamespace(path=types.SimpleNamespace(
            getsize=lambda _: size, getmtime=lambda _: mtime)))
        decoder(lambda raw: (None, raw, None))
        return path, {"file_size": size, "mtime": time.strftime(
            "%Y-%m-%d %H:%M:%S", time.localtime(mtime))}

    return install


def test_file_info_header_summary(file_backend):
    rng = random.Random(48)
    timestamp = 1_700_000_000
    raw = (save_record("First", timestamp - 86400, rng)
           + save_record("Latest", timestamp, rng)
           + save_record("Tied", timestamp, rng))
    ole = MemoryOle({
        "BasicFileInfo": "Version: 2026".encode("utf-16le"),
        PROJECT: project_zip([("project.xml", "<title>Plan</title>")]),
        HISTORY: raw,
    }, entries=[["BasicFileInfo"], [PROJECT], ["Global", "DocumentIncrementTable"],
                ["Partitions", "one"], ["Partitions", "nested", "two"], ["PartitionsExtra", "x"]])
    path, metadata = file_backend(ole)

    result = rvtfile.file_info(path)
    assert type(result) is dict
    assert type(result["info"]) is dict
    assert type(result["project"]) is dict
    assert type(result["editors"]) is list
    assert all(type(result[key]) is int for key in ("file_size", "partitions", "save_records"))
    assert result == {
        **metadata, "info": {"Version": "2026"}, "project": {"title": "Plan"},
        "editors": ["First", "Latest", "Tied"], "partitions": 2,
        "last_saved_by": "Latest", "last_saved": "2023-11-14 22:13:20 UTC",
        "first_saved": "2023-11-13", "save_records": 3,
    }
    assert ole.opened == ["BasicFileInfo", PROJECT, HISTORY, HISTORY]


def test_file_info_empty_headers(file_backend):
    path, metadata = file_backend(MemoryOle({"BasicFileInfo": bytes()}))
    result = rvtfile.file_info(path)
    assert type(result) is dict
    assert result == {**metadata, "info": {}, "project": {}, "editors": [], "partitions": 0}


@pytest.mark.parametrize("stage", ["open", "basic-info"])
def test_file_info_errors(file_backend, stage):
    invalid = OSError("synthetic container rejected")
    if stage == "basic-info":
        invalid = MemoryOle({"BasicFileInfo": OSError("synthetic header rejected")})
    path, _ = file_backend(invalid)
    message = "container rejected" if stage == "open" else "header rejected"
    with pytest.raises(OSError, match=message):
        rvtfile.file_info(path)


@pytest.mark.xfail(strict=True, raises=AssertionError, reason="file_info leaves its OLE reader open")
def test_file_info_closes_owned_reader(file_backend):
    ole = MemoryOle({"BasicFileInfo": "Version".encode("utf-16le")})
    path, _ = file_backend(ole)
    rvtfile.file_info(path)
    # NOTE: The reader is opened by file_info but never explicitly closed.
    assert ole.closed


@pytest.mark.parametrize("case", ["cache-hit", "legacy-empty", "missing", "rebuild", "bad-load", "bad-build"])
def test_elements_from_index(monkeypatch, case):
    rng = random.Random(49)
    path = "memory-only.rvt"
    fields = {"id": "id", "cat": "cat", "owner_view": "ownerview",
              "family": "family", "class_tag": "tag", "has_header": "has_header"}
    index = {key: [rng.randrange(1, 100)] for key in fields.values()}
    index["has_header"] = [True]
    if case == "legacy-empty":
        index = {key: [] for key in index}
    else:
        index["cat_resolved"] = [-rng.randrange(100, 999)]

    calls = []

    def load(actual_path):
        calls.append(("load", actual_path))
        if case == "missing":
            raise FileNotFoundError("synthetic cache miss")
        if case in ("rebuild", "bad-build"):
            raise OSError("synthetic stale cache")
        if case == "bad-load":
            raise ValueError("synthetic invalid index schema")
        return index

    def build(actual_path):
        calls.append(("build", actual_path))
        if case == "bad-build":
            raise OSError("synthetic build failed")
        return index

    monkeypatch.setattr(rvtballet, "elemindex", types.SimpleNamespace(load=load, build=build),
                        raising=False)
    expected_calls = [("load", path)]
    if case == "bad-load":
        with pytest.raises(ValueError, match="invalid index schema"):
            rvtfile.elements_from_index(path, build=True)
    elif case == "bad-build":
        with pytest.raises(OSError, match="build failed"):
            rvtfile.elements_from_index(path, build=True)
        expected_calls.append(("build", path))
    elif case == "missing":
        assert rvtfile.elements_from_index(path) is None
    else:
        result = rvtfile.elements_from_index(path, build=True)
        if case == "rebuild":
            expected_calls.append(("build", path))
        assert type(result) is dict
        assert set(result) == {*fields, "cat_resolved"}
        for key, source in fields.items():
            assert result[key] is index[source]
        assert result["cat_resolved"] is index.get("cat_resolved")
    assert calls == expected_calls
