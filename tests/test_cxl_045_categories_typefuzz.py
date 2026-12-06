"""Seeded malformed-input coverage for the in-memory category helpers."""

import math
import os
import random
import signal
import sys

import pytest

from rvtballet import categories as ct


@pytest.fixture(scope="module")
def io_guard():
    # Audit hooks cannot be removed. Keep this one inactive between calls.
    state = {"active": False}

    def audit(event, args):
        if not state["active"]:
            return
        if event == "open":
            flags = args[2]
            if flags & (os.O_ACCMODE | os.O_CREAT | os.O_TRUNC | os.O_APPEND):
                pytest.fail("category helper attempted a writable open")
        elif event in {
            "os.mkdir", "os.remove", "os.rename", "os.rmdir", "os.link",
            "os.symlink", "os.truncate", "os.chmod", "os.chown", "os.utime",
            "os.system", "os.exec", "os.posix_spawn", "subprocess.Popen",
        }:
            pytest.fail(f"category helper attempted {event}")

    sys.addaudithook(audit)
    return state


@pytest.fixture
def call(io_guard, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)

    def expired(signum, frame):
        pytest.fail("category helper exceeded its two-second time limit")

    def invoke(function, *args):
        previous = signal.signal(signal.SIGALRM, expired)
        io_guard["active"] = True
        try:
            signal.setitimer(signal.ITIMER_REAL, 2)
            return function(*args)
        finally:
            signal.setitimer(signal.ITIMER_REAL, 0)
            io_guard["active"] = False
            signal.signal(signal.SIGALRM, previous)

    return invoke


@pytest.fixture
def arrays():
    # resolve imports NumPy internally. Load it before arming the I/O guard.
    return pytest.importorskip("numpy")


def corpus():
    rng = random.Random(45045)
    return {
        "none": None,
        "empty-text": "",
        "empty-bytes": rng.randbytes(0),
        "empty-list": [],
        "empty-dict": {},
        "huge": 1 << rng.randint(96, 120),
        "negative": -rng.randint(2, 100),
        "nan": math.nan,
        "infinity": math.inf,
        "numeric-text": str(rng.randint(2, 99)),
        "numeric-bytes": bytes(rng.randrange(49, 58) for _ in range(2)),
        "binary": bytes(rng.randrange(128, 256) for _ in range(12)),
        "long": "".join(rng.choices("abcxyz", k=16384)),
        "unicode": "".join(rng.choices("\u03bb\u96ea\U0001f642", k=12)),
    }


VALUES = corpus()
INT_ERRORS = {
    "none": TypeError, "empty-list": TypeError, "empty-dict": TypeError,
    "empty-text": ValueError, "empty-bytes": ValueError, "binary": ValueError,
    "long": ValueError, "unicode": ValueError, "nan": ValueError,
    "infinity": OverflowError,
}


def rejected(call, error, function, *args):
    with pytest.raises(error) as exc:
        call(function, *args)
    assert type(exc.value) is error


def bug(reason, error):
    return pytest.mark.xfail(strict=True, reason=reason, raises=error)


@pytest.mark.parametrize("key", [key for key in VALUES if key != "huge"])
def test_sc_value(call, key):
    # The helper has no Raises clause. int() defines its conversion errors.
    value = VALUES[key]
    if key in INT_ERRORS:
        rejected(call, INT_ERRORS[key], ct._sc, value)
    else:
        assert type(result := call(ct._sc, value)) is int
        assert result == int(value)


@pytest.mark.parametrize("key", VALUES)
def test_sc_width(call, key):
    # Negative widths fail at the shift; non-integer widths fail at arithmetic.
    error = {
        "negative": ValueError, "huge": OverflowError,
    }.get(key, TypeError)
    rejected(call, error, ct._sc, 0, VALUES[key])


@bug("Out-of-range word survives signed conversion", AssertionError)
def test_sc_rejects_out_of_range_word(call):
    try:
        result = call(ct._sc, VALUES["huge"], 8)
    except ValueError:
        return
    assert -(1 << 63) <= result < 1 << 63


