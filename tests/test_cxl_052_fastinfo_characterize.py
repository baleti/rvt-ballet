"""Characterize the deprecated fastinfo API with in-memory stream fixtures."""

from collections import OrderedDict
import io
import random
import string
import struct
import sys
import time
from types import SimpleNamespace
import zipfile

import pytest

import rvtballet
from rvtballet import fastinfo, fastquery, rvtfile


BASIC = "BasicFileInfo"
PROJECT = "ProjectInformation"
HISTORY = "Global/DocumentIncrementTable"
PATH = "synthetic-container"


def word(seed, length=8):
    rng = random.Random(seed)
    return "".join(rng.choices(string.ascii_letters, k=length))


class Streams:
    def __init__(self, streams, entries=()):
        self.streams = streams
        self.entries = entries

    def openstream(self, name):
        if name not in self.streams:
            raise OSError("synthetic stream unavailable: " + name)
        return io.BytesIO(self.streams[name])

    def listdir(self, *, streams):
        assert streams is True
        return self.entries


@pytest.mark.parametrize(
    "lines, expected",
    [
        pytest.param(
            [" Second : {1} ", "First: {0}"],
            [("Second", 1), ("First", 0)],
            id="field-order",
        ),
        pytest.param(
            ["Bare key:", "\tAnother : \t"],
            [("Bare key", None), ("Another", None)],
            id="empty-values",
        ),
        pytest.param(["{0}", "{1}"], [], id="no-field-lines"),
    ],
)
def test_basic_info_order_and_values(lines, expected):
    values = (word(1), word(2))
    raw = "\r\n".join(line.format(*values) for line in lines).encode("utf-16le")
    result = fastinfo.basic_info(Streams({BASIC: raw}))
    assert type(result) is OrderedDict
    assert list(result.items()) == [
        (key, "" if index is None else values[index]) for key, index in expected
    ]


def test_basic_info_read_error_is_propagated():
    class Unreadable(io.BytesIO):
        def read(self):
            raise PermissionError("synthetic stream read denied")

    ole = SimpleNamespace(openstream=lambda name: Unreadable())
    with pytest.raises(PermissionError, match="stream read denied") as caught:
        fastinfo.basic_info(ole)
    assert type(caught.value) is PermissionError


def test_basic_info_marker_can_start_midline():
    # NOTE: The first Worksharing token is used even when it is part of a key.
    value = word(3)
    raw = f"{word(4)}Worksharing: {value}".encode("utf-16le")
    assert fastinfo.basic_info(Streams({BASIC: raw})) == {"Worksharing": value}


def archive(*members):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as zf:
        for name, data in members:
            zf.writestr(zipfile.ZipInfo(name), data.encode("utf-8"))
    return buffer.getvalue()


@pytest.mark.parametrize("kind", ["canonical-order", "empty-archive", "attributes"])
def test_project_information_archive(kind):
    author, building = word(10), word(11)
    if kind == "canonical-order":
        data = archive(("info.xml", f"<Info><Author>{author}</Author>"
                        f"<BuildingName>{building}</BuildingName></Info>"))
        expected = [("BuildingName", building), ("Author", author)]
    elif kind == "empty-archive":
        data = archive()
        expected = []
    else:
        # NOTE: The tag pattern skips elements with attributes.
        data = archive(("info.xml", f'<Info><Author role="{word(12)}">'
                        f"{author}</Author></Info>"))
        expected = []
    result = fastinfo.project_information(Streams({PROJECT: data}), [PROJECT])
    assert type(result) is dict
    assert list(result.items()) == expected


def test_project_information_invalid_names_raises_before_read():
    with pytest.raises(TypeError, match="NoneType"):
        fastinfo.project_information(Streams({}), None)


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason="XML comment is mistaken for project metadata")
def test_project_information_ignores_comment_markup():
    actual_author, commented_author = word(13), word(14)
    data = archive(("info.xml", f"<Info><!-- <Author>{commented_author}</Author> -->"
                    f"<Author>{actual_author}</Author></Info>"))
    # NOTE: The regex reads the commented author before the real XML element.
    assert fastinfo.project_information(Streams({PROJECT: data}), [PROJECT]) == {
        "Author": actual_author,
    }


def save_record(user, timestamp):
    rng = random.Random(52)
    ids = [rng.randrange(1, 2**31) for _ in range(2)]
    return user.encode("utf-16le") + struct.pack("<5I", 0, *ids, 0, timestamp)


