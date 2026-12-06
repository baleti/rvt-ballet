"""Seeded malformed-input checks through the fastinfo compatibility API."""

import io
import os
from pathlib import Path
import random
import signal
import sys
import time
from types import SimpleNamespace
import zipfile

import pytest

import rvtballet
from rvtballet import fastinfo as fi
from rvtballet import fastquery, rvtfile
from rvtballet.stable import FileChanged


class CallTimedOut(BaseException):
    """Escape helpers that intentionally catch Exception."""


@pytest.fixture(scope="module")
def write_guard():
    roots = []

    def audit(event, args):
        if not roots:
            return
        if event == "open":
            if not args[2] & (os.O_WRONLY | os.O_RDWR | os.O_CREAT |
                              os.O_TRUNC | os.O_APPEND):
                return
            paths = args[:1]
        elif event in {"os.rename", "os.link"}:
            paths = args[:2]
        elif event == "os.symlink":
            paths = args[1:2]
        elif event in {"os.mkdir", "os.remove", "os.rmdir", "os.chmod",
                       "os.chown", "os.truncate", "os.utime"}:
            paths = args[:1]
        else:
            return
        for path in paths:
            if isinstance(path, int) or not Path(os.fsdecode(path)).resolve().is_relative_to(roots[-1]):
                pytest.fail(f"attempted filesystem mutation outside tmp_path: {path!r}")

    sys.addaudithook(audit)
    return roots


@pytest.fixture
def call(tmp_path, monkeypatch, write_guard):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(rvtfile, "_paths", lambda: None)
    monkeypatch.setattr(rvtfile, "_tune", lambda: None)
    # Lazy imports should not try to write bytecode during a guarded call.
    monkeypatch.setattr(sys, "dont_write_bytecode", True)

    def timeout(signum, frame):
        raise CallTimedOut()

    def invoke(fn, *args, allowed=(), **kwargs):
        handler = signal.signal(signal.SIGALRM, timeout)
        write_guard.append(tmp_path.resolve())
        started = time.monotonic()
        signal.setitimer(signal.ITIMER_REAL, 2)
        try:
            return fn(*args, **kwargs)
        except allowed as exc:
            return exc
        except CallTimedOut:
            pytest.fail(f"{fn.__name__} exceeded its 2 s call budget")
        finally:
            signal.setitimer(signal.ITIMER_REAL, 0)
            signal.signal(signal.SIGALRM, handler)
            write_guard.pop()
            assert time.monotonic() - started < 2, fn.__name__

    return invoke


def malformed_values():
    rng = random.Random(51051)
    return [
        ("none", None), ("empty-text", ""), ("empty-bytes", b""),
        ("empty-list", []), ("mapping", {"bad": rng.randrange(1000)}),
        ("huge", 1 << 100), ("negative", -rng.randrange(1, 100)),
        ("nan", float("nan")), ("text", "garbage"),
        ("bytes", rng.randbytes(24)), ("long", "x" * 16384),
        ("unicode", "\u03bb\U0001f642"),
    ]


def trial(label, value, error=None, reason=None):
    marks = () if error is None else pytest.mark.xfail(
        strict=True, raises=error, reason=reason)
    return pytest.param(value, id=label, marks=marks)


def stream(value):
    return SimpleNamespace(openstream=lambda name: SimpleNamespace(read=lambda: value))


@pytest.fixture
def decoder(monkeypatch):
    monkeypatch.setitem(sys.modules, "rvtfmt", SimpleNamespace(
        inflate_stream=lambda raw: (None, raw, None)))


@pytest.mark.parametrize("fn", [fi.saves, fi.editors])
@pytest.mark.parametrize("value", [trial(k, v) for k, v in malformed_values()])
def test_history_wrong_receiver_and_decoder_output(call, decoder, fn, value):
    assert call(fn, value) == []
    assert call(fn, stream(value)) == []


@pytest.mark.parametrize("value", [
    trial(k, v, AttributeError, "basic_info assumes a container with openstream")
    for k, v in malformed_values()
])
def test_basic_info_wrong_receiver(call, value):
    call(fi.basic_info, value, allowed=(OSError, ValueError))


@pytest.mark.parametrize("value", [
    trial(k, v, None if isinstance(v, bytes) else
          TypeError if isinstance(v, str) else AttributeError,
          "basic_info assumes openstream().read() returned bytes")
    for k, v in malformed_values()
])
def test_basic_info_wrong_read_result(call, value):
    result = call(fi.basic_info, stream(value), allowed=(OSError, ValueError))
    assert isinstance(result, (dict, OSError, ValueError))