@pytest.mark.parametrize("key", [
    key for key in VALUES if key not in {"none", "empty-text"}
])
def test_kind_value(call, key):
    value = VALUES[key]
    if isinstance(value, (str, list, dict)):
        # NOTE: Empty containers pass the membership checks and return "other".
        assert call(ct.kind, value) == "other"
    else:
        # Direct membership rejects scalars and str needles in bytes.
        rejected(call, TypeError, ct.kind, value)


def test_kind_none_with_call_guard(call):
    rejected(call, TypeError, ct.kind, None)


@pytest.mark.parametrize("container", [list, dict], ids=["list", "dict"])
@bug("Non-string membership can produce a valid-looking class group", AssertionError)
def test_kind_rejects_container_with_matching_token(call, container):
    value = container(("Material",)) if container is list else {"Material": 1}
    try:
        result = call(ct.kind, value)
    except (TypeError, ValueError):
        return
    assert result == "other"


@pytest.mark.parametrize("key", VALUES)
def test_subcategory_record_name(call, key):
    value = VALUES[key]
    # NOTE: The docstring omits the nonempty-str filter for m_name.
    expected = {14: value} if isinstance(value, str) and value else {}
    assert call(ct.subcategory_names, {(14, "CategoryElem"): {"fields": {
        "m_name": value,
    }}}) == expected


@pytest.mark.parametrize("key", VALUES)
def test_subcategory_table_argument(call, key):
    if key == "empty-dict":
        assert call(ct.subcategory_names, VALUES[key]) == {}
    else:
        # The mapping protocol is checked directly at the entry point.
        rejected(call, AttributeError, ct.subcategory_names, VALUES[key])


@pytest.mark.parametrize("key", [
    key for key, value in VALUES.items() if not isinstance(value, (list, dict))
])
def test_subcategory_record_id(call, key):
    value = VALUES[key]
    full = {(value, "CategoryElem"): {"fields": {"m_name": "Synthetic"}}}
    if key in INT_ERRORS:
        rejected(call, INT_ERRORS[key], ct.subcategory_names, full)
    else:
        assert call(ct.subcategory_names, full) == {int(value): "Synthetic"}


def scan_args(np):
    return [np.array([-2]), np.array([0]), ["Synthetic"], np.array([14]), {}, 8]


@pytest.mark.parametrize("slot", range(6), ids=["cat", "cls", "names", "ids", "full", "width"])
@pytest.mark.parametrize("key", VALUES)
def test_resolve_empty_scan_arguments(call, arrays, slot, key):
    args = scan_args(arrays)
    args[0] = arrays.array([], dtype="int64")
    args[slot] = VALUES[key]
    if slot == 0 and key not in {"empty-dict", "empty-list"}:
        # Direct .copy() lookup on the supplied category array.
        rejected(call, AttributeError, ct.resolve, *args)
    elif slot == 4 and key != "empty-dict":
        # Direct .items() lookup on the supplied record table.
        rejected(call, AttributeError, ct.resolve, *args)
    else:
        # NOTE: An empty scan never reads the class arrays, ids or word width.
        assert len(call(ct.resolve, *args)) == 0


@pytest.mark.parametrize("key", VALUES)
def test_resolve_body_category(call, arrays, key):
    args = scan_args(arrays)
    args[0][0] = -1
    value = VALUES[key]
    args[4] = {(14, "GStyleElem"): {"fields": {"m_categoryId": value}}}
    if key in INT_ERRORS and key != "none":
        rejected(call, INT_ERRORS[key], ct.resolve, *args)
    else:
        # NOTE: None is treated as a missing body category. Unmapped positive
        # values, including the oversized word, return the NOCAT sentinel.
        expected = value if key == "negative" else ct.NOCAT
        assert call(ct.resolve, *args).tolist() == [expected]