@pytest.fixture
def decoder(monkeypatch):
    def inflate(raw):
        return b"", raw, b""

    stub = SimpleNamespace(inflate_stream=inflate)
    monkeypatch.setitem(sys.modules, "rvtfmt", stub)
    return stub


@pytest.mark.parametrize("kind", ["stream-order", "empty-body", "bad-decoder-result",
                                 "mixed-name-lengths"])
def test_saves_decoded_body(decoder, kind):
    first, second = word(20), word(21)
    records = [(first, 1_700_000_005), (second, 1_700_000_001)]
    expected = records
    if kind == "mixed-name-lengths":
        # NOTE: A short username is silently omitted from an otherwise valid table.
        records = [(word(23, length=2), 1_700_000_003), *records]
    raw = b"".join(save_record(*record) for record in records)
    if kind == "empty-body":
        decoder.inflate_stream = lambda data: (data, b"", data)
        expected = []
    elif kind == "bad-decoder-result":
        decoder.inflate_stream = lambda data: (data,)
        expected = []

    result = fastinfo.saves(Streams({HISTORY: raw}))
    assert type(result) is list
    assert result == expected
    assert all(type(record) is tuple and type(record[0]) is str
               and type(record[1]) is int for record in result)


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason="valid two-character user is omitted from saves")
def test_saves_two_character_user(decoder):
    record = (word(22, length=2), 1_700_000_001)
    # NOTE: The documented save layout has no minimum username length.
    assert fastinfo.saves(Streams({HISTORY: save_record(*record)})) == [record]


@pytest.mark.parametrize("kind", ["frequency", "empty-body", "bad-decoder-result"])
def test_editors_decoded_body(decoder, kind):
    first, frequent = word(30), word(31)
    if kind == "frequency":
        names = [first, frequent, frequent.upper(), frequent]
        expected = [frequent, first, frequent.upper()]
    elif kind == "empty-body":
        names, expected = [first], []
        decoder.inflate_stream = lambda data: (data, b"", data)
    else:
        names, expected = [first], []
        decoder.inflate_stream = lambda data: None
    raw = "\0".join(names).encode("utf-16le")
    result = fastinfo.editors(Streams({HISTORY: raw}))
    assert type(result) is list
    assert result == expected
    assert all(type(name) is str for name in result)


@pytest.mark.parametrize("read_history", [fastinfo.saves, fastinfo.editors], ids=["saves", "editors"])
def test_history_decoder_import_error(monkeypatch, read_history):
    monkeypatch.setitem(sys.modules, "rvtfmt", None)
    # NOTE: Decoder import failures escape the stream-error fallback.
    with pytest.raises(ModuleNotFoundError, match="rvtfmt") as caught:
        read_history(Streams({}))
    assert type(caught.value) is ModuleNotFoundError


@pytest.mark.parametrize("kind", ["summary", "empty", "missing-basic", "open-error"])
def test_file_info(monkeypatch, decoder, kind):
    first, newest, tied = (word(seed) for seed in (40, 41, 42))
    size = random.Random(43).randrange(512, 4096)
    entries = [(BASIC,)]
    streams = {BASIC: b""}
    if kind == "summary":
        entries += [
            (PROJECT,), ("Global", "DocumentIncrementTable"),
            ("Partitions", "one"), ("Partitions", "sub", "two"),
            ("PartitionsOther", "three"), ("Other", "Partitions", "four"),
        ]
        streams = {
            BASIC: f"Model: {first}".encode("utf-16le"),
            PROJECT: archive(("info.xml", f"<Author>{newest}</Author>")),
            HISTORY: b"".join(
                save_record(user, timestamp)
                for user, timestamp in [(newest, 1_700_000_010), (first, 1_600_000_000),
                                        (tied, 1_700_000_010)]
            ),
        }
    elif kind == "missing-basic":
        streams = {}

    calls = []

    def open_ole(path):
        calls.append(("open", path))
        if kind == "open-error":
            raise ValueError("synthetic container rejected")
        return Streams(streams, entries)

    def getsize(path):
        calls.append(("size", path))
        return size

    def getmtime(path):
        calls.append(("mtime", path))
        return 0

    monkeypatch.setitem(sys.modules, "olefile", SimpleNamespace(OleFileIO=open_ole))
    monkeypatch.setattr(rvtfile, "_paths", lambda: None)
    monkeypatch.setattr(rvtfile, "os", SimpleNamespace(
        path=SimpleNamespace(getsize=getsize, getmtime=getmtime),
    ))

    if kind == "open-error":
        with pytest.raises(ValueError, match="container rejected"):
            fastinfo.file_info(PATH)
        assert calls == [("open", PATH)]
        return
    if kind == "missing-basic":
        with pytest.raises(OSError, match="BasicFileInfo"):
            fastinfo.file_info(PATH)
        assert calls == [("open", PATH), ("size", PATH)]
        return

    result = fastinfo.file_info(PATH)
    expected = {
        "file_size": size, "info": {}, "project": {}, "editors": [],
        "partitions": 0, "mtime": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(0)),
    }
    if kind == "summary":
        expected.update(
            info={"Model": first}, project={"Author": newest},
            editors=[newest, first, tied], partitions=2, last_saved_by=newest,
            last_saved="2023-11-14 22:13:30 UTC", first_saved="2020-09-13",
            save_records=3,
        )
    assert type(result) is dict
    assert result == expected
    assert {key: type(value) for key, value in result.items()} == {
        key: type(value) for key, value in expected.items()
    }
    assert calls == [("open", PATH), ("size", PATH), ("mtime", PATH)]


