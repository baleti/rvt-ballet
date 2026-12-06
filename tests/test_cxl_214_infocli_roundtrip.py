"""Seeded properties at the info CLI's synthetic data boundaries."""

import importlib.util
import json
import random
import sys
from decimal import Decimal
from io import StringIO
from pathlib import Path
from types import ModuleType, SimpleNamespace

import pytest

from rvtballet import fastquery, rvtfile


SEED = 214
CASES = range(300)
SIZES = (0, 1, 2, 19, 20, 21, 39, 40, 41, 59, 60, 61, 63, 64, 65, 127)


def case_size(case, rng):
    return SIZES[case] if case < len(SIZES) else rng.randrange(128)


@pytest.fixture
def info(monkeypatch):
    import rvtballet

    # Keep the module instance private because the source checkout omits these
    # infrastructure modules. The functions under test never call the cap.
    for name in ("plat", "reader"):
        if not hasattr(rvtballet, name):
            monkeypatch.setattr(rvtballet, name, ModuleType(name), raising=False)
    monkeypatch.delenv("RVT_ALLREC_MB", raising=False)
    source = Path(rvtballet.__file__).with_name("infocli.py")
    spec = importlib.util.spec_from_file_location("rvtballet.infocli", source)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def extractor(monkeypatch):
    files = {}

    def extract(path, *, only_ids=None, want_all):
        assert want_all
        return {"recs": {key: value for key, value in files[path].items()
                         if only_ids is None or key[0] in only_ids}}

    monkeypatch.setattr(rvtfile, "_tune", lambda: None)
    monkeypatch.setattr(rvtfile, "_paths", lambda: None)
    monkeypatch.setitem(sys.modules, "rvt_fast", SimpleNamespace(extract=extract))
    return files


@pytest.mark.parametrize("case", CASES)
def test_feet_display_roundtrip(info, case):
    rng = random.Random(SEED + case)
    # Use the formatter's resolution for the reversible leg, then check the
    # independently rounded metric display on the same input.
    mills = (0, -1, 1, -10**12, 10**12)
    feet = (mills[case] if case < len(mills)
            else rng.randrange(-10**12, 10**12)) / 1000
    display = info._fmt_ft(feet)
    ft_text, metric_text = display.removesuffix(" m)").split(" ft (")
    exact_m = Decimal(ft_text) * Decimal("0.3048")
    assert abs(Decimal(metric_text) - exact_m) <= Decimal("0.0005")
    assert float(ft_text) == feet
    assert info._fmt_ft(float(ft_text)) == display
    assert info._fmt_ft(None) == ""


@pytest.mark.parametrize("case", CASES)
def test_cache_save_load_refresh(info, monkeypatch, tmp_path, case):
    np = pytest.importorskip("numpy")
    rng = random.Random(SEED + case)
    size = case_size(case, rng)
    path = str(tmp_path / "virtual-model")
    alias = str(tmp_path) + "/./virtual-model"
    cache = tmp_path / "cache"
    real_stat = info.os.stat
    monkeypatch.setattr(info.os, "stat", lambda p, *a, **kw:
                        SimpleNamespace(st_size=size, st_mtime=123)
                        if p in (path, alias) else real_stat(p, *a, **kw))
    monkeypatch.setattr(info, "reader", SimpleNamespace(CACHE_DIR=str(cache)))
    arrays = {
        "id": np.array(rng.sample(range(1, 10000), size), dtype=np.int64),
        "bbox": np.full((size, 6), np.nan, dtype=np.float32),
        "opaque": np.frombuffer(rng.randbytes(size), dtype=np.uint8),
    }
    metadata = {"counts": {"Wall": size}, "names": ["name\n\u03bb", ""]}
    calls = []

    def scan(p, *, log, want_elements):
        assert p == path and want_elements
        calls.append(p)
        return dict(metadata, arrays=arrays)

    monkeypatch.setattr(fastquery, "scan", scan)
    assert info.cache_file(path) == info.cache_file(alias)
    assert info._scan_cached(path) == metadata
    assert info._scan_cached(path) == metadata
    assert calls == [path]
    for name in ("initial", "refreshed"):
        if name == "refreshed":
            metadata["counts"] = {"Wall": size + 1}
            arrays["opaque"] = np.frombuffer(rng.randbytes(size), dtype=np.uint8)
            assert info._scan_cached(path, refresh=True) == metadata
            assert info._scan_cached(path) == metadata
        with info._elements(path) as loaded:
            assert set(loaded.files) == set(arrays)
            for key, expected in arrays.items():
                assert loaded[key].dtype == expected.dtype
                np.testing.assert_array_equal(loaded[key], expected)
    assert calls == [path, path]


