"""Offline numeric boundary coverage for the Revit expectation checker."""

import hashlib
import io
import json
import math
import os
import random
import runpy
import time
from types import SimpleNamespace

import pytest

from tools import rvt_expect_check as checker


EXTREMES = (0, -1, 2**31 - 1, 2**31, 2**32 - 1, 2**32, 2**63)


def around(*values):
    return tuple(dict.fromkeys(n + offset for n in values for offset in (-1, 0, 1)))


def verdict(expectation, before=None, after=None, *, parameter=False):
    eid = expectation["eid"]
    key = (eid, expectation["name"]) if parameter else eid
    channel = "par" if parameter else "loc"
    results = {
        "orig": {"loc": {}, "par": {}},
        "out": {"loc": {}, "par": {}},
    }
    if before is not None:
        results["orig"][channel][key] = before
    if after is not None:
        results["out"][channel][key] = after
    messages = []
    counts = checker.evaluate([expectation], results, messages.append)
    assert len(messages) == 1
    assert messages[0].startswith("PASS " if counts == (1, 0) else "FAIL ")
    return counts, messages[0]


@pytest.mark.parametrize("eid", tuple(dict.fromkeys(around(0, 1) + EXTREMES)))
def test_readback_ids(eid):
    locations = checker.parse_loc(
        f"TF {eid} X=1,0,0 Y=0,1,0 Z=0,0,1\n"
        f"RB {eid} loc=1 2 3 rotdeg=-\n"
    )
    parameters = checker.parse_par(f"RB {eid}|P storage=String value= len=1 utf16=41")
    if eid < 0:
        assert locations == parameters == {}
    else:
        assert locations == {eid: {
            "loc": [1, 2, 3], "rot": None, "tf": [[1, 0, 0], [0, 1, 0], [0, 0, 1]],
        }}
        assert parameters == {(eid, "P"): ("String", "", "41", "", "1")}
        assert checker.parse_loc(f"RB {eid} loc=noloc") == {
            eid: {"loc": None, "rot": None},
        }
        assert checker.parse_loc(f"RB {eid} missing") == {eid: None}


@pytest.mark.parametrize("length", tuple(dict.fromkeys(around(0, 1, 70) + EXTREMES)))
def test_parameter_length_token(length):
    parsed = checker.parse_par(f"RB 1|P storage=String value=A len={length} utf16=41")
    a = parsed[(1, "P")]
    if length < 0:
        assert a == ("String", f"A len={length} utf16=41", None, "", None)
    else:
        assert a == ("String", "A", "41", "", str(length))


@pytest.mark.parametrize("eid", tuple(dict.fromkeys(around(0, 1) + EXTREMES)))
def test_absent_requires_explicit_missing_output(eid):
    before = checker.parse_loc(f"RB {abs(eid)} loc=noloc")[abs(eid)]
    expectation = {"kind": "absent", "eid": eid}
    for orig, out, expected in (
        ({eid: before}, {eid: None}, (1, 0)),
        ({eid: before}, {}, (0, 1)),
        ({eid: before}, {eid: before}, (0, 1)),
        ({eid: None}, {eid: None}, (0, 1)),
        ({}, {eid: None}, (0, 1)),
    ):
        assert checker.evaluate(
            [expectation], {"orig": {"loc": orig}, "out": {"loc": out}}, lambda _: None
        ) == expected


def errors_at(limit):
    return (
        (limit - 1, False),
        (math.nextafter(limit, 0), True),
        (limit, False),
        (math.nextafter(limit, math.inf), False),
        (limit + 1, False),
        *((value, value == 0) for value in EXTREMES),
    )


@pytest.mark.parametrize("error,passes", errors_at(1e-6))
@pytest.mark.parametrize("axis", (0, 1, 2))
def test_move_tolerance_on_each_axis(axis, error, passes):
    coords = [0, 0, 0]
    coords[axis] = error
    counts, message = verdict(
        {"kind": "move", "eid": 1, "d": [0, 0, 0]},
        {"loc": [0, 0, 0]}, {"loc": coords},
    )
    assert counts == (int(passes), int(not passes))
    assert message.endswith(f"(shift {[round(c, 6) for c in coords]})")


