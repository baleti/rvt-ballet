"""Audit rvtfile's documented contracts without opening a project file."""
import importlib
import io
import random
import struct
import sys
import time
import types
import zipfile

import pytest

from rvtballet import rvtfile as rv


@pytest.fixture
def rng():
    return random.Random(44)


def test_tune_defaults_and_arena_limit(monkeypatch):
    calls = []

    def cdll(name):
        calls.append(name)
        return types.SimpleNamespace(mallopt=lambda *args: calls.append(args))

    monkeypatch.delenv("RVT_THREADS", raising=False)
    monkeypatch.setitem(sys.modules, "ctypes", types.SimpleNamespace(CDLL=cdll))
    rv._tune()
    assert rv.os.environ["RVT_THREADS"] == "1"
    monkeypatch.setenv("RVT_THREADS", "4")
    rv._tune()
    # NOTE: One thread is the default. A caller override takes precedence.
    assert rv.os.environ["RVT_THREADS"] == "4"
    assert calls == ["libc.so.6", (-8, 1)] * 2


def test_trim_requests_no_padding(monkeypatch):
    calls = []

    def cdll(name):
        calls.append(name)
        return types.SimpleNamespace(malloc_trim=lambda pad: calls.append(pad))

    monkeypatch.setitem(sys.modules, "ctypes", types.SimpleNamespace(CDLL=cdll))
    rv._trim()
    assert calls == ["libc.so.6", 0]


@pytest.mark.parametrize("error", [OSError, AttributeError])
@pytest.mark.parametrize("helper", [rv._tune, rv._trim])
def test_allocator_helpers_allow_missing_libc(monkeypatch, helper, error):
    def unavailable(name):
        raise error(name)

    monkeypatch.setenv("RVT_THREADS", "2")
    monkeypatch.setitem(sys.modules, "ctypes", types.SimpleNamespace(CDLL=unavailable))
    assert helper() is None
    assert rv.os.environ["RVT_THREADS"] == "2"


@pytest.mark.parametrize("resident", [255, 256, 257])
def test_rss_reports_whole_mib_from_resident_pages(monkeypatch, resident):
    def statm(path):
        assert path == "/proc/self/statm"
        return io.StringIO(f"9000 {resident} 5 0 0 0 0\n")

    def sysconf(name):
        assert name == "SC_PAGE_SIZE"
        return 4096

    monkeypatch.setattr(rv, "open", statm, raising=False)
    monkeypatch.setattr(rv, "os", types.SimpleNamespace(sysconf=sysconf))
    assert rv._rss_mb() == resident // 256


@pytest.mark.parametrize("statm", [None, "", "100 bad"])
def test_rss_reports_unavailable(monkeypatch, statm):
    def open_statm(path):
        if statm is None:
            raise OSError(path)
        return io.StringIO(statm)

    monkeypatch.setattr(rv, "open", open_statm, raising=False)
    assert rv._rss_mb() == -1


def test_paths_order_and_idempotence(monkeypatch):
    entries = ["existing"]
    monkeypatch.setattr(rv, "sys", types.SimpleNamespace(path=entries))
    monkeypatch.setattr(rv, "os", types.SimpleNamespace(
        environ={"RVT_READER_DIR": "/reader"},
        path=types.SimpleNamespace(
            expanduser=lambda path: path.replace("~", "/home/synthetic"),
            isdir=lambda path: path != "/home/synthetic/rvt-research",
        ),
    ))
    monkeypatch.delattr("rvtballet.plat", raising=False)

    class SiblingPaths:
        def find_spec(self, fullname, path, target=None):
            if fullname == "rvtballet.plat":
                assert entries == ["existing", "/reader", "/home/synthetic/src/rvt-core/python"]
                return importlib.util.spec_from_loader(fullname, self)

        def create_module(self, spec):
            return None

        def exec_module(self, module):
            entries.extend(["/siblings/rvt-core", "/siblings/rvt-sheets"])

    with monkeypatch.context() as imports:
        imports.setattr(sys, "meta_path", [SiblingPaths(), *sys.meta_path])
        imports.delitem(sys.modules, "rvtballet.plat", raising=False)
        try:
            rv._paths()
            rv._paths()
        finally:
            sys.modules.pop("rvtballet.plat", None)
            monkeypatch.delattr("rvtballet.plat", raising=False)
    assert entries == ["existing", "/reader", "/home/synthetic/src/rvt-core/python",
                       "/siblings/rvt-core", "/siblings/rvt-sheets"]