def project_stream():
    rng = random.Random(51052)
    payload = io.BytesIO()
    with zipfile.ZipFile(payload, "w") as archive:
        member = zipfile.ZipInfo("synthetic.xml")
        archive.writestr(member, f"<Author>Synthetic{rng.randrange(10000)}</Author>")
    return stream(payload.getvalue())


@pytest.mark.parametrize("value", [
    trial(k, v, TypeError if v is None or isinstance(v, (int, float, bytes)) else None,
          "project_information performs membership before checking names")
    for k, v in malformed_values()
])
def test_project_information_wrong_names_and_receiver(call, value):
    assert call(fi.project_information, project_stream(), value) == {}
    assert call(fi.project_information, value, ["ProjectInformation"]) == {}
    assert call(fi.project_information, stream(value), ["ProjectInformation"]) == {}


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason="a substring of a malformed stream name authorizes metadata")
def test_project_information_requires_exact_stream_name(call):
    assert call(fi.project_information, project_stream(), "XProjectInformationX") == {}


@pytest.mark.parametrize("fn", [fi._sc, fi._plausible])
@pytest.mark.parametrize("value", [
    trial(k, v, TypeError if v is None or isinstance(v, (list, dict)) else None,
          "signed-ID helper leaks int conversion TypeError")
    for k, v in malformed_values()
])
def test_signed_id_values(call, fn, value):
    # int() documents ValueError for invalid literals; NaN also raises ValueError.
    result = call(fn, value, 8, allowed=(ValueError,))
    if isinstance(value, int):
        signed = value - (1 << 64) if value >= 1 << 63 else value
        expected = signed if fn is fi._sc else -(1 << 31) <= signed < (1 << 31)
        assert result == expected
    else:
        assert isinstance(result, ValueError)


@pytest.mark.parametrize("fn", [fi._sc, fi._plausible])
@pytest.mark.parametrize("width", [
    trial(k, v, None if isinstance(v, int) else TypeError,
          "signed-ID helper applies arithmetic to a noninteger width")
    for k, v in malformed_values()
] + [pytest.param(0, id="zero")])
def test_signed_id_widths(call, fn, width):
    # Negative shifts raise ValueError, and an unrepresentable shift raises
    # OverflowError. The large width exceeds the shift-count representation.
    assert isinstance(call(fn, 1, width, allowed=(ValueError, OverflowError)),
                      (ValueError, OverflowError))


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason="_plausible accepts IDs outside the encoded width")
def test_plausible_rejects_id_beyond_encoded_width(call):
    oversized = (1 << 64) + random.Random(51055).randrange(1, 1000)
    result = call(fi._plausible, oversized, 8, allowed=(ValueError,))
    assert result is False or isinstance(result, ValueError)


@pytest.mark.parametrize("field", ["record", "class", "fields", "origin"])
@pytest.mark.parametrize("value", [trial(k, v) for k, v in malformed_values()])
def test_reduce_wrong_types(call, field, value, request):
    cls = "Level"
    record = {"id": 1, "fields": {}}
    container = isinstance(value, (str, bytes, list, dict))
    if field == "record":
        record = value
        error = KeyError if isinstance(value, dict) else TypeError
    elif field == "class":
        cls = value
        error = None if isinstance(value, str) else (
            TypeError if isinstance(value, bytes) else AttributeError)
    elif field == "fields":
        record["fields"] = value
        error = None if isinstance(value, dict) else (
            AttributeError if isinstance(value, (str, list)) else TypeError)
    else:
        record["fields"]["m_pSurface"] = {"m_origin": value}
        error = None if container else TypeError
    if error is not None:
        request.node.add_marker(pytest.mark.xfail(
            strict=True, raises=error, reason=f"_reduce assumes the {field} shape"))
    result = call(fi._reduce, cls, record, allowed=(ValueError,))
    if isinstance(result, dict):
        assert result["id"] == 1


@pytest.mark.parametrize("field,value", [
    ("origin", "123"), ("origin", b"123"), ("origin", {"x": 1}),
])
@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason="_reduce silently turns malformed fields into valid-looking data")
def test_reduce_rejects_malformed_record_data(call, field, value):
    fields = value if field == "fields" else {"m_pSurface": {"m_origin": value}}
    result = call(fi._reduce, "Level", {"id": 1, "fields": fields}, allowed=(ValueError,))
    assert isinstance(result, ValueError)


@pytest.fixture
def path_cases(tmp_path):
    rng = random.Random(51053)
    damaged = tmp_path / "synthetic_\u03bb.bin"
    damaged.write_bytes(rng.randbytes(2048))
    return {
        **dict(malformed_values()),
        "bytes": os.fsencode(damaged),
        "unicode": str(damaged),
        "raw-bytes": rng.randbytes(2048),
        "path": damaged,
        "nul": "bad\0path",
    }