@pytest.mark.parametrize("error,passes", errors_at(1e-6))
def test_numeric_parameter_tolerance(error, passes):
    after = checker.parse_par(f"RB 1|P storage=Double value={error}")[(1, "P")]
    counts, _ = verdict(
        {"kind": "param", "eid": 1, "name": "P", "type": "Double", "value": 0},
        after=after, parameter=True,
    )
    assert counts == (int(passes), int(not passes))


@pytest.mark.parametrize("base", EXTREMES + around(2**53))
def test_numeric_integer_parameter_exactness(base):
    after = checker.parse_par(f"RB 1|P storage=Integer value={base}")[(1, "P")]
    expectation = {"kind": "param", "eid": 1, "name": "P", "type": "Integer", "value": base}
    assert verdict(expectation, after=after, parameter=True)[0] == (1, 0)


@pytest.mark.xfail(strict=True, reason="Float conversion collapses adjacent integer values")
@pytest.mark.parametrize("base", (2**53, 2**63))
def test_numeric_integer_parameter_rejects_adjacent_value(base):
    after = checker.parse_par(f"RB 1|P storage=Integer value={base + 1}")[(1, "P")]
    counts, _ = verdict(
        {"kind": "param", "eid": 1, "name": "P", "type": "Integer", "value": base},
        after=after, parameter=True,
    )
    assert counts == (0, 1)


@pytest.mark.parametrize("error,passes", errors_at(1e-3))
@pytest.mark.parametrize("frame", (False, True))
def test_rotation_tolerance(error, passes, frame):
    before = {"rot": 0.0}
    after = {"rot": float(error)}
    if frame:
        before["tf"] = [[1, 0, 0], [0, 1, 0], [0, 0, 1]]
        after["tf"] = [[1, 0, error], [0, 1, 0], [0, 0, 1]]
    counts, message = verdict({"kind": "rotate", "eid": 1, "deg": 0}, before, after)
    assert counts == (int(passes), int(not passes))
    if frame:
        change = round(float(error), 4)
        assert message.endswith(f"max basis error {abs(error):.5f}; Location.Rotation change {change}))")
    else:
        assert message.endswith(f"(rotation change {round(float(error), 4)})")


@pytest.mark.parametrize("degrees", around(-360, -180, 180, 360, 720) + EXTREMES)
def test_rotation_wrap(degrees):
    counts, _ = verdict(
        {"kind": "rotate", "eid": 1, "deg": 0}, {"rot": 0.0}, {"rot": float(degrees)}
    )
    assert counts == ((1, 0) if degrees % 360 == 0 else (0, 1))


@pytest.mark.parametrize("degrees", around(90, 180, 270, 360) + EXTREMES)
def test_frame_rotation_about_z(degrees):
    radians = math.radians(degrees)
    z = complex(math.cos(radians), math.sin(radians))
    before = {"tf": [[1, 0, 1], [0, 1, 0], [-1, 0, 1]], "rot": None}
    after = {"tf": [[z.real, z.imag, 1], [-z.imag, z.real, 0], [-z.real, -z.imag, 1]],
             "rot": None}
    assert verdict({"kind": "rotate", "eid": 1, "deg": degrees}, before, after)[0] == (1, 0)


@pytest.mark.parametrize("width", around(3))
def test_transform_parser_retains_vector_width(width):
    coords = ",".join(str(i) for i in range(width))
    parsed = checker.parse_loc(f"TF 1 X={coords} Y={coords} Z={coords}\nRB 1 loc=0 0 0 rotdeg=0")
    assert parsed[1]["tf"] == [list(map(float, range(width)))] * 3


