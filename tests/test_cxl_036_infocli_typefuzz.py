"""Seeded type and value checks for the info and diff front end."""

import builtins
import importlib
import io
import json
import os
from pathlib import Path
import random
import signal
import sys
from types import ModuleType, SimpleNamespace

import pytest


@pytest.fixture
def info(monkeypatch, tmp_path):
    import rvtballet

    def unexpected_child(*args, **kwargs):
        pytest.fail("synthetic tests must not launch a model reader")

    for name, attrs in (
        ("reader", {"CACHE_DIR": str(tmp_path / "cache")}),
        ("plat", {"proc": SimpleNamespace(popen_capped=unexpected_child)}),
    ):
        module = ModuleType("rvtballet." + name)
        vars(module).update(attrs)
        monkeypatch.setitem(sys.modules, module.__name__, module)
        monkeypatch.setattr(rvtballet, name, module, raising=False)

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys, "dont_write_bytecode", True)
    for key in ("RVT_INFO_TRACE", "RVT_ALLREC_MB", "RVT_Q_TASK_MB",
                "RVT_Q_OVERLAP_KB"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("RVT_CAPPED", "1")
    monkeypatch.setenv("RVTBALLET_NO_STABLE", "1")
    module = importlib.import_module("rvtballet.infocli")
    monkeypatch.setattr(module, "reader", rvtballet.reader)
    monkeypatch.setattr(module, "plat", rvtballet.plat)
    return module


class CallBoundaryViolation(BaseException):
    """Avoid conversion to a regular CLI error status."""


@pytest.fixture
def call(monkeypatch, tmp_path):
    """Limit each invocation and intercept the module's filesystem mutations."""
    if not hasattr(signal, "setitimer"):
        pytest.skip("requires POSIX interval timers")
    root = tmp_path.resolve()

    def check(path, dir_fd=None):
        if dir_fd is not None or isinstance(path, int):
            raise CallBoundaryViolation("unexpected write through a descriptor")
        resolved = Path(os.fsdecode(path)).resolve()
        if not resolved.is_relative_to(root):
            raise CallBoundaryViolation(f"write outside tmp_path: {resolved}")

    def checked_open(original):
        def wrapped(path, mode="r", *args, **kwargs):
            if any(flag in mode for flag in "wax+"):
                check(path)
            return original(path, mode, *args, **kwargs)
        return wrapped

    def checked_os_open(path, flags, *args, **kwargs):
        if flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND):
            check(path, kwargs.get("dir_fd"))
        return original_os_open(path, flags, *args, **kwargs)

    def checked_mkdir(path, *args, **kwargs):
        check(path, kwargs.get("dir_fd"))
        return original_mkdir(path, *args, **kwargs)

    def checked_replace(src, dst, **kwargs):
        check(src, kwargs.get("src_dir_fd"))
        check(dst, kwargs.get("dst_dir_fd"))
        return original_replace(src, dst, **kwargs)

    def expired(signum, frame):
        raise CallBoundaryViolation("infocli call exceeded 2 seconds")

    original_os_open = os.open
    original_mkdir = os.mkdir
    original_replace = os.replace

    def invoke(fn, *args):
        with monkeypatch.context() as scoped:
            scoped.setattr(builtins, "open", checked_open(builtins.open))
            scoped.setattr(io, "open", checked_open(io.open))
            scoped.setattr(os, "open", checked_os_open)
            scoped.setattr(os, "mkdir", checked_mkdir)
            scoped.setattr(os, "replace", checked_replace)
            old_handler = signal.signal(signal.SIGALRM, expired)
            old_timer = signal.setitimer(signal.ITIMER_REAL, 2)
            try:
                return fn(*args)
            finally:
                signal.setitimer(signal.ITIMER_REAL, 0)
                signal.signal(signal.SIGALRM, old_handler)
                signal.setitimer(signal.ITIMER_REAL, *old_timer)

    return invoke


def known_bug(value, reason, raises):
    return pytest.param(value, marks=pytest.mark.xfail(
        strict=True, reason=reason, raises=raises))


def samples():
    rng = random.Random(36036)
    text = "".join(rng.choices("abc09_\u03bb\u96ea", k=16384))
    return {
        "none": None,
        "empty-text": "",
        "empty-bytes": rng.randbytes(0),
        "empty-list": [],
        "empty-dict": {},
        "negative": -rng.randrange(10, 100),
        "huge": 1 << 2048,
        "nan": float("nan"),
        "text": text[:12],
        "bytes": text[:12].encode(),
        "random-bytes": rng.randbytes(19),
        "long-unicode": text,
    }


VALUES = samples()


@pytest.fixture
def source(tmp_path):
    # Intentionally opaque synthetic bytes. No Revit decoder sees this file.
    path = tmp_path / "cache_\u03bb.synthetic"
    path.write_bytes(random.Random(36037).randbytes(173))
    return path