def test_paths_survives_missing_platform_module(monkeypatch):
    entries = []
    monkeypatch.setattr(rv, "sys", types.SimpleNamespace(path=entries))
    monkeypatch.setattr(rv, "os", types.SimpleNamespace(
        environ={}, path=types.SimpleNamespace(expanduser=str, isdir=lambda path: True)))
    monkeypatch.delattr("rvtballet.plat", raising=False)
    monkeypatch.setitem(sys.modules, "rvtballet.plat", None)
    rv._paths()
    assert entries == ["~/rvt-research", "~/src/rvt-core/python"]


class MemoryContainer:
    def __init__(self, streams):
        self.streams = streams
        self.opened = []

    def openstream(self, name):
        assert not name.startswith("Partitions/"), name
        self.opened.append(name)
        return io.BytesIO(self.streams[name])

    def listdir(self, *, streams):
        assert streams is True
        return [name.split("/") for name in self.streams]


def letters(rng):
    return "".join(rng.choice("ABCDEFGHIJKLMNOPQRSTUVWXYZ") for _ in range(8))


def save_record(rng, user, timestamp, *, prefix=0, padding=0):
    # High bytes keep the synthetic IDs separate from the ASCII name runs.
    ids = [rng.randrange(0x80000000, 0xFFFFFFFF) for _ in range(2)]
    return user.encode("utf-16le") + struct.pack("<5I", prefix, *ids, padding, timestamp)


@pytest.fixture
def save_stream(monkeypatch, rng):
    token = rng.randbytes(13)

    def make(records):
        def inflate(payload):
            assert payload == token
            return rng.randbytes(7), records, rng.randbytes(5)

        monkeypatch.setitem(sys.modules, "rvtfmt", types.SimpleNamespace(inflate_stream=inflate))
        return {"Global/DocumentIncrementTable": token}

    return make


@pytest.mark.parametrize("with_saves", [True, False])
def test_file_info_reads_only_metadata_and_summarizes_save_seconds(
    monkeypatch, rng, save_stream, with_saves
):
    path = "synthetic"
    early, late, editor = (letters(rng) for _ in range(3))
    first, last = 1_600_000_000, 1_700_000_000
    records = (save_record(rng, late, last) + save_record(rng, early, first)
               + save_record(rng, editor, first + 1) + save_record(rng, editor, first + 2))
    title = letters(rng)
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w") as zipped:
        zipped.writestr(zipfile.ZipInfo(letters(rng)), f"<title>{title}</title>".encode("utf-8"))
    streams = {
        "BasicFileInfo": f"Worksharing: {title}".encode("utf-16le"),
        "ProjectInformation": archive.getvalue(),
        "Partitions/One": rng.randbytes(8),
        "Partitions/Nested/Two": rng.randbytes(8),
        "PartitionsExtra/Three": rng.randbytes(8),
        **save_stream(records if with_saves else rng.randbytes(2)),
    }
    container = MemoryContainer(streams)
    calls = []

    def open_container(filename):
        calls.append(("ole", filename))
        return container

    def stat_value(filename, value):
        assert filename == path
        return value

    size = sum(map(len, streams.values()))
    monkeypatch.setattr(rv, "_paths", lambda: calls.append("paths"))
    monkeypatch.setitem(sys.modules, "olefile", types.SimpleNamespace(OleFileIO=open_container))
    monkeypatch.setattr(rv, "os", types.SimpleNamespace(path=types.SimpleNamespace(
        getsize=lambda filename: stat_value(filename, size),
        getmtime=lambda filename: stat_value(filename, 0),
    )))
    monkeypatch.setattr(rv, "time", types.SimpleNamespace(
        gmtime=time.gmtime, localtime=time.gmtime, strftime=time.strftime))
    result = rv.file_info(path)
    assert calls == ["paths", ("ole", path)]
    assert container.opened == ["BasicFileInfo", "ProjectInformation",
                                "Global/DocumentIncrementTable", "Global/DocumentIncrementTable"]
    expected = {
        "file_size": size,
        "info": {"Worksharing": title},
        "project": {"title": title},
        "editors": [editor, late, early] if with_saves else [],
        "partitions": 2,
        "mtime": "1970-01-01 00:00:00",
    }
    if with_saves:
        expected.update(last_saved_by=late, last_saved="2023-11-14 22:13:20 UTC",
                        first_saved="2020-09-13", save_records=4)
    assert result == expected