@pytest.mark.xfail(strict=True, reason="zip ignores missing or surplus output components")
@pytest.mark.parametrize("width", (2, 4))
def test_rotation_rejects_wrong_output_vector_width(width):
    coords = ",".join(map(str, [1, 0, 0, 99][:width]))
    before = checker.parse_loc("TF 1 X=1,0,0 Y=0,1,0 Z=0,0,1\nRB 1 loc=0 0 0 rotdeg=0")
    # Use nonzero Location.Rotation so a validated fallback would also fail.
    after = checker.parse_loc(f"TF 1 X={coords} Y=0,1,0 Z=0,0,1\nRB 1 loc=0 0 0 rotdeg=1")
    assert verdict({"kind": "rotate", "eid": 1, "deg": 0}, before[1], after[1])[0] == (0, 1)


@pytest.mark.xfail(
    strict=True, raises=ValueError, reason="Periodic rotation calculation leaks ValueError on infinity",
)
@pytest.mark.parametrize("rotation", (math.inf, -math.inf))
def test_rotation_rejects_nonfinite_readback(rotation):
    after = checker.parse_loc(f"RB 1 loc=0 0 0 rotdeg={rotation}")
    assert verdict({"kind": "rotate", "eid": 1, "deg": 0}, {"rot": 0}, after[1])[0] == (0, 1)


@pytest.mark.xfail(strict=True, reason="Frame calculation ignores NaN errors after a finite component")
def test_frame_rejects_nan_readback():
    before = checker.parse_loc("TF 1 X=1,0,0 Y=0,1,0 Z=0,0,1\nRB 1 loc=0 0 0 rotdeg=0")
    after = checker.parse_loc("TF 1 X=1,nan,0 Y=0,1,0 Z=0,0,1\nRB 1 loc=0 0 0 rotdeg=0")
    assert verdict({"kind": "rotate", "eid": 1, "deg": 0}, before[1], after[1])[0] == (0, 1)


@pytest.mark.parametrize("codepoint", tuple(dict.fromkeys(
    around(0, 1, 0x3FF, 0x400, 0xD800, 0xDC00, 0x10000, 0x103FF, 0x10400, 0x10FFFF)
    + EXTREMES
)))
def test_string_utf16_boundaries(codepoint):
    if not 0 <= codepoint <= 0x10FFFF:
        # Python's string constructor enforces the Unicode input domain.
        with pytest.raises((ValueError, OverflowError)):
            chr(codepoint)
        return
    value = chr(codepoint)
    raw = value.encode("utf-16-le", errors="surrogatepass")
    units = [int.from_bytes(raw[i:i + 2], "little") for i in range(0, len(raw), 2)]
    encoded = ",".join(f"{unit:X}" for unit in units)
    after = checker.parse_par(f"RB 1|P storage=String value= len={len(units)} utf16={encoded}")[(1, "P")]
    expectation = {"kind": "param", "eid": 1, "name": "P", "type": "String", "value": value}
    assert verdict(expectation, after=after, parameter=True)[0] == (1, 0)
    assert verdict(dict(expectation, value=value + "x"), after=after, parameter=True)[0] == (0, 1)


@pytest.mark.parametrize("declared_length", tuple(dict.fromkeys(around(70) + EXTREMES)))
@pytest.mark.parametrize("hash_matches", (True, False))
def test_long_string_checks_length_and_hash(declared_length, hash_matches):
    rng = random.Random(347)
    value = "".join(rng.choice("abcdef") for _ in range(70))
    raw = (value if hash_matches else value + "x").encode("utf-16-le")
    digest = hashlib.sha256(raw).hexdigest()
    after = checker.parse_par(
        f"RB 1|P storage=String value= len={declared_length} utf16=LONG sha={digest}"
    )[(1, "P")]
    counts, message = verdict(
        {"kind": "param", "eid": 1, "name": "P", "type": "String", "value": value},
        after=after, parameter=True,
    )
    passes = declared_length == 70 and hash_matches
    assert counts == (int(passes), int(not passes))
    if declared_length >= 0:
        assert message.endswith(f"guest {after[2][-70:]} want {hashlib.sha256(value.encode('utf-16-le')).hexdigest()})")


