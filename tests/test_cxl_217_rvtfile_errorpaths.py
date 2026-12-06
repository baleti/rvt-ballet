"""Exercise rvtfile error handling with seeded, synthetic inputs."""

import io
import random
import struct
import sys
from types import ModuleType, SimpleNamespace
import zipfile

import pytest

from rvtballet import rvtfile as rv


PROJECT = "ProjectInformation"
HISTORY = "Global/DocumentIncrementTable"


def fail(error):
    def operation(*args, **kwargs):
        raise error

    return operation


@pytest.fixture
def rng():
    return random.Random(217)


@pytest.fixture
def streams(tmp_path, rng):
    data = {name: rng.randbytes(64) for name in ("BasicFileInfo", PROJECT, HISTORY)}
    original = data.copy()
    container = SimpleNamespace(openstream=lambda name: io.BytesIO(data[name]))
    yield container, data
    assert data == original
    assert list(tmp_path.iterdir()) == []


@pytest.fixture
def source(tmp_path, rng):
    path = tmp_path / "source.bin"
    payload = rng.randbytes(64)
    path.write_bytes(payload)
    original_mtime = path.stat().st_mtime_ns
    yield path
    assert sorted(tmp_path.iterdir()) == [path]
    assert path.read_bytes() == payload
    assert path.stat().st_mtime_ns == original_mtime


@pytest.mark.parametrize("error_type", [OSError, PermissionError, KeyboardInterrupt])
@pytest.mark.parametrize("stage", ["open", "read"])
def test_basic_info_propagates_stream_failure(streams, monkeypatch, error_type, stage):
    container, _ = streams
    broken = fail(error_type("basic stream unavailable"))
    opener = broken if stage == "open" else lambda name: SimpleNamespace(read=broken)
    monkeypatch.setattr(container, "openstream", opener)
    with pytest.raises(error_type, match="basic stream unavailable"):
        rv.basic_info(container)


def test_project_information_bad_member_crc(tmp_path, rng):
    payload = rng.randbytes(64)
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_STORED) as archive:
        archive.writestr(zipfile.ZipInfo("synthetic.xml"), payload)
    raw = buffer.getvalue()
    offset = raw.index(payload)
    damaged = bytearray(raw)
    damaged[offset] ^= rng.randrange(1, 256)
    original = bytes(damaged)
    names = [PROJECT]

    with zipfile.ZipFile(io.BytesIO(damaged)) as archive:
        with pytest.raises(zipfile.BadZipFile, match="Bad CRC-32"):
            archive.read("synthetic.xml")
    container = SimpleNamespace(openstream=lambda name: io.BytesIO(damaged))
    assert rv.project_information(container, names) == {}
    assert damaged == original
    assert names == [PROJECT]
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("helper", [rv.project_information, rv.saves, rv.editors])
def test_metadata_interrupt_escapes_exception_handler(streams, monkeypatch, helper):
    container, _ = streams
    broken = fail(KeyboardInterrupt("metadata read interrupted"))
    if helper is rv.project_information:
        monkeypatch.setattr(container, "openstream", broken)
        args = (container, (PROJECT,))
    else:
        monkeypatch.setitem(sys.modules, "rvtfmt", SimpleNamespace(inflate_stream=broken))
        args = (container,)
    with pytest.raises(KeyboardInterrupt, match="metadata read interrupted"):
        helper(*args)


@pytest.mark.parametrize("helper", [rv.project_information, rv.editors])
@pytest.mark.xfail(strict=True, raises=pytest.fail.Exception,
                   reason="Permission errors are returned as empty metadata")
def test_inaccessible_metadata_is_reported(streams, monkeypatch, helper):
    container, _ = streams
    broken = fail(PermissionError("metadata access denied"))
    if helper is rv.project_information:
        monkeypatch.setattr(container, "openstream", broken)
        args = (container, (PROJECT,))
    else:
        monkeypatch.setitem(sys.modules, "rvtfmt", SimpleNamespace(inflate_stream=broken))
        args = (container,)
    with pytest.raises(PermissionError, match="metadata access denied"):
        helper(*args)


@pytest.mark.xfail(strict=True, raises=pytest.fail.Exception,
                   reason="A late parse error returns incomplete save history")
def test_saves_reports_failure_after_first_record(streams, monkeypatch, rng):
    container, data = streams
    names = ["".join(rng.choices("ABCDEFGHIJKLMNOPQRSTUVWXYZ", k=8)) for _ in range(2)]
    timestamp = 1_700_000_000 + rng.randrange(10_000)
    record_tail = struct.pack("<IIIII", 0, rng.getrandbits(32), rng.getrandbits(32),
                              0, timestamp)
    decoded = b"".join(name.encode("utf-16le") + record_tail for name in names)
    original = bytearray(decoded)

    def inflate(raw):
        assert raw == data[HISTORY]
        return None, original, None

    unpack_from = struct.unpack_from
    offsets = []

    def unpack(fmt, buffer, offset):
        offsets.append(offset)
        if len(offsets) == 2:
            raise OSError("second save record failed")
        return unpack_from(fmt, buffer, offset)

    monkeypatch.setitem(sys.modules, "rvtfmt", SimpleNamespace(inflate_stream=inflate))
    monkeypatch.setattr(rv, "struct", SimpleNamespace(unpack_from=unpack))
    try:
        with pytest.raises(OSError, match="second save record failed"):
            rv.saves(container)
    finally:
        assert offsets == [32, 68]
        assert original == decoded


