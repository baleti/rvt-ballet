import builtins
import os
from pathlib import Path
import random
import signal
import subprocess
import sys
import time

import pytest

from tools import rvt_expect_check as checker


class CallTimedOut(BaseException):
    pass


class OutsideSandbox(BaseException):
    pass


def _timeout(signum, frame):
    raise CallTimedOut("checker call exceeded 2 seconds")


def _call(function, *args):
    previous_handler = signal.signal(signal.SIGALRM, _timeout)
    previous_timer = signal.setitimer(signal.ITIMER_REAL, 2)
    try:
        return function(*args)
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, previous_handler)
        signal.setitimer(signal.ITIMER_REAL, *previous_timer)


def _bug(value, exception, reason, case_id):
    return pytest.param(
        value, id=case_id,
        marks=pytest.mark.xfail(strict=True, raises=exception, reason=reason),
    )


def _values(seed):
    rng = random.Random(seed)
    yield "none", None
    yield "empty-text", ""
    yield "empty-bytes", bytes(rng.getrandbits(8) for _ in range(0))
    yield "empty-list", []
    yield "empty-map", {}
    yield "negative", -rng.randint(1, 100)
    yield "huge", 1 << rng.randint(1200, 1300)
    yield "nan", float("nan")
    yield "binary", bytes(rng.getrandbits(8) for _ in range(16))
    yield "long", "".join(rng.choices("aZ09", k=16384))
    yield "unicode", "".join(rng.choices("\u00e9\u96ea\U0001f600", k=16))


def _parser_cases():
    for label, value in _values(150):
        if isinstance(value, bytes) and value:
            yield _bug(value, TypeError, "bytes lines reach a text regex", label)
        elif not isinstance(value, (str, bytes)):
            yield _bug(value, AttributeError, "non-text input leaks splitlines error", label)
        else:
            yield pytest.param(value, id=label)


@pytest.mark.parametrize("parser", [checker.parse_loc, checker.parse_par])
@pytest.mark.parametrize("value", list(_parser_cases()))
def test_parsers_with_unstructured_inputs(parser, value):
    assert _call(parser, value) == {}


@pytest.mark.parametrize("token", ["", "-19.25", "1e400", "nan", "\u96ea", "x" * 16384])
def test_location_numeric_tokens(token):
    try:
        result = _call(checker.parse_loc, f"RB 19 loc={token} 2 3 rotdeg=-")
    except ValueError:
        # Conversion uses float() directly for recognized numeric fields.
        assert token in {"\u96ea", "x" * 16384}
    else:
        if not token:
            assert result == {}
        elif token in {"nan", "1e400"}:
            # NOTE: The parser returns non-finite float values as supplied.
            number = result[19]["loc"][0]
            assert str(number) == ("inf" if token == "1e400" else "nan")
        else:
            assert result[19] == {"loc": [-19.25, 2.0, 3.0], "rot": None, "tf": None}


def test_parameter_storage_value_is_text():
    rng = random.Random(151)
    for value in ("", "-19", "nan", "9" * 16384, "\u96ea\U0001f600",
                  "".join(rng.choices("abc012", k=24))):
        result = _call(checker.parse_par, f"RB 19|Name storage=String value={value}")
        assert result == {(19, "Name"): ("String", value, None, "", None)}


def _expectation_cases():
    for label, value in _values(152):
        if label == "empty-list":
            yield pytest.param(value, id=label)
        elif label in {"empty-map", "empty-text", "empty-bytes"}:
            yield _bug(value, AssertionError, "wrong container type yields a clean verdict", label)
        else:
            yield _bug(value, TypeError, "invalid expectation container leaks TypeError", label)


@pytest.mark.parametrize("value", list(_expectation_cases()))
def test_evaluate_expectation_container(value):
    messages = []
    try:
        verdict = _call(checker.evaluate, value, {}, messages.append)
    except ValueError:
        assert value != []
    else:
        assert isinstance(value, list) and verdict == (0, 0)
    assert messages == []


