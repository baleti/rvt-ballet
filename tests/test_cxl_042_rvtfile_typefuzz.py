"""Seeded argument and value tests for rvtfile's public API and pure helpers."""

import io
import os
import random
import signal
import sys
from types import SimpleNamespace
import zipfile

import pytest

import rvtballet
from rvtballet import rvtfile as rv


class CallTimedOut(BaseException):
    pass


class UnexpectedException(AssertionError):
    pass


class WriteAttempt(BaseException):
    pass


@pytest.fixture(scope="module")
def write_guard():
    # Audit hooks cannot be removed. This hook is inactive between guarded calls.
    active = False
    write_flags = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND
    mutations = {
        "os.remove", "os.rename", "os.rmdir", "os.mkdir", "os.truncate",
        "os.chmod", "os.chown", "os.utime", "os.link", "os.symlink",
    }

    def audit(event, args):
        if active and (event in mutations or
                       (event == "open" and args[2] & write_flags)):
            # The backend doubles are in memory, so every call is read-only.
            raise WriteAttempt(f"unexpected filesystem write: {event}")

    def set_active(value):
        nonlocal active
        active = value

    sys.addaudithook(audit)
    return set_active


@pytest.fixture
def call(write_guard):
    def expired(signum, frame):
        raise CallTimedOut("rvtfile call exceeded two seconds")

    def run(function, *args, allowed=()):
        old_handler = signal.signal(signal.SIGALRM, expired)
        old_timer = signal.setitimer(signal.ITIMER_REAL, 2)
        write_guard(True)
        try:
            return function(*args)
        except allowed:
            return None
        except (AttributeError, KeyError, TypeError) as exc:
            raise UnexpectedException(f"{function.__name__}: {exc!r}") from exc
        finally:
            write_guard(False)
            signal.setitimer(signal.ITIMER_REAL, 0)
            signal.signal(signal.SIGALRM, old_handler)
            signal.setitimer(signal.ITIMER_REAL, *old_timer)

    return run


def defect(*values, reason, raises=UnexpectedException, id=None):
    return pytest.param(*values, id=id, marks=pytest.mark.xfail(
        strict=True, reason=reason, raises=raises))


def corpus():
    rng = random.Random(42042)
    return {
        "none": None,
        "empty-text": "",
        "empty-bytes": rng.randbytes(0),
        "empty-list": [],
        "empty-map": {},
        "negative": -rng.randrange(2, 100),
        "huge": 1 << 1000,
        "nan": float("nan"),
        "infinity": float("inf"),
        "unicode": "".join(rng.choices("\u2603\u6c34\U0001f680", k=9)),
        "long-text": "".join(rng.choices("az09", k=8192)),
        "random-bytes": rng.randbytes(23),
        "long-bytes": rng.randbytes(8192),
    }


VALUES = corpus()
TEXT = {"empty-text", "unicode", "long-text"}
BYTES = {"empty-bytes", "random-bytes", "long-bytes"}


class Stream:
    def __init__(self, payload):
        self.payload = payload

    def openstream(self, name):
        return self

    def read(self):
        return self.payload


@pytest.mark.parametrize("value", [
    defect(value, id=name, reason="basic_info leaks a stream protocol error")
    for name, value in VALUES.items()
])
def test_basic_info_bad_container(call, value):
    call(rv.basic_info, value, allowed=(OSError, ValueError))


@pytest.mark.parametrize("payload", [
    pytest.param(value, id=name) if name in {"random-bytes", "long-bytes"} else
    defect(value, id=name, reason="basic_info leaks an invalid read result")
    for name, value in VALUES.items() if name != "empty-bytes"
])
def test_basic_info_read_result(call, payload):
    result = call(rv.basic_info, Stream(payload), allowed=(OSError, ValueError))
    if result is not None:
        assert all(isinstance(k, str) and isinstance(v, str)
                   for k, v in result.items())


@pytest.mark.parametrize("names", [
    pytest.param(value, id=name) if name in TEXT | {"empty-list", "empty-map"} else
    defect(value, id=name, reason="membership guard leaks TypeError")
    for name, value in VALUES.items()
])
def test_project_information_names(call, names):
    assert call(rv.project_information, None, names) == {}