@pytest.mark.parametrize("case", CASES)
def test_record_comparison_reversal_and_ops_json(info, extractor, case):
    rng = random.Random(SEED + case)
    size = case_size(case, rng)
    eid = rng.randrange(1, 2**40)
    old_values = [rng.randrange(-10000, 0) for _ in range(size)]
    new_values = ["item_%d_\u03bb\n" % rng.randrange(10000) for _ in range(size)]
    old = {"f%d" % i: [value] for i, value in enumerate(old_values)}
    new = {"f%d" % i: [value] for i, value in enumerate(new_values)}
    extractor.update(a={(eid, "Wall"): {"fields": old}},
                     b={(eid, "Wall"): {"fields": new}})
    paths = [".f%d[0]" % i for i in range(size)]
    ops = [dict(id=eid, path=path, old=a, new=b)
           for path, a, b in zip(paths, old_values, new_values)]
    expected = {op["path"]: [repr(op["old"]), repr(op["new"])] for op in ops}
    full = info._allrec("a", "b")
    reverse = info._allrec("b", "a")
    assert full["records"] == reverse["records"] == 1
    assert full["only_a"] == full["only_b"] == 0
    assert full["differing"] == ({str(eid): {
        "class": "Wall", "fields_changed": size,
        "changed": dict(sorted(expected.items())[:20]),
    }} if size else {})

    def reversed_values(changes):
        return {path: values[::-1] for path, values in changes.items()}

    if size:
        assert reverse["differing"][str(eid)]["changed"] == reversed_values(
            full["differing"][str(eid)]["changed"])
    # NOTE: _deep returns fields_changed for records present on both sides.
    # Missing records use present flags instead of the documented only_a/only_b.
    deep = info._deep("a", "b", [eid, -1])
    assert deep[str(-1)] == {"present": [False, False]}
    assert deep[str(eid)] == {
        "class": "Wall", "fields_changed": size,
        "changed": dict(sorted(expected.items())[:40]),
    }
    assert info._deep("b", "a", [eid])[str(eid)]["changed"] == reversed_values(
        deep[str(eid)]["changed"])

    # The documented --ops contract is set equality, independent of order.
    # Use the same JSON/repr boundaries as the CLI, including escaped text.
    rng.shuffle(ops)
    decoded = json.loads(json.dumps(ops))
    assert decoded == ops
    result = info._ops(full, decoded)
    assert result["requested"] == size
    assert result["matched"] == min(20, size)
    assert {op["path"] for op in result["missing_ops"]} == (
        set(paths) - set(sorted(paths)[:20]))
    assert [op["path"] for op in result["unmatched_changes"]] == (
        ["<truncated>"] if size > 20 else [])
    reversed_ops = [dict(op, old=op["new"], new=op["old"]) for op in decoded]
    assert info._ops(reverse, reversed_ops) == result


@pytest.mark.parametrize("case", CASES)
def test_flattening_limits(info, case):
    rng = random.Random(SEED + case)
    size = case_size(case, rng)
    seq = [rng.randrange(10000) for _ in range(size)]
    tree = {"values": seq if case % 2 else tuple(seq)}
    limit = (0, 1, 59, 60, 61)[case % 5]
    out = {}
    info._walk(tree, "", out, limit)
    expected = ({".values[%d]" % i: repr(v) for i, v in enumerate(seq[:limit])}
                if size <= 64 else
                ({".values": repr(tree["values"])} if limit else {}))
    assert out == expected
    info._walk(tree, "", out, limit)
    assert out == expected