@pytest.mark.xfail(strict=True, reason="LONG compares Python code points with guest UTF-16 units")
def test_long_string_counts_supplementary_utf16_units():
    rng = random.Random(347)
    value = chr(rng.randrange(0x10000, 0x110000)) * 70
    raw = value.encode("utf-16-le")
    digest = hashlib.sha256(raw).hexdigest()
    after = checker.parse_par(
        f"RB 1|P storage=String value= len={len(raw) // 2} utf16=LONG sha={digest}"
    )[(1, "P")]
    assert verdict(
        {"kind": "param", "eid": 1, "name": "P", "type": "String", "value": value},
        after=after, parameter=True,
    )[0] == (1, 0)


@pytest.fixture
def offline_run(monkeypatch):
    path = "/synthetic/model.xrt"
    cache = "/synthetic/cache"
    data = random.Random(347).randbytes(32)
    files = {path: data}
    calls = []
    sleeps = []
    responses = []

    class CacheWrite(io.StringIO):
        def write(self, value):
            files[self.name] = value
            return super().write(value)

    def open_memory(name, mode="r"):
        if mode == "w":
            handle = CacheWrite()
            handle.name = name
            return handle
        return io.BytesIO(files[name]) if mode == "rb" else io.StringIO(files[name])

    def subprocess_run(args, **kwargs):
        calls.append((args, kwargs))
        assert responses, "Unexpected subprocess call"
        return responses.pop(0)

    monkeypatch.setattr(checker, "open", open_memory, raising=False)
    monkeypatch.setattr(checker, "year", "2024")
    monkeypatch.setattr(checker.os, "makedirs", lambda *args, **kwargs: None)
    monkeypatch.setattr(checker.os.path, "exists", files.__contains__)
    monkeypatch.setattr(checker.subprocess, "run", subprocess_run)
    monkeypatch.setattr(time, "sleep", sleeps.append)
    monkeypatch.setenv("RVT_EXPECT_CACHE", cache)
    monkeypatch.delenv("RVT_EXPECT_SESSION_TRIES", raising=False)
    monkeypatch.delenv("RVT_EXPECT_TIMEOUT", raising=False)
    return SimpleNamespace(
        path=path, cache=cache, files=files, data=data, calls=calls,
        sleeps=sleeps, responses=responses, open_memory=open_memory,
    )


@pytest.mark.parametrize("tries", (None,) + around(0, 1, 4, 6, 7) + EXTREMES)
def test_retry_budget(monkeypatch, capsys, offline_run, tries):
    if tries is not None:
        monkeypatch.setenv("RVT_EXPECT_SESSION_TRIES", str(tries))
    # NOTE: The docstring says four tries. The implementation defaults to six.
    budget = 6 if tries is None else tries
    count = max(0, min(budget, 9))
    failures = [
        SimpleNamespace(stdout="RB 1 loc=noloc\n", stderr=""),
        SimpleNamespace(stdout="RESULT ok\n", stderr="no Revit port"),
    ]
    offline_run.responses.extend(failures[i % 2] for i in range(count))
    if budget > count:
        offline_run.responses.append(SimpleNamespace(stdout="RESULT ok\n", stderr=""))
        assert checker.run("read.py", "1", offline_run.path) == "RESULT ok\n"
        assert len(offline_run.calls) == count + 1
    else:
        with pytest.raises(SystemExit) as exc:
            checker.run("read.py", "1", offline_run.path)
        assert exc.value.code == 3
        assert "no verdict" in capsys.readouterr().out
        assert len(offline_run.calls) == count
    assert offline_run.sleeps == [90, 180, 270, 360, 450, 540, 600, 600, 600][:count]
    assert offline_run.files == {offline_run.path: offline_run.data}