@pytest.mark.parametrize("value", list(VALUES.values()), ids=list(VALUES))
def test_optional_stream_readers(call, monkeypatch, value):
    monkeypatch.setitem(sys.modules, "rvtfmt", SimpleNamespace(
        inflate_stream=lambda raw: (None, raw, None)))
    for container in (value, Stream(value)):
        assert call(rv.project_information, container, ["ProjectInformation"]) == {}
        assert call(rv.saves, container) == []
        assert call(rv.editors, container) == []


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason="scalar names can validate through substring membership")
def test_project_information_rejects_substring_match(call):
    rng = random.Random(42043)
    author = "".join(rng.choices("abcdef", k=8))
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("info.xml", f"<Author>{author}</Author>")
    assert call(rv.project_information, Stream(buffer.getvalue()),
                "OtherProjectInformationSuffix", allowed=(ValueError,)) in (None, {})


@pytest.mark.parametrize("function", [rv._sc, rv._plausible])
@pytest.mark.parametrize("value", [
    defect(value, id=name, reason="int conversion leaks TypeError")
    if name in {"none", "empty-list", "empty-map"} else pytest.param(value, id=name)
    for name, value in VALUES.items()
])
def test_signed_value_types(call, function, value):
    result = call(function, value, 8, allowed=(ValueError, OverflowError))
    if result is not None:
        assert type(result) is (bool if function is rv._plausible else int)


@pytest.mark.parametrize("function", [rv._sc, rv._plausible])
@pytest.mark.parametrize("width", [
    pytest.param(value, id=name) if name in {"negative", "huge"} else
    defect(value, id=name, reason="invalid width leaks TypeError")
    for name, value in VALUES.items()
])
def test_signed_width_types(call, function, width):
    call(function, 1, width, allowed=(ValueError, OverflowError))


@pytest.mark.parametrize("value", ["\uff11\uff12", random.Random(42044).choice([1.25, 2.5])])
def test_signed_conversion_coercion(call, value):
    # NOTE: int() accepts Unicode decimal text and truncates fractional values.
    assert call(rv._sc, value, 8) == int(value)


def test_seeded_signed_values(call):
    rng = random.Random(42046)
    for _ in range(12):
        signed = rng.choice([rng.randrange(-1000, 1000),
                             rng.randrange(-(1 << 63), 1 << 63)])
        unsigned = signed % (1 << 64)
        text = str(unsigned)
        for value in (unsigned, text, text.encode("ascii")):
            assert call(rv._sc, value, 8) == signed
            assert call(rv._plausible, value, 8) is (-(1 << 31) <= signed < (1 << 31))


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason="fractional ID is truncated and passes validation")
def test_plausible_rejects_fractional_id(call):
    assert call(rv._plausible, 1.5, 8, allowed=(ValueError,)) in (False, None)


@pytest.mark.parametrize("cls", [
    pytest.param(value, id=name) if name in TEXT else
    defect(value, id=name, reason="invalid class leaks AttributeError or TypeError")
    for name, value in VALUES.items()
])
def test_reduce_class_types(call, cls):
    result = call(rv._reduce, cls, {"id": 7, "fields": {}}, allowed=(ValueError,))
    if result is not None:
        assert result == {"id": 7, "fields": {}}


@pytest.mark.parametrize("record", [
    defect(value, id=name, reason="invalid record leaks TypeError")
    if name != "empty-map" else pytest.param(value, id=name)
    for name, value in VALUES.items()
])
def test_reduce_record_types(call, record):
    # The required mapping keys are accessed directly in _reduce.
    assert call(rv._reduce, "Level", record, allowed=(KeyError, ValueError)) is None


@pytest.mark.parametrize("fields", [
    defect(None, id="none", reason="membership test on None leaks TypeError"),
    defect([], id="list", reason="Level field extraction leaks AttributeError"),
    defect({"m_text"}, id="set", reason="set indexing leaks TypeError"),
])
def test_reduce_nested_fields_types(call, fields):
    call(rv._reduce, "Level", {"id": 7, "fields": fields}, allowed=(ValueError,))