PATH_IDS = [k for k, _ in malformed_values()] + ["raw-bytes", "path", "nul"]


@pytest.mark.parametrize("label", PATH_IDS)
def test_file_info_rejects_bad_paths(call, path_cases, label, request):
    pytest.importorskip("olefile")
    if label in {"none", "empty-text", "empty-bytes", "empty-list"}:
        error = AttributeError
    elif label in {"mapping", "nan", "huge"}:
        error = TypeError
    else:
        error = None
    if error:
        request.node.add_marker(pytest.mark.xfail(
            strict=True, raises=error, reason="file_info delegates unchecked paths to olefile"))
    result = call(fi.file_info, path_cases[label], allowed=(OSError, ValueError, OverflowError))
    assert isinstance(result, (OSError, ValueError, OverflowError))


@pytest.fixture
def scan_backend(monkeypatch):
    pytest.importorskip("olefile")
    # The real setup must reject these paths before using any decoder.
    for name in ("rvt_scan", "rvt_decode", "fmt_parser", "rvtfmt", "rvt_fast"):
        monkeypatch.setitem(sys.modules, name, SimpleNamespace())
    monkeypatch.setattr(rvtballet, "elemindex", SimpleNamespace(), raising=False)
    state = {}
    monkeypatch.setattr(fastquery, "_G", state)
    yield
    if state.get("fd") is not None:
        os.close(state["fd"])


@pytest.mark.parametrize("label", PATH_IDS)
def test_scan_rejects_bad_paths(call, scan_backend, path_cases, label, request):
    # A long bytes argument is a path to os.open, not an in-memory OLE file.
    if label in {"none", "empty-list", "mapping", "nan", "huge", "negative"}:
        request.node.add_marker(pytest.mark.xfail(
            strict=True, raises=TypeError, reason="scan setup passes unchecked paths to os.open"))
    result = call(fi.scan, path_cases[label], allowed=(OSError, ValueError, FileChanged))
    assert isinstance(result, (OSError, ValueError, FileChanged))


@pytest.mark.parametrize("value", [trial(k, v) for k, v in malformed_values()])
def test_scan_optional_arguments(call, monkeypatch, value):
    seen = []
    monkeypatch.setattr(fastquery, "scan", lambda *a, **kw: seen.append((a, kw)) or {})
    # NOTE: The shim forwards log and want_elements and drops progress and **_.
    assert call(fi.scan, "synthetic.bin", log=value, want_elements=value,
                progress=value, workers=value) == {}
    assert seen == [(("synthetic.bin",), {"log": value, "want_elements": value})]


@pytest.mark.parametrize("label", PATH_IDS)
def test_elements_from_index_missing(call, monkeypatch, path_cases, label):
    seen = []

    def missing(path):
        seen.append(("load", path))
        raise FileNotFoundError("synthetic index cache miss")

    def build(path):
        seen.append(("build", path))
        raise ValueError("synthetic invalid source")

    monkeypatch.setattr(rvtballet, "elemindex", SimpleNamespace(load=missing, build=build),
                        raising=False)
    value = path_cases[label]
    assert call(fi.elements_from_index, value) is None
    source = "synthetic.bin"
    result = call(fi.elements_from_index, source, build=value, allowed=(ValueError,))
    assert seen[:2] == [("load", value), ("load", source)]
    if value:
        assert isinstance(result, ValueError)
        assert seen[2:] == [("build", source)]
    else:
        assert result is None
        assert len(seen) == 2


@pytest.mark.parametrize("value", [
    trial(k, v, KeyError if isinstance(v, dict) else TypeError,
          "elements_from_index trusts the returned index shape")
    for k, v in malformed_values()
])
def test_elements_from_index_malformed_cache(call, monkeypatch, value):
    monkeypatch.setattr(rvtballet, "elemindex", SimpleNamespace(load=lambda path: value),
                        raising=False)
    result = call(fi.elements_from_index, "synthetic.bin", allowed=(ValueError,))
    assert result is None or isinstance(result, ValueError)


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason="elements_from_index returns mismatched per-element arrays")
def test_elements_from_index_rejects_misaligned_arrays(call, monkeypatch):
    number = random.Random(51054).randrange(1, 1000)
    data = {"id": [number], "cat": [], "ownerview": [0], "family": [0],
            "tag": [0], "has_header": [False]}
    monkeypatch.setattr(rvtballet, "elemindex", SimpleNamespace(load=lambda path: data),
                        raising=False)
    result = call(fi.elements_from_index, "synthetic.bin", allowed=(ValueError,))
    assert result is None or isinstance(result, ValueError)