def _readbacks():
    entry = {"loc": [1, 2, 3], "rot": 0}
    return {
        "orig": {"loc": {19: entry.copy()}, "par": {}},
        "out": {"loc": {19: entry.copy()}, "par": {}},
    }


_EVALUATE_CASES = [
    _bug(("res", None), TypeError, "None readbacks leak a subscription error", "none-res"),
    _bug(("res", {}), KeyError, "empty readbacks leak a missing orig key", "empty-res"),
    _bug(("res", b""), TypeError, "binary readbacks leak a subscription error", "bytes-res"),
    _bug(("loc", []), AttributeError, "list readbacks leak a get error", "list-loc"),
    _bug(("d", []), IndexError, "short displacement leaks IndexError", "empty-delta"),
    _bug(("d", None), TypeError, "None displacement leaks TypeError", "none-delta"),
    _bug(("d", [0, 0, 0, 1]), AssertionError, "extra displacement component is ignored", "wide-delta"),
    _bug(("emit", None), TypeError, "invalid output callback leaks TypeError", "none-emit"),
]


@pytest.mark.parametrize("mutation", _EVALUATE_CASES)
def test_evaluate_nested_input(mutation):
    field, value = mutation
    expectation = {"kind": "move", "eid": 19, "d": [0, 0, 0]}
    res = _readbacks()
    emit = [].append
    if field == "res":
        res = value
    elif field == "loc":
        res["orig"]["loc"] = value
    elif field == "emit":
        emit = value
    else:
        expectation[field] = value
    try:
        verdict = _call(checker.evaluate, [expectation], res, emit)
    except ValueError:
        return
    assert verdict == (0, 1)


@pytest.mark.parametrize("delta", [-10, 1 << 1250, float("nan")])
def test_evaluate_numeric_mismatch(delta):
    messages = []
    expectation = {"kind": "move", "eid": 19, "d": [delta, 0, 0]}
    res = _readbacks()
    res["orig"]["loc"][19]["loc"] = [0, 0, 0]
    res["out"]["loc"][19]["loc"] = [0, 0, 0]
    assert _call(checker.evaluate, [expectation], res, messages.append) == (0, 1)
    assert messages == ["FAIL move (shift [0, 0, 0])"]


@pytest.mark.xfail(strict=True, raises=AssertionError, reason="zip ignores missing basis components")
def test_evaluate_rejects_truncated_transform():
    orig = _call(checker.parse_loc, "TF 19 X=1,0,0 Y=0,1,0 Z=0,0,1\nRB 19 loc=0 0 0 rotdeg=0")
    out = _call(checker.parse_loc, "TF 19 X=1 Y=0 Z=0\nRB 19 loc=0 0 0 rotdeg=0")
    res = {"orig": {"loc": orig}, "out": {"loc": out}}
    expectation = {"kind": "rotate", "eid": 19, "deg": 0}
    try:
        verdict = _call(checker.evaluate, [expectation], res, [].append)
    except ValueError:
        return
    assert verdict == (0, 1)


@pytest.mark.xfail(strict=True, raises=AssertionError, reason="missing regex accepts a trailing suffix")
def test_parse_loc_rejects_missing_prefix_collision():
    res = _readbacks()
    res["out"]["loc"] = _call(checker.parse_loc, "RB 19 missingness")
    expectation = {"kind": "absent", "eid": 19}
    assert _call(checker.evaluate, [expectation], res, [].append) == (0, 1)