@pytest.mark.parametrize("origin", [
    defect(None, id="none", reason="list(None) leaks TypeError"),
    defect(-42, id="integer", reason="list(int) leaks TypeError"),
    defect("\u2603", id="text", reason="text is silently returned as coordinates",
           raises=AssertionError),
    defect(random.Random(42045).randbytes(3), id="bytes",
           reason="bytes are silently returned as coordinates", raises=AssertionError),
])
def test_reduce_malformed_origin(call, origin):
    record = {"id": 7, "fields": {"m_pSurface": {"m_origin": origin}}}
    result = call(rv._reduce, "Level", record, allowed=(ValueError,))
    assert result is None or "m_pSurface" not in result["fields"]


@pytest.mark.parametrize("case", [
    defect(name, id=name, reason="invalid path leaks TypeError or AttributeError")
    if name in {"none", "empty-text", "empty-bytes", "empty-list", "empty-map",
                "huge", "nan", "infinity"} else pytest.param(name, id=name)
    for name in VALUES
])
def test_file_info_bad_paths(call, monkeypatch, tmp_path, case):
    pytest.importorskip("olefile")
    monkeypatch.setattr(rv, "_paths", lambda: None)
    value = VALUES[case]
    # Keep relative name inputs in the synthetic directory. Long bytes are
    # passed to olefile as in-memory content.
    monkeypatch.chdir(tmp_path)
    if case == "random-bytes":
        value = os.fsencode(tmp_path) + b"/" + value.hex().encode("ascii")
    assert call(rv.file_info, value, allowed=(OSError, ValueError)) is None


@pytest.fixture
def index_backend(monkeypatch):
    calls = []
    data = {"id": [7], "cat": [-1], "ownerview": [0], "family": [0],
            "tag": [1], "has_header": [True]}

    def load(path):
        calls.append(("load", path))
        raise FileNotFoundError

    def build(path):
        calls.append(("build", path))
        return data

    backend = SimpleNamespace(load=load, build=build)
    monkeypatch.setattr(rvtballet, "elemindex", backend, raising=False)
    return backend, calls, data


@pytest.mark.parametrize("path", list(VALUES.values()), ids=list(VALUES))
def test_index_load_only(call, index_backend, path):
    _, calls, _ = index_backend
    # The stub reports a miss for any path without touching the filesystem.
    assert call(rv.elements_from_index, path) is None
    assert calls == [("load", path)]


@pytest.mark.parametrize("build", [
    pytest.param(value, id=name) if not value else
    defect(value, id=name, reason="non-boolean truthy flag reaches the build backend",
           raises=AssertionError)
    for name, value in VALUES.items()
])
def test_index_requires_explicit_build_opt_in(call, index_backend, tmp_path, build):
    _, calls, _ = index_backend
    path = tmp_path / "missing"
    call(rv.elements_from_index, path, build, allowed=(ValueError,))
    assert ("build", path) not in calls


def test_index_legacy_payload(call, index_backend, tmp_path):
    _, calls, _ = index_backend
    path = tmp_path / "synthetic"
    # NOTE: legacy indexes return a cat_resolved key whose value is None.
    assert call(rv.elements_from_index, path, True) == {
        "id": [7], "cat": [-1], "cat_resolved": None, "owner_view": [0],
        "family": [0], "class_tag": [1], "has_header": [True],
    }
    assert calls == [("load", path), ("build", path)]


@pytest.mark.parametrize("damage", [
    defect("missing", id="missing", reason="missing column leaks KeyError"),
    defect("wrong-length", id="wrong-length",
           reason="mismatched columns are returned as valid index data",
           raises=AssertionError),
])
def test_index_rejects_malformed_columns(call, index_backend, tmp_path, damage):
    backend, _, data = index_backend
    backend.load = lambda path: data
    if damage == "missing":
        del data["tag"]
    else:
        data["cat"] = []
    assert call(rv.elements_from_index, tmp_path / "synthetic",
                allowed=(OSError, ValueError)) is None