@pytest.mark.parametrize("key", [
    "empty-text", "empty-bytes", "negative", "text", "bytes",
    "random-bytes", "long-unicode",
    known_bug("none", "cache_file leaks a stat TypeError", TypeError),
    known_bug("empty-list", "cache_file leaks a stat TypeError", TypeError),
    known_bug("empty-dict", "cache_file leaks a stat TypeError", TypeError),
    known_bug("nan", "cache_file leaks a stat TypeError", TypeError),
    known_bug("huge", "cache_file leaks a stat OverflowError", OverflowError),
])
def test_cache_file_rejects_bad_path(info, call, key):
    # stat legitimately raises OSError for missing and overlong filenames.
    with pytest.raises((OSError, ValueError)):
        call(info.cache_file, VALUES[key])


@pytest.mark.parametrize("as_bytes", [
    False,
    known_bug(True, "cache_file hashes bytes repr instead of the same path",
              AssertionError),
], ids=["str", "bytes"])
def test_cache_file_str_bytes_and_path_agree(info, call, source, as_bytes):
    expected = call(info.cache_file, source)
    assert Path(expected).parent == source.parent / "cache"
    alias = os.fsencode(source) if as_bytes else str(source)
    assert call(info.cache_file, alias) == expected
    assert not Path(expected).exists()


@pytest.mark.parametrize("key", [
    "empty-text", "empty-list", "empty-dict", "text", "long-unicode",
    known_bug("none", "main calls len(None) while reporting an error", TypeError),
    known_bug("negative", "main calls len(int) while reporting an error", TypeError),
    known_bug("huge", "main calls len(int) while reporting an error", TypeError),
    known_bug("nan", "main calls len(float) while reporting an error", TypeError),
    "empty-bytes",
    *[known_bug(key, "main passes an integer byte to basename", TypeError)
      for key in ("bytes", "random-bytes")],
])
def test_main_malformed_argv(info, call, key):
    try:
        result = call(info.main, VALUES[key])
    except SystemExit as exc:
        # argparse uses SystemExit(2) for invocation errors.
        assert exc.code == 2
    else:
        assert result in (1, 2)


@pytest.mark.parametrize("key", [
    "empty-text", "empty-bytes", "text", "bytes", "random-bytes", "long-unicode",
    *[known_bug(key, "main cannot render a non-path second argument", TypeError)
      for key in ("none", "empty-list", "empty-dict", "negative", "huge", "nan")],
])
def test_main_malformed_file_token(info, call, capsys, key):
    try:
        result = call(info.main, ["info", VALUES[key]])
    except SystemExit as exc:
        assert exc.code == 2
    else:
        # NOTE: CLI input rejection may return 2 before main formats an error.
        assert result in (1, 2)
    assert "Traceback" not in capsys.readouterr().err


@pytest.mark.parametrize("key", [
    "none", "negative", "nan",
    known_bug("huge", "_fmt_ft overflows converting a large integer", OverflowError),
    *[known_bug(key, "_fmt_ft leaks TypeError from arithmetic",
               TypeError) for key in VALUES if key not in
      ("none", "negative", "huge", "nan")],
])
def test_fmt_ft_seeded_scalars(info, call, key):
    value = VALUES[key]
    try:
        rendered = call(info._fmt_ft, value)
    except ValueError:
        assert key not in ("none", "negative", "nan")
        return
    if key not in ("none", "negative", "nan"):
        assert isinstance(rendered, str)
        return
    expected = "" if value is None else f"{value:.3f} ft ({value * .3048:.3f} m)"
    assert rendered == expected


@pytest.mark.parametrize("key", list(VALUES))
def test_walk_seeded_leaves(info, call, key):
    value = VALUES[key]
    out = {}
    assert call(info._walk, {"\u96ea": [value]}, "", out) is None
    expected = {} if isinstance(value, (dict, list)) else {
        ".\u96ea[0]": repr(value)[:12000],
    }
    assert out == expected


@pytest.mark.parametrize("key", [
    "negative", "huge",
    known_bug("nan", "_walk silently ignores a NaN leaf limit", AssertionError),
    *[known_bug(key, "_walk leaks TypeError comparing a malformed limit",
               TypeError) for key in VALUES if key not in ("negative", "huge", "nan")],
])
def test_walk_malformed_limit(info, call, key):
    out = {}
    try:
        call(info._walk, [1, 2, 3], "", out, VALUES[key])
    except ValueError:
        return
    assert len(out) == (3 if key == "huge" else 0)


@pytest.mark.parametrize("key", [
    *[key for key in VALUES if key != "huge"],
    known_bug("huge", "_same leaks OverflowError converting a large integer",
              OverflowError),
])
def test_same_seeded_values(info, call, key):
    value = VALUES[key]
    assert call(info._same, value, value) is (key != "nan")