@pytest.fixture(params=["nonzero-prefix", "nonzero-padding", "unicode-name"])
def save_case(request, rng, save_stream):
    time_seconds = rng.randrange(1_600_000_000, 1_700_000_000)
    user = letters(rng)
    options = {}
    if request.param == "nonzero-prefix":
        options["prefix"] = rng.randrange(0x80000000, 0xFFFFFFFF)
    elif request.param == "nonzero-padding":
        options["padding"] = rng.randrange(0x80000000, 0xFFFFFFFF)
    else:
        user = "\u00e9" + user
    raw = save_record(rng, user, time_seconds, **options)
    actual_user = user[1:] if request.param == "unicode-name" else user
    documented = [] if options else [(user, time_seconds)]
    return MemoryContainer(save_stream(raw)), [(actual_user, time_seconds)], documented


def test_save_record_layout_observed(save_case):
    container, actual, _ = save_case
    # NOTE: Both zero words are unchecked, and a non-ASCII prefix is lost.
    assert rv.saves(container) == actual


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason="saves ignores zero words and truncates UTF-16 names to ASCII runs")
def test_save_record_layout_contract(save_case):
    container, _, documented = save_case
    assert rv.saves(container) == documented


def test_reduce_view_field_order_and_schedule_class(rng):
    # ViewSchedule is the query alias. The reducer receives DBViewSchedule.
    keys = ("m_viewName", "m_sheetNumber", "m_issueDate", "m_drawnBy",
            "m_sheetViewportElemIds", "m_isTemplate", "m_scale", "m_text",
            "m_name", "m_approvedBy", "m_explicitlyPresentRevisionIds",
            "m_revNumMap", "m_dbDrawingId")
    values = {key: rng.getrandbits(24) for key in reversed(keys)}
    record = {"id": rng.randrange(1, 1000), "fields": {**values, "tree": rng.randbytes(80)}}
    reduced = rv._reduce("DBViewSchedule", record)
    assert reduced["id"] == record["id"]
    assert list(reduced["fields"].items()) == [(key, values[key]) for key in keys]
    # NOTE: The literal ViewSchedule name falls outside the DBView prefix.
    assert rv._reduce("ViewSchedule", record) == {"id": record["id"], "fields": {}}


def test_legacy_file_helpers_are_shared():
    from rvtballet import fastinfo

    for name in ("_tune", "_rss_mb", "_trim", "_paths", "basic_info", "project_information",
                 "saves", "editors", "_reduce", "_plausible", "_sc", "file_info",
                 "elements_from_index"):
        assert getattr(fastinfo, name) is getattr(rv, name)