@pytest.mark.parametrize("case", CASES)
def test_header_diff_reverses_and_allow_is_a_set(info, monkeypatch, case):
    np = pytest.importorskip("numpy")
    rng = random.Random(SEED + case)
    ids = rng.sample(range(1, 10000), case_size(case, rng))
    lost, new, changed, same = (ids[i::4] for i in range(4))

    def header(order, after):
        rng.shuffle(order)
        return {
            "id": order,
            "cat": [rng_category[eid] + (after and eid in changed) for eid in order],
            "owner_view": [-1] * len(order),
            "family": [-1] * len(order),
            "bbox": np.full((len(order), 6), np.nan),
        }

    rng_category = {eid: rng.randrange(-1000, 0) for eid in ids}
    arrays = {"a": header(lost + changed + same, False),
              "b": header(new + changed + same, True)}
    scans = {
        "a": {"counts": {"Wall": len(lost) + len(same)}, "levels": [],
              "sheets": [], "views": []},
        "b": {"counts": {"Wall": len(new) + len(same)}, "levels": [],
              "sheets": [], "views": []},
    }
    monkeypatch.setattr(info, "_scan_cached", lambda p, *args: scans[p])
    monkeypatch.setattr(info, "_elements", arrays.__getitem__)
    args = SimpleNamespace(refresh=False, ops=None, all_records=False, deep="", json=True)

    def compare(a, b, allowed):
        args.allow = ",".join(map(str, allowed))
        output = []
        status = info._diff(a, b, args, output.append, lambda _: None)
        assert len(output) == 1
        return status, json.loads(output[0])

    status, forward = compare("a", "b", [])
    reverse_status, reverse = compare("b", "a", [])
    assert status == reverse_status == int(bool(lost or new or changed))
    assert forward["lost"] == reverse["new"] == sorted(lost)
    assert forward["new"] == reverse["lost"] == sorted(new)
    assert forward["changed"] == reverse["changed"] == {str(i): ["cat"] for i in changed}
    assert forward["count_diffs"] == {
        key: pair[::-1] for key, pair in reverse["count_diffs"].items()}
    expected = dict(forward, unexpected=0)
    allow = lost + new + changed
    rng.shuffle(allow)
    assert compare("a", "b", allow + allow[:1]) == (0, expected)


@pytest.mark.parametrize("case", CASES)
def test_group_counts_text_json_and_reference_normalization(info, extractor, case):
    rng = random.Random(SEED + case)
    size = case_size(case, rng)
    mode, key = (("level", "m_assocLevelId") if case % 2
                 else ("phase", "m_createdPhaseId"))
    refs = [None, -1, 0, 23, (1 << 31) - 1, 1 << 31]
    labels = ["none", "none", "id 0", "Named", "id 2147483647", "implausible"]
    names = {"levels": [{"id": 23, "name": "Named"}]}
    expected = {}
    recs = {}
    for eid in range(100, 100 + size):
        idx = rng.randrange(len(refs))
        expected[labels[idx]] = expected.get(labels[idx], 0) + 1
        recs[eid, "Wall"] = {"fields": {key: refs[idx]}}
    if mode == "phase" and size:
        recs[23, "ProjectPhase"] = {"fields": {"m_name": "Named"}}
        expected["none"] = expected.get("none", 0) + 1
    extractor["a"] = recs
    extractor["b"] = {
        record: {"fields": dict(data["fields"], **{key: (1 << 64) - 1})}
        if data["fields"].get(key) == -1 else data
        for record, data in reversed(list(recs.items()))
    }
    for path in ("a", "b"):
        output = []
        assert info._by(path, names, SimpleNamespace(by=mode, json=True), output.append) == 0
        assert json.loads(output[0]) == expected
        output.clear()
        assert info._by(path, names, SimpleNamespace(by=mode, json=False), output.append) == 0
        assert output[0] == "elements per %s (%d records):" % (mode, len(recs))
        assert {label: int(count) for count, label in
                (row.split(maxsplit=1) for row in output[1:])} == expected


