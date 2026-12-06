"""Error paths through the fastinfo compatibility API on synthetic inputs."""

import io
import random
import sys
import types
import zipfile

import pytest

import rvtballet
from rvtballet import fastinfo, fastquery, rvtfile


def payload(seed):
    return random.Random(seed).randbytes(64)


@pytest.fixture
def source(tmp_path):
    path = tmp_path / "input.bin"
    original = payload(221)
    path.write_bytes(original)
    yield path
    assert list(tmp_path.iterdir()) == [path]
    assert path.read_bytes() == original


@pytest.fixture
def stream(tmp_path):
    class Container:
        data = payload(222)

        def openstream(self, name):
            raise AssertionError(f"unexpected stream: {name}")

    container = Container()
    original = container.data
    yield container
    assert container.data == original
    assert not list(tmp_path.iterdir())


def fail_with(error):
    def fail(*args, **kwargs):
        raise error

    return fail


@pytest.mark.parametrize("kind", [OSError, PermissionError, KeyboardInterrupt])
def test_scan_propagates_delegate_failure(monkeypatch, source, kind):
    error = kind("synthetic scan failure")
    messages = []

    def scan(path, *, log, want_elements):
        assert path == source
        assert want_elements is True
        log("attempted scan")
        raise error

    monkeypatch.setattr(fastquery, "scan", scan)
    with pytest.raises(kind, match="synthetic scan failure") as raised:
        fastinfo.scan(source, log=messages.append, want_elements=True,
                      progress=fail_with(AssertionError("progress called")))
    assert raised.value is error
    assert messages == ["attempted scan"]


def test_basic_info_propagates_read_error(monkeypatch, stream):
    class BrokenStream(io.BytesIO):
        read = fail_with(OSError("synthetic BasicFileInfo read failure"))

    monkeypatch.setattr(stream, "openstream", lambda name: BrokenStream(stream.data))
    with pytest.raises(OSError, match="BasicFileInfo read failure"):
        fastinfo.basic_info(stream)


@pytest.mark.parametrize("kind", [PermissionError, KeyboardInterrupt])
def test_project_information_stream_failure(monkeypatch, stream, kind):
    names = ["ProjectInformation"]
    seen = []

    def openstream(name):
        assert name == "ProjectInformation"
        error = kind("synthetic metadata stream failure")
        seen.append(error)
        raise error

    monkeypatch.setattr(stream, "openstream", openstream)
    if kind is PermissionError:
        assert fastinfo.project_information(stream, names) == {}
    else:
        with pytest.raises(kind, match="metadata stream failure") as raised:
            fastinfo.project_information(stream, names)
        assert raised.value is seen[0]
    assert names == ["ProjectInformation"]
    assert len(seen) == 1
    assert type(seen[0]) is kind
    assert "metadata stream failure" in str(seen[0])


@pytest.mark.xfail(strict=True, raises=pytest.fail.Exception,
                   reason="ProjectInformation silently treats a bad CRC as absent metadata")
def test_project_information_reports_bad_crc(tmp_path):
    member = payload(223)
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w") as archive:
        archive.writestr(zipfile.ZipInfo("info.xml"), member)
    raw = output.getvalue()
    offset = raw.index(member)
    corrupt = raw[:offset] + bytes([member[0] ^ 1]) + raw[offset + 1:]
    names = ["ProjectInformation"]
    container = {"ProjectInformation": bytearray(corrupt)}
    ole = types.SimpleNamespace(openstream=lambda name: io.BytesIO(container[name]))

    with zipfile.ZipFile(io.BytesIO(corrupt)) as archive:
        with pytest.raises(zipfile.BadZipFile, match="Bad CRC-32"):
            archive.read("info.xml")

    try:
        try:
            result = fastinfo.project_information(ole, names)
        except zipfile.BadZipFile as error:
            assert "Bad CRC-32" in str(error)
        else:
            assert result == {}
            pytest.fail("CRC failure was swallowed")
    finally:
        assert container == {"ProjectInformation": corrupt}
        assert names == ["ProjectInformation"]
        assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("helper", [fastinfo.saves, fastinfo.editors])