@pytest.mark.parametrize("slot, value", [
    pytest.param(1, [], id="missing-class-index",
                 marks=bug("Short class array leaks IndexError", IndexError)),
    pytest.param(2, [], id="missing-class-name",
                 marks=bug("Missing class name leaks IndexError", IndexError)),
    pytest.param(3, [], id="missing-element-id",
                 marks=bug("Short ID array leaks IndexError", IndexError)),
    pytest.param(1, [math.nan], id="nan-class-index",
                 marks=bug("NaN class index leaks TypeError", TypeError)),
    pytest.param(4, {(14, "CategoryElem"): {"fields": None}},
                 id="null-fields", marks=bug("Null fields leak AttributeError", AttributeError)),
    pytest.param(4, {(14, "CategoryElem"): {}}, id="missing-fields",
                 marks=bug("Missing fields leak KeyError", KeyError)),
])
def test_resolve_reports_invalid_scan(call, arrays, slot, value):
    args = scan_args(arrays)
    args[slot] = value
    # Deep indexing and record failures should become a validation error.
    # The xfail accepts only the specific currently observed leaked exception.
    with pytest.raises(ValueError):
        call(ct.resolve, *args)


@bug("Negative class index resolves against the end of the table", AssertionError)
def test_resolve_rejects_negative_class_index(call, arrays):
    args = scan_args(arrays)
    args[0][0] = -1
    args[1][0] = -1
    args[2] = ["Synthetic", "CategoryElem"]
    args[4] = {(14, "CategoryElem"): {"fields": {"m_parentCategoryId": -200}}}
    try:
        result = call(ct.resolve, *args)
    except ValueError:
        return
    assert result.tolist() == [ct.NOCAT]


@pytest.mark.parametrize("full", [
    pytest.param({(14, "CategoryElem"): None}, id="null-record",
                 marks=bug("Null record leaks TypeError", TypeError)),
    pytest.param({(14, "CategoryElem"): {"fields": []}}, id="list-fields",
                 marks=bug("List fields leak AttributeError", AttributeError)),
    pytest.param({(14, "CategoryElem"): {}}, id="missing-fields",
                 marks=bug("Missing fields leak KeyError", KeyError)),
])
def test_subcategory_reports_invalid_record(call, full):
    with pytest.raises(ValueError):
        call(ct.subcategory_names, full)


@bug("Coercion collapses distinct record IDs and silently overwrites a name", AssertionError)
def test_subcategory_rejects_coerced_id_collision(call):
    full = {
        (14, "CategoryElem"): {"fields": {"m_name": "Original"}},
        (14.75, "CategoryElem"): {"fields": {"m_name": "Fractional"}},
    }
    try:
        result = call(ct.subcategory_names, full)
    except (TypeError, ValueError):
        return
    assert result == {14: "Original"}


@pytest.mark.parametrize("slot", [0, 3], ids=["category", "element-id"])
@pytest.mark.parametrize("key", [key for key in VALUES if key != "huge"])
def test_resolve_scan_integer_conversion(call, arrays, slot, key):
    args = scan_args(arrays)
    # Use a list so NumPy cannot coerce the supplied value before the call.
    args[slot] = [VALUES[key]]
    if key in INT_ERRORS:
        rejected(call, INT_ERRORS[key], ct.resolve, *args)
    else:
        expected = VALUES[key] if slot == 0 and key == "negative" else (
            ct.NOCAT if slot == 0 else -2
        )
        result = call(ct.resolve, *args)
        assert list(result) == [expected]


@bug("Unequal scan lengths silently drop trailing records", AssertionError)
def test_resolve_rejects_extra_scan_rows(call, arrays):
    args = scan_args(arrays)
    args[1] = arrays.array([0, 0])
    args[3] = arrays.array([14, 15])
    try:
        result = call(ct.resolve, *args)
    except ValueError:
        return
    assert len(result) == len(args[3])


@bug("Invalid category dtype silently stores the sentinel as True", AssertionError)
def test_resolve_rejects_boolean_category_array(call, arrays):
    args = scan_args(arrays)
    args[0] = arrays.array([True])
    try:
        result = call(ct.resolve, *args)
    except (TypeError, ValueError):
        return
    assert result.tolist() == [ct.NOCAT]