@pytest.mark.parametrize("kind", ["fresh", "legacy-empty", "absent", "rebuild", "build-error", "bad-index"])
def test_elements_from_index(monkeypatch, kind):
    rng = random.Random(60)
    index = {key: [rng.randrange(1, 100)] for key in
             ("id", "cat", "cat_resolved", "ownerview", "family", "tag")}
    index["has_header"] = [True]
    if kind == "legacy-empty":
        index = {key: [] for key in index if key != "cat_resolved"}
    elif kind == "bad-index":
        del index["tag"]
    calls = []

    def load(path):
        calls.append(("load", path))
        if kind == "absent":
            raise FileNotFoundError("synthetic index missing")
        if kind in ("rebuild", "build-error"):
            raise OSError("synthetic index unreadable")
        return index

    def build(path):
        calls.append(("build", path))
        if kind == "build-error":
            raise PermissionError("synthetic index cannot be written")
        return index

    stub = SimpleNamespace(load=load, build=build)
    monkeypatch.setattr(rvtballet, "elemindex", stub, raising=False)
    if kind == "build-error":
        with pytest.raises(PermissionError, match="index cannot be written"):
            fastinfo.elements_from_index(PATH, build=True)
    elif kind == "bad-index":
        with pytest.raises(KeyError, match="tag"):
            fastinfo.elements_from_index(PATH, build=True)
    elif kind == "absent":
        assert fastinfo.elements_from_index(PATH) is None
    else:
        result = fastinfo.elements_from_index(PATH, build=kind == "rebuild")
        fields = {
            "id": "id", "cat": "cat", "cat_resolved": "cat_resolved",
            "owner_view": "ownerview", "family": "family", "class_tag": "tag",
            "has_header": "has_header",
        }
        assert type(result) is dict
        assert result.keys() == fields.keys()
        for output, source in fields.items():
            assert result[output] is index.get(source)
    expected_calls = [("load", PATH)]
    if kind in ("rebuild", "build-error"):
        expected_calls.append(("build", PATH))
    assert calls == expected_calls


@pytest.mark.parametrize("kind", ["default", "elements", "empty", "backend-error"])
def test_scan_delegates(monkeypatch, kind):
    calls, messages = [], []
    payload = {} if kind == "empty" else {"grids": [word(70)]}
    path = "" if kind == "empty" else PATH

    def scan(path, log=None, want_elements=False, counts=True, workers=None):
        calls.append((path, log, want_elements, counts, workers))
        if kind == "backend-error":
            raise ValueError("synthetic scan rejected input")
        if log is not None:
            log("synthetic scan")
        return payload

    def progress(*args):
        pytest.fail("legacy progress callback was called")

    monkeypatch.setattr(fastquery, "scan", scan)
    log = messages.append if kind == "elements" else None
    if kind == "backend-error":
        with pytest.raises(ValueError, match="scan rejected input"):
            fastinfo.scan(path)
    elif kind == "elements":
        # NOTE: Even options supported by fastquery.scan are silently ignored.
        result = fastinfo.scan(path, log, True, progress, counts=False, workers=1)
        assert type(result) is dict
        assert result is payload
    else:
        result = fastinfo.scan(path)
        assert type(result) is dict
        assert result is payload
    assert calls == [(path, log, kind == "elements", True, None)]
    assert messages == (["synthetic scan"] if kind == "elements" else [])