@pytest.mark.parametrize(
    "stage,error_type",
    [
        ("open", PermissionError),
        ("list", OSError),
        ("size", PermissionError),
        ("basic", OSError),
        ("mtime", KeyboardInterrupt),
    ],
)
def test_file_info_propagates_required_input_failure(source, monkeypatch, stage, error_type):
    broken = fail(error_type(f"synthetic {stage} failure"))
    monkeypatch.setattr(rv, "_paths", lambda: None)
    monkeypatch.setitem(
        sys.modules, "rvtfmt",
        SimpleNamespace(inflate_stream=lambda raw: (None, raw, None)),
    )

    def openstream(name):
        if name == "BasicFileInfo" and stage == "basic":
            return broken()
        return io.BytesIO(source.read_bytes())

    container = SimpleNamespace(
        listdir=broken if stage == "list" else lambda **kwargs: [["BasicFileInfo"]],
        openstream=openstream,
    )
    monkeypatch.setitem(
        sys.modules, "olefile",
        SimpleNamespace(OleFileIO=broken if stage == "open" else lambda path: container),
    )
    monkeypatch.setattr(rv, "os", SimpleNamespace(path=SimpleNamespace(
        getsize=broken if stage == "size" else lambda path: path.stat().st_size,
        getmtime=broken if stage == "mtime" else lambda path: path.stat().st_mtime,
    )))
    with pytest.raises(error_type, match=f"synthetic {stage} failure"):
        rv.file_info(source)


@pytest.mark.xfail(strict=True, raises=pytest.fail.Exception,
                   reason="file_info leaves the owned OLE reader open on error")
def test_file_info_closes_reader_when_listing_fails(source, monkeypatch):
    monkeypatch.setattr(rv, "_paths", lambda: None)
    with io.BytesIO(source.read_bytes()) as handle:
        handle.listdir = fail(OSError("directory read failed"))
        monkeypatch.setitem(sys.modules, "olefile",
                            SimpleNamespace(OleFileIO=lambda path: handle))
        with pytest.raises(OSError, match="directory read failed"):
            rv.file_info(source)
        if not handle.closed:
            pytest.fail("OLE reader was left open")


@pytest.fixture
def index_backend(monkeypatch):
    backend = ModuleType("rvtballet.elemindex")
    monkeypatch.setitem(sys.modules, backend.__name__, backend)
    # Bind the package attribute too, in case another test imported the backend.
    monkeypatch.setattr(sys.modules["rvtballet"], "elemindex", backend, raising=False)
    return backend


@pytest.mark.parametrize("error_type", [FileNotFoundError, OSError])
@pytest.mark.parametrize("build", [False, True])
def test_index_load_fallback(source, index_backend, error_type, build, rng):
    entry = {key: [rng.randrange(100)] for key in
             ("id", "cat", "ownerview", "family", "tag", "has_header")}
    snapshot = {key: values.copy() for key, values in entry.items()}
    failure = error_type("index unavailable")
    calls = []

    def load(path):
        calls.append(("load", path))
        raise failure

    def rebuild(path):
        calls.append(("build", path))
        return entry

    index_backend.load = load
    index_backend.build = rebuild
    with pytest.raises(error_type, match="index unavailable") as caught:
        index_backend.load(source)
    assert type(caught.value) is error_type
    calls.clear()
    result = rv.elements_from_index(source, build=build)
    if build:
        assert result == {
            "id": entry["id"], "cat": entry["cat"], "cat_resolved": None,
            "owner_view": entry["ownerview"], "family": entry["family"],
            "class_tag": entry["tag"], "has_header": entry["has_header"],
        }
        assert calls == [("load", source), ("build", source)]
    else:
        # NOTE: Generic OSError also takes the no-index fallback.
        assert result is None
        assert calls == [("load", source)]
    assert entry == snapshot


@pytest.mark.parametrize(
    "stage,load_error,expected_error,message",
    [
        ("load", KeyboardInterrupt("load interrupted"), KeyboardInterrupt, "load interrupted"),
        ("load", ValueError("invalid index encoding"), ValueError, "invalid index encoding"),
        ("build", FileNotFoundError("index absent"), PermissionError, "build denied"),
    ],
)
def test_index_propagates_load_or_build_failure(
    source, index_backend, stage, load_error, expected_error, message,
):
    index_backend.load = fail(load_error)
    builds = []

    def rebuild(path):
        builds.append(path)
        raise PermissionError("build denied")

    index_backend.build = rebuild
    with pytest.raises(expected_error, match=message):
        rv.elements_from_index(source, build=True)
    assert builds == ([source] if stage == "build" else [])


@pytest.mark.parametrize("build", [False, True])
@pytest.mark.xfail(strict=True, raises=pytest.fail.Exception,
                   reason="An inaccessible index is silently treated as missing")
def test_index_reports_permission_error(source, index_backend, build):
    index_backend.load = fail(PermissionError("index read denied"))
    index_backend.build = lambda path: dict.fromkeys(
        ("id", "cat", "ownerview", "family", "tag", "has_header")
    )
    with pytest.raises(PermissionError, match="index read denied"):
        rv.elements_from_index(source, build=build)