@pytest.mark.parametrize("timeout", (None,) + around(43200) + EXTREMES)
def test_timeout_forwarding(monkeypatch, offline_run, timeout):
    if timeout is not None:
        monkeypatch.setenv("RVT_EXPECT_TIMEOUT", str(timeout))
    offline_run.responses.append(SimpleNamespace(stdout="RESULT ok\n", stderr=""))
    assert checker.run("read.py", "1", offline_run.path) == "RESULT ok\n"
    assert offline_run.calls == [(
        ["python3", os.path.join(checker.HERE, "read.py"), "2024", "1", offline_run.path],
        {"cwd": checker.WL, "capture_output": True, "text": True,
         "timeout": 43200 if timeout is None else timeout},
    )]


@pytest.mark.parametrize("variable", ("RVT_EXPECT_TIMEOUT", "RVT_EXPECT_SESSION_TRIES"))
def test_noninteger_environment_refused(monkeypatch, offline_run, variable):
    monkeypatch.setenv(variable, "1.5")
    with pytest.raises(ValueError, match="invalid literal for int"):
        checker.run("read.py", "1", offline_run.path)
    assert not offline_run.calls


@pytest.mark.parametrize("tool", ("ab", "abc", "abcd", "read.py"))
@pytest.mark.parametrize("has_source", (False, True))
def test_cache_key_includes_guest_source_if_present(offline_run, tool, has_source):
    # Exercise the three-character suffix removal and all four NUL separators.
    source = random.Random(348).randbytes(17) if has_source else b""
    if has_source:
        offline_run.files[os.path.join(checker.HERE, tool[:-3] + ".cs")] = source
    payload = b"\0".join((offline_run.data, tool.encode(), b"1", b"2024", source))
    cache_file = os.path.join(offline_run.cache, hashlib.sha256(payload).hexdigest() + ".txt")
    readback = "RB 1 loc=noloc\nRESULT ok\n"
    offline_run.responses.append(SimpleNamespace(stdout=readback, stderr=""))
    assert checker.run(tool, "1", offline_run.path) == readback
    assert offline_run.files[cache_file] == readback
    assert checker.run(tool, "1", offline_run.path) == readback
    assert len(offline_run.calls) == 1


@pytest.mark.parametrize("count", [count for count in around(0, 1, 2) if count >= 0])
def test_evaluate_counts(count):
    expectation = {"kind": "absent", "eid": 0}
    results = {"orig": {"loc": {0: {"loc": None}}}, "out": {"loc": {0: None}}}
    failures = [{"kind": "absent", "eid": 1}] * count
    messages = []
    assert checker.evaluate([expectation] * count + failures, results, messages.append) == (count, count)
    assert [line.split()[0] for line in messages] == ["PASS"] * count + ["FAIL"] * count


@pytest.mark.parametrize("eid", EXTREMES)
def test_cli_summary_and_exit_code(monkeypatch, capsys, offline_run, eid):
    expectation_file = "/synthetic/expect.json"
    original = offline_run.path
    output = "/synthetic/output.xrt"
    offline_run.files[output] = random.Random(349).randbytes(32)
    offline_run.files[expectation_file] = json.dumps([
        {"kind": "param", "eid": eid, "name": "P", "type": "Integer", "value": 1},
        {"kind": "absent", "eid": eid},
    ])
    for loc, param in (("loc=noloc", 0), ("missing", 1)):
        offline_run.responses.extend((
            SimpleNamespace(stdout=f"RB {eid} {loc}\nRESULT ok\n", stderr=""),
            SimpleNamespace(stdout=f"RB {eid}|P storage=Integer value={param}\nRESULT ok\n", stderr=""),
        ))
    for env in ("RVT_LOC_TOOL", "RVT_PAR_TOOL"):
        monkeypatch.delenv(env, raising=False)
    monkeypatch.setattr(checker.sys, "argv", ["checker", "2024", original, output, expectation_file])
    with pytest.raises(SystemExit) as exc:
        runpy.run_path(checker.__file__, init_globals={"open": offline_run.open_memory}, run_name="__main__")
    # Negative IDs are passed to the guest but excluded by its readback parser.
    expected_fail = 2 if eid < 0 else 0
    assert exc.value.code == int(bool(expected_fail))
    assert capsys.readouterr().out.splitlines()[-1] == (
        f"EXPECT-CHECK {{'expectations': 2, 'pass': {2 - expected_fail}, 'fail': {expected_fail}}}"
    )
    assert [args[2:] for args, _ in offline_run.calls] == [
        ["2024", str(eid), original], ["2024", f"{eid}|P", original],
        ["2024", str(eid), output], ["2024", f"{eid}|P", output],
    ]