@pytest.mark.parametrize("state", ["fresh", "legacy", "absent", "stale"])
@pytest.mark.parametrize("build", [False, True])
def test_index_adapter(state, build, monkeypatch, rng):
    from rvtballet import fastquery

    raw = (rng.randrange(1, 1000), -rng.randrange(2, 1000), -1)
    resolved = (raw[1], raw[1], -(2 ** 62))
    assert resolved[-1] == fastquery.NOCAT
    data = {
        "id": tuple(rng.sample(range(1, 1000), 3)),
        "cat": raw,
        "cat_resolved": resolved,
        "ownerview": (rng.randrange(1, 1000), -1, -1),
        "family": (-1, rng.randrange(1, 1000), -1),
        "tag": tuple(rng.sample(range(1000), 3)),
        "has_header": (True, True, False),
    }
    calls = []

    def load(path):
        calls.append(("load", path))
        if state == "absent":
            raise FileNotFoundError(path)
        if state == "stale":
            raise OSError("stale fingerprint")
        if state == "legacy":
            return {key: value for key, value in data.items() if key != "cat_resolved"}
        return data

    def rebuild(path):
        calls.append(("build", path))
        return data

    def unexpected_scan(*args, **kwargs):
        pytest.fail("index adapter called scan")

    monkeypatch.setattr(fastquery, "scan", unexpected_scan)
    monkeypatch.setattr(rv, "_paths", unexpected_scan)
    monkeypatch.delattr("rvtballet.elemindex", raising=False)
    monkeypatch.setitem(sys.modules, "rvtballet.elemindex",
                        types.SimpleNamespace(load=load, build=rebuild))
    result = rv.elements_from_index("synthetic", build=build)
    missed = state in ("absent", "stale")
    assert calls == [("load", "synthetic")] + ([("build", "synthetic")] if missed and build else [])
    if missed and not build:
        assert result is None
        return
    # NOTE: cat_resolved is always a key. A legacy index supplies None.
    keys = {"id": "id", "cat": "cat", "cat_resolved": "cat_resolved",
            "owner_view": "ownerview", "family": "family", "class_tag": "tag",
            "has_header": "has_header"}
    assert set(result) == set(keys)
    for output, entry in keys.items():
        assert result[output] is (None if state == "legacy" and output == "cat_resolved"
                                  else data[entry])


def test_index_package_unavailable(monkeypatch):
    monkeypatch.delattr("rvtballet.elemindex", raising=False)
    monkeypatch.setitem(sys.modules, "rvtballet.elemindex", None)
    # NOTE: A missing backend raises before the cache-miss handler.
    with pytest.raises(ImportError, match="elemindex"):
        rv.elements_from_index("synthetic")


@pytest.mark.parametrize(("cls", "keys"), [
    ("ProjectRevision", ("m_description", "m_date", "m_numberStr", "m_sequenceNumber",
                         "m_issuedBy", "m_issuedTo", "m_issued")),
    ("Grid", ("m_text",)),
    ("ProjectPhase", ("m_name",)),
    ("ProjectInfo", ("m_text", "m_name")),
    ("Viewport", ("m_dbViewId",)),
    ("FamilySurrogate", ("m_categoryId", "m_elemId")),
    ("FamSymSurrogate", ("m_categoryId", "m_elemId")),
    ("GStyleElem", ("m_categoryId",)),
    ("ViewSheetSet", ("m_name", "m_orderedViewSheetList")),
])
def test_reduce_other_admin_fields(cls, keys, rng):
    values = {key: rng.getrandbits(24) for key in keys}
    record = {"id": rng.randrange(1, 1000), "fields": {**values, "tree": rng.randbytes(80)}}
    assert rv._reduce(cls, record) == {"id": record["id"], "fields": values}


def test_index_resolved_categories_match_scan_resolver(monkeypatch, rng):
    np = pytest.importorskip("numpy")
    from rvtballet import categories

    subcategory = rng.randrange(1, 1000)
    builtin = -rng.randrange(2, 1000)
    ids = np.array(rng.sample(range(1000, 2000), 3))
    raw = np.array([subcategory, builtin, -1])
    index = {
        "id": ids,
        "cat": raw,
        "cat_resolved": np.array([builtin, builtin, -(2 ** 62)]),
        "ownerview": np.full(3, -1),
        "family": np.full(3, -1),
        "tag": np.zeros(3, dtype=int),
        "has_header": np.full(3, True),
    }
    monkeypatch.delattr("rvtballet.elemindex", raising=False)
    monkeypatch.setitem(sys.modules, "rvtballet.elemindex",
                        types.SimpleNamespace(load=lambda path: index))
    parent = rv._reduce("CategoryElem", {"id": subcategory, "fields": {
        "m_pCategory": {"obj": {"m_parentCategoryId": builtin}},
    }})
    expected = categories.resolve(raw, index["tag"], ["Element"], ids,
                                  {(subcategory, "CategoryElem"): parent})
    result = rv.elements_from_index("synthetic")
    assert result["cat"].tolist() == [subcategory, builtin, -1]
    np.testing.assert_array_equal(result["cat_resolved"], expected)