@pytest.mark.xfail(strict=True, raises=AssertionError, reason="_same accepts the wrong large integer")
def test_ops_rejects_adjacent_large_integer(info):
    requested = 1 << 53
    diff = {"differing": {"1": {
        "fields_changed": 1, "changed": {".id": ["0", repr(requested + 1)]},
    }}}
    result = info._ops(diff, [{"id": 1, "path": ".id", "new": requested}])
    assert result["unmatched_changes"]


@pytest.mark.xfail(strict=True, raises=AssertionError, reason="_allrec drops a change beyond the repr cutoff")
def test_allrec_detects_changes_after_repr_cutoff(info, extractor):
    rng = random.Random(SEED)
    prefix = rng.randbytes(12000).hex()[:12000]
    key = (1, "Wall")
    extractor.update(a={key: {"fields": {"name": prefix + "a"}}},
                     b={key: {"fields": {"name": prefix + "b"}}})
    assert info._allrec("a", "b")["differing"].get("1", {}).get("fields_changed") == 1


@pytest.mark.xfail(strict=True, raises=AssertionError, reason="_diff lets unrequested record additions pass with --ops")
def test_diff_ops_rejects_unrequested_record_addition(info, extractor, monkeypatch):
    np = pytest.importorskip("numpy")
    # The same header ID remains, but a second full record appears.
    key = (1, "Wall")
    extractor.update(a={key: {"fields": {"n": 0}}},
                     b={key: {"fields": {"n": 1}}, (1, "Other"): {"fields": {}}})
    scan = {"counts": {}, "levels": [], "sheets": [], "views": []}
    arrays = {"id": [1], "cat": [0], "owner_view": [-1], "family": [-1],
              "bbox": np.zeros((1, 6))}
    monkeypatch.setattr(info, "_scan_cached", lambda *args: scan)
    monkeypatch.setattr(info, "_elements", lambda path: arrays)
    monkeypatch.setattr(info, "open", lambda path: StringIO(
        json.dumps([{"id": 1, "path": ".n", "old": 0, "new": 1}])), raising=False)
    args = SimpleNamespace(refresh=False, ops="virtual-ops.json", all_records=True,
                           allow="", deep="", json=True)
    assert info._diff("a", "b", args, lambda _: None, lambda _: None) == 1


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason="_allrec reports a change when only dictionary order changes")
def test_allrec_field_order_is_irrelevant(info, extractor):
    rng = random.Random(SEED)
    fields = {"x": rng.randrange(100), "y": rng.randrange(100)}
    key = (1, "Wall")
    extractor.update(a={key: {"fields": fields}},
                     b={key: {"fields": dict(reversed(list(fields.items())))}})
    assert info._allrec("a", "b")["differing"] == {}


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason="_scan_cached changes integer subcategory IDs to strings")
def test_cache_preserves_subcategory_key_types(info, monkeypatch, tmp_path):
    np = pytest.importorskip("numpy")
    cache_file = tmp_path / "info.json"
    monkeypatch.setattr(info, "cache_file", lambda _: str(cache_file))
    monkeypatch.setattr(info, "reader", SimpleNamespace(CACHE_DIR=str(tmp_path)))
    eid = random.Random(SEED).randrange(1, 10000)
    metadata = {"subcategory_names": {eid: "Named"}}
    monkeypatch.setattr(fastquery, "scan", lambda *args, **kw:
                        dict(metadata, arrays={"id": np.array([eid])}))
    assert info._scan_cached("virtual-model") == metadata
    assert info._scan_cached("virtual-model") == metadata