@pytest.fixture
def offline_run(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(checker, "HERE", str(tmp_path))
    monkeypatch.setattr(checker, "WL", str(tmp_path))
    monkeypatch.setattr(checker, "year", "2024")
    monkeypatch.setenv("RVT_EXPECT_CACHE", str(tmp_path / "cache"))
    monkeypatch.delenv("RVT_EXPECT_SESSION_TRIES", raising=False)
    monkeypatch.delenv("RVT_EXPECT_TIMEOUT", raising=False)

    def checked_path(path):
        decoded = Path(os.fsdecode(path))
        if not decoded.resolve().is_relative_to(tmp_path):
            raise OutsideSandbox(decoded)
        return decoded

    def guarded_open(path, mode="r"):
        checked_path(path)
        return builtins.open(path, mode)

    class GuardedOS:
        environ = os.environ
        path = os.path

        @staticmethod
        def makedirs(path, **kwargs):
            os.makedirs(checked_path(path), **kwargs)

    monkeypatch.setattr(checker, "open", guarded_open, raising=False)
    monkeypatch.setattr(checker, "os", GuardedOS)
    calls = []
    sleeps = []
    output = ["RESULT ok\n"]

    def fake_run(args, **kwargs):
        calls.append((args, kwargs))
        return subprocess.CompletedProcess(args, 0, output[0], "")

    monkeypatch.setattr(checker.subprocess, "run", fake_run)
    monkeypatch.setattr(time, "sleep", sleeps.append)
    rng = random.Random(153)
    source = tmp_path / "input.bin"
    source.write_bytes(bytes(rng.getrandbits(8) for _ in range(32)))
    return source, calls, sleeps, output


def _run_cases():
    for field in ("tool", "ids", "year", "file"):
        for label, value in _values(154):
            case = (field, value)
            case_id = f"{field}-{label}"
            if field != "file" and not isinstance(value, str):
                yield _bug(case, AttributeError, f"{field} leaks an encode error", case_id)
            else:
                yield pytest.param(case, id=case_id)


@pytest.mark.parametrize("mutation", list(_run_cases()))
def test_run_argument_types(mutation, offline_run, monkeypatch):
    source, calls, _, output = offline_run
    tool, ids, path = "synthetic.py", "19", source
    field, value = mutation
    if field == "tool":
        tool = value
    elif field == "ids":
        ids = value
    elif field == "year":
        monkeypatch.setattr(checker, "year", value)
    else:
        path = value
        if isinstance(path, bytes):
            # Use a random on-disk basename with no separators or NUL bytes.
            path = os.fsencode(source.parent / path.hex()) if path else b""
    try:
        result = _call(checker.run, tool, ids, path)
    except OSError:
        assert field == "file"
        assert calls == []
    except TypeError:
        # The file path is subject to open()'s argument contract.
        if field != "file":
            raise
        assert calls == []
    else:
        assert field != "file"
        assert result == output[0]
        assert len(calls) == 1
    assert list((source.parent / "cache").iterdir()) == []


def test_run_retries_and_exits_without_verdict(offline_run, capsys):
    source, calls, sleeps, output = offline_run
    output[0] = "no Revit port\n"
    with pytest.raises(SystemExit) as exc:
        _call(checker.run, "synthetic.py", "19", source)
    assert exc.value.code == 3
    # NOTE: The implementation defaults to six tries, while the docstring says four.
    assert len(calls) == 6
    assert sleeps == [90, 180, 270, 360, 450, 540]
    assert "INFRA no Revit port" in capsys.readouterr().out
    assert list((source.parent / "cache").iterdir()) == []


def test_run_caches_synthetic_readback(offline_run):
    source, calls, _, output = offline_run
    output[0] = "RB 19 missing\nRESULT ok\n"
    first = _call(checker.run, "synthetic.py", "19", os.fsencode(source))
    assert first == output[0]
    output[0] = "RESULT ok\n"
    assert _call(checker.run, "synthetic.py", "19", source) == first
    assert len(calls) == 1


@pytest.mark.xfail(strict=True, raises=AssertionError, reason="malformed RB text is persisted")
def test_run_rejects_cache_for_malformed_readback(offline_run):
    source, _, _, output = offline_run
    output[0] = "RB malformed\nRESULT ok\n"
    try:
        _call(checker.run, "synthetic.py", "19", source)
    except ValueError:
        pass
    assert list((source.parent / "cache").iterdir()) == []


@pytest.mark.parametrize(
    "degrees",
    [
        pytest.param(-90, id="negative"),
        pytest.param(float("nan"), id="nan"),
        _bug("", TypeError, "text angle leaks subtraction error", "empty"),
        _bug(str(random.Random(156).randint(1, 359)).encode("ascii"), TypeError,
             "binary angle leaks subtraction error", "bytes"),
        _bug(1 << 1250, OverflowError, "huge angle leaks float conversion overflow", "huge"),
    ],
)
def test_evaluate_rotation_angle(degrees):
    expectation = {"kind": "rotate", "eid": 19, "deg": degrees}
    try:
        verdict = _call(checker.evaluate, [expectation], _readbacks(), [].append)
    except ValueError:
        assert degrees != -90
    else:
        assert verdict == (0, 1)


@pytest.mark.xfail(strict=True, raises=TypeError, reason="ord receives an integer from bytes")
def test_evaluate_rejects_binary_string_value():
    rng = random.Random(155)
    binary = bytes(rng.getrandbits(8) for _ in range(8))
    expectation = {"kind": "param", "eid": 19, "name": "Name", "type": "String", "value": binary}
    res = _readbacks()
    res["out"]["par"] = _call(checker.parse_par, "RB 19|Name storage=String value=a len=1 utf16=61")
    try:
        verdict = _call(checker.evaluate, [expectation], res, [].append)
    except ValueError:
        return
    assert verdict == (0, 1)


@pytest.mark.xfail(strict=True, raises=AssertionError, reason="falsey target skips equality")
def test_evaluate_checks_explicit_empty_changed_value():
    expectation = {"kind": "param", "eid": 19, "name": "Name", "type": "Changed", "value": ""}
    res = _readbacks()
    for side, display in (("orig", "a"), ("out", "b")):
        res[side]["par"] = _call(
            checker.parse_par, f"RB 19|Name storage=ElementId value=1 shown={display}",
        )
    assert _call(checker.evaluate, [expectation], res, [].append) == (0, 1)


@pytest.mark.parametrize("setting", ["RVT_EXPECT_SESSION_TRIES", "RVT_EXPECT_TIMEOUT"])
@pytest.mark.parametrize("value", ["", "nan", "\u96ea", "9" * 16384])
def test_run_rejects_non_integer_settings(setting, value, offline_run, monkeypatch):
    source, calls, _, _ = offline_run
    monkeypatch.setenv(setting, value)
    if value.isascii() and value.isdecimal():
        # Force a deterministic int() digit limit even if overridden in the environment.
        old_limit = sys.get_int_max_str_digits()
        try:
            sys.set_int_max_str_digits(4300)
            with pytest.raises(ValueError):
                _call(checker.run, "synthetic.py", "19", source)
        finally:
            sys.set_int_max_str_digits(old_limit)
    else:
        with pytest.raises(ValueError):
            _call(checker.run, "synthetic.py", "19", source)
    assert calls == []


def test_run_propagates_subprocess_timeout(offline_run, monkeypatch):
    source, _, sleeps, _ = offline_run
    monkeypatch.setenv("RVT_EXPECT_TIMEOUT", "1")

    def expire(args, *, timeout, **kwargs):
        assert timeout == 1
        raise subprocess.TimeoutExpired(args, timeout)

    monkeypatch.setattr(checker.subprocess, "run", expire)
    with pytest.raises(subprocess.TimeoutExpired):
        _call(checker.run, "synthetic.py", "19", source)
    assert sleeps == []
    assert list((source.parent / "cache").iterdir()) == []


def test_evaluate_seeded_unicode_string():
    rng = random.Random(157)
    value = "\U0001f600" + "".join(rng.choices("a\u00e9\u96ea\U0001f600", k=24))
    encoded = value.encode("utf-16-le")
    units = ",".join(
        f"{int.from_bytes(encoded[i:i + 2], 'little'):X}"
        for i in range(0, len(encoded), 2)
    )
    line = f"RB 19|Name storage=String value=synthetic len={len(encoded) // 2} utf16={units}"
    res = _readbacks()
    res["out"]["par"] = _call(checker.parse_par, line)
    expectation = {"kind": "param", "eid": 19, "name": "Name", "type": "String", "value": value}
    messages = []
    assert _call(checker.evaluate, [expectation], res, messages.append) == (1, 0)
    assert _call(checker.evaluate, [dict(expectation, value=value + "a")], res, messages.append) == (0, 1)
    assert [message.split()[0] for message in messages] == ["PASS", "FAIL"]