@pytest.mark.parametrize("digits", around(4, 5, 6))
def test_diagnostic_rounding_does_not_set_verdict(digits):
    error = 1.234567 * 10**-digits
    counts, message = verdict(
        {"kind": "move", "eid": 1, "d": [0, 0, 0]},
        {"loc": [0, 0, 0]}, {"loc": [error, 0, 0]},
    )
    assert counts == ((1, 0) if digits == 7 else (0, 1))
    assert message.endswith(f"(shift {[round(error, 6), 0, 0]})")
    counts, message = verdict(
        {"kind": "rotate", "eid": 1, "deg": 0},
        {"rot": 0.0, "tf": [[1, 0, 0], [0, 1, 0], [0, 0, 1]]},
        {"rot": error, "tf": [[1, 0, error], [0, 1, 0], [0, 0, 1]]},
    )
    assert counts == ((0, 1) if digits == 3 else (1, 0))
    assert message.endswith(
        f"max basis error {error:.5f}; Location.Rotation change {round(error, 4)}))"
    )


@pytest.mark.xfail(
    strict=True, raises=OverflowError, reason="Unbounded JSON integer overflows float conversion",
)
def test_numeric_parameter_refuses_integer_outside_float_range():
    after = checker.parse_par("RB 1|P storage=Integer value=0")[(1, "P")]
    assert verdict(
        {"kind": "param", "eid": 1, "name": "P", "type": "Integer", "value": 10**309},
        after=after, parameter=True,
    )[0] == (0, 1)


@pytest.mark.xfail(
    strict=True, raises=IndexError, reason="Short source vector leaks IndexError in frame calculation",
)
def test_rotation_rejects_short_source_vector():
    before = checker.parse_loc("TF 1 X=1,0 Y=0,1,0 Z=0,0,1\nRB 1 loc=0 0 0 rotdeg=0")
    after = checker.parse_loc("TF 1 X=1,0,0 Y=0,1,0 Z=0,0,1\nRB 1 loc=0 0 0 rotdeg=0")
    assert verdict({"kind": "rotate", "eid": 1, "deg": 0}, before[1], after[1])[0] == (0, 1)


@pytest.mark.parametrize("length", around(0, 1, 6))
def test_shown_and_changed_parameter_comparisons(length):
    rng = random.Random(350)
    old = "A"
    new = "".join(rng.choice("bcdef") for _ in range(max(0, length)))
    before = checker.parse_par(f"RB 1|P storage=ElementId value=1 shown={old}")[(1, "P")]
    after = checker.parse_par(f"RB 1|P storage=ElementId value=2 shown={new}")[(1, "P")]
    assert after[3] == new
    expectation = {"kind": "param", "eid": 1, "name": "P"}
    for kind, wanted, expected in (
        ("Shown", new, (1, 0)),
        ("Shown", old, (0, 1)),
        ("Changed", new, (1, 0)),
        ("Changed", "", (1, 0)),
        ("Changed", old, (0, 1)),
    ):
        assert verdict(
            dict(expectation, type=kind, value=wanted), before, after, parameter=True,
        )[0] == expected
    assert verdict(
        dict(expectation, type="Changed", value=new), after, after, parameter=True,
    )[0] == (0, 1)