@pytest.mark.parametrize("key", [
    "empty-list",
    *[known_bug(key, "_ops treats a non-list as zero requested edits", AssertionError)
      for key in ("empty-text", "empty-bytes", "empty-dict")],
    *[known_bug(key, "_ops leaks TypeError on malformed operation entries",
               TypeError) for key in VALUES if not key.startswith("empty-")],
])
def test_ops_malformed_outer_value(info, call, key):
    try:
        report = call(info._ops, {"differing": {}}, VALUES[key])
    except (ValueError, KeyError):
        # int conversion and required mapping keys are explicit in _ops.
        return
    assert key == "empty-list", f"accepted non-list operations: {report!r}"
    assert report == dict(requested=0, matched=0, unmatched_changes=[], missing_ops=[])


@pytest.mark.parametrize("key", [
    "empty-text", "empty-bytes", "nan", "text", "random-bytes", "long-unicode",
    "bytes", "negative", "huge",
    *[known_bug(key, "_ops leaks TypeError converting a malformed id",
               TypeError) for key in ("none", "empty-list", "empty-dict")],
])
def test_ops_seeded_id_conversion(info, call, key):
    value = VALUES[key]
    try:
        report = call(info._ops, {"differing": {}}, [{"id": value, "path": ".x", "new": 5}])
    except ValueError:
        assert key not in ("negative", "huge")
    else:
        assert key in ("negative", "huge")
        assert report["missing_ops"] == [{"id": value, "path": ".x"}]


@pytest.mark.parametrize("defect", [
    known_bug("duplicate", "_ops silently drops conflicting requests", AssertionError),
    known_bug("type-confusion", "_ops validates text in place of a null",
              AssertionError),
    known_bug("fractional-id", "_ops validates an edit against a truncated id",
              AssertionError),
])
def test_ops_does_not_validate_malformed_request(info, call, defect):
    old, new = "before", None
    op = {"id": 7, "path": ".x", "new": new, "old": old}
    requests = [op]
    if defect == "duplicate":
        requests.insert(0, dict(op, new="conflicts"))
    elif defect == "type-confusion":
        op["new"] = "None"
    else:
        op["id"] = 7.75
    records = {"differing": {"7": {"fields_changed": 1, "changed": {".x": [old, new]}}}}
    try:
        report = call(info._ops, records, requests)
    except ValueError:
        return
    assert report["unmatched_changes"] or report["missing_ops"]


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason="_walk silently overwrites colliding leaf paths")
def test_walk_does_not_drop_colliding_fields(info, call):
    out = {}
    try:
        call(info._walk, {"a.b": 1, "a": {"b": 2}}, "", out)
    except ValueError:
        return
    assert sorted(out.values()) == ["1", "2"]


@pytest.mark.parametrize("key", [
    "unparseable",
    *[known_bug(key, "_scan_cached returns a malformed cached result as success",
                AssertionError)
      for key in ("none", "empty-list", "empty-dict", "negative", "nan", "long-unicode")],
])
def test_scan_cached_rebuilds_damaged_json(info, call, source, monkeypatch, key):
    np = pytest.importorskip("numpy")
    from rvtballet import fastquery

    cache = Path(call(info.cache_file, source))
    cache.parent.mkdir()
    rng = random.Random(36038)
    if key == "unparseable":
        cache.write_bytes(rng.randbytes(37))
    else:
        cache.write_text(json.dumps(VALUES[key]), encoding="ascii")
    ids = [rng.randrange(1, 1000)]
    summary = {"counts": {"Walls": 1}, "levels": [], "views": [], "sheets": []}
    monkeypatch.setattr(fastquery, "scan", lambda *a, **kw: {
        **summary, "arrays": {"id": np.array(ids)},
    })

    assert call(info._scan_cached, source) == summary
    assert json.loads(cache.read_text(encoding="ascii")) == summary
    with call(info._elements, source) as arrays:
        assert call(arrays.__getitem__, "id").tolist() == ids
    assert sorted(p.suffix for p in cache.parent.iterdir()) == [".json", ".npz"]


def test_ops_seeded_matching_and_mismatching_values(info, call):
    rng = random.Random(36039)
    for _ in range(16):
        eid = rng.randrange(1, 1 << 30)
        path = ".caf\u00e9[%d]" % rng.randrange(16)
        old = rng.randrange(-1000, 1000)
        new = old + rng.randrange(1, 10)
        records = {"differing": {str(eid): {
            "fields_changed": 1, "changed": {path: [old, new]},
        }}}
        request = {"id": str(eid), "path": path, "old": old, "new": str(new)}
        report = call(info._ops, records, [request])
        assert report == dict(requested=1, matched=1, unmatched_changes=[], missing_ops=[])

        report = call(info._ops, records, [dict(request, new=str(new + 1))])
        # NOTE: matched counts requested paths seen, even when the value differs.
        assert report["matched"] == 1
        assert not report["missing_ops"]
        assert len(report["unmatched_changes"]) == 1
        mismatch = report["unmatched_changes"][0]
        assert (mismatch["id"], mismatch["path"], mismatch["new"]) == (eid, path, new)