@pytest.mark.parametrize("kind", [OSError, KeyboardInterrupt])
def test_history_decoder_failure(monkeypatch, stream, helper, kind):
    error = kind("synthetic history decoder failure")
    seen = []

    def inflate(raw):
        seen.append(raw)
        raise error

    def openstream(name):
        assert name == "Global/DocumentIncrementTable"
        return io.BytesIO(stream.data)

    monkeypatch.setitem(sys.modules, "rvtfmt", types.SimpleNamespace(inflate_stream=inflate))
    monkeypatch.setattr(stream, "openstream", openstream)
    if kind is OSError:
        assert helper(stream) == []
        assert type(error) is kind
        assert "history decoder failure" in str(error)
    else:
        with pytest.raises(kind, match="history decoder failure") as raised:
            helper(stream)
        assert raised.value is error
    assert seen == [stream.data]


def test_file_info_propagates_open_failure(monkeypatch, source):
    def open_container(path):
        assert path == source
        raise PermissionError("synthetic container open denied")

    monkeypatch.setattr(rvtfile, "_paths", lambda: None)
    monkeypatch.setitem(sys.modules, "olefile", types.SimpleNamespace(OleFileIO=open_container))
    with pytest.raises(PermissionError, match="container open denied"):
        fastinfo.file_info(source)


@pytest.fixture
def index(monkeypatch):
    backend = types.ModuleType("rvtballet.elemindex")
    backend.load = fail_with(AssertionError("unexpected load"))
    backend.build = fail_with(AssertionError("unexpected build"))
    monkeypatch.setitem(sys.modules, backend.__name__, backend)
    monkeypatch.setattr(rvtballet, "elemindex", backend, raising=False)
    return backend


@pytest.mark.parametrize("kind", [FileNotFoundError, OSError, PermissionError])
def test_elements_from_index_load_failure_without_build(index, monkeypatch, source, kind):
    seen = []

    def load(path):
        assert path == source
        error = kind("synthetic index load failure")
        seen.append(error)
        raise error

    monkeypatch.setattr(index, "load", load)
    # NOTE: PermissionError also returns None, although the docstring describes
    # None as indicating that no up-to-date index exists.
    assert fastinfo.elements_from_index(source) is None
    assert len(seen) == 1
    assert type(seen[0]) is kind
    assert "index load failure" in str(seen[0])


def test_elements_from_index_rebuilds_after_load_failure(index, monkeypatch, source):
    calls = []
    fields = ("id", "cat", "cat_resolved", "ownerview", "family", "tag", "has_header")
    data = {key: [value] for key, value in zip(fields, payload(224))}

    def load(path):
        calls.append(("load", path))
        raise FileNotFoundError("synthetic missing index")

    def build(path):
        calls.append(("build", path))
        return data

    monkeypatch.setattr(index, "load", load)
    monkeypatch.setattr(index, "build", build)
    result = fastinfo.elements_from_index(source, build=True)
    aliases = {"ownerview": "owner_view", "tag": "class_tag"}
    assert result == {aliases.get(key, key): value for key, value in data.items()}
    assert data == {key: [value] for key, value in zip(fields, payload(224))}
    assert calls == [("load", source), ("build", source)]


@pytest.mark.parametrize("stage,kind", [("load", KeyboardInterrupt),
                                        ("build", PermissionError),
                                        ("build", KeyboardInterrupt)])
def test_elements_from_index_propagates_unhandled_failure(
    index, monkeypatch, source, stage, kind
):
    error = kind(f"synthetic index {stage} failure")
    monkeypatch.setattr(index, "load", fail_with(FileNotFoundError("synthetic missing index")))
    monkeypatch.setattr(index, stage, fail_with(error))
    with pytest.raises(kind, match=f"index {stage} failure") as raised:
        fastinfo.elements_from_index(source, build=True)
    assert raised.value is error
