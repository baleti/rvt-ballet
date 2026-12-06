"""Offline contract checks for the expectation checker and its text protocol."""

import hashlib
import io
import json
import random
import runpy
import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from tools import rvt_expect_check as checker


LOC_TOOL = "rvt_rotation_readback.py"
PAR_TOOL = "rvt_param_readback.py"
ORIG = "/synthetic/orig.xrt"
OUT = "/synthetic/out.xrt"
EXPECT = "/synthetic/expect.json"
CACHE = "/synthetic/cache"
READBACK = "RB 2 missing\nRESULT ok\n"


@pytest.fixture
def guest(monkeypatch):
    """Intercept project, guest source, cache, process and clock I/O."""
    rng = random.Random(152)
    files = {name: rng.randbytes(24) for name in (ORIG, OUT)}
    calls, sleeps, replies, directories = [], [], [], []

    def fake_open(path, mode="r"):
        if mode == "rb":
            return io.BytesIO(files[path])
        if mode == "w":
            assert path.startswith(CACHE + "/")
            return SimpleNamespace(write=lambda data: files.__setitem__(path, data))
        return io.StringIO(files[path])

    def fake_run(args, **kwargs):
        calls.append((args, kwargs))
        result = replies.pop(0)
        if isinstance(result, Exception):
            raise result
        stdout, stderr, returncode = result
        return subprocess.CompletedProcess(args, returncode, stdout, stderr)

    monkeypatch.setattr(checker, "open", fake_open, raising=False)
    monkeypatch.setattr(checker, "year", "2024")
    monkeypatch.setattr(checker.os.path, "exists", files.__contains__)
    monkeypatch.setattr(checker.os, "makedirs",
                        lambda path, *, exist_ok: directories.append((path, exist_ok)))
    monkeypatch.setattr(subprocess, "run", fake_run)
    monkeypatch.setattr(time, "sleep", sleeps.append)
    for name in ("RVT_EXPECT_SESSION_TRIES", "RVT_EXPECT_TIMEOUT",
                 "RVT_LOC_TOOL", "RVT_PAR_TOOL"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("RVT_EXPECT_CACHE", CACHE)
    return SimpleNamespace(files=files, open=fake_open, calls=calls, sleeps=sleeps,
                           replies=replies, directories=directories, rng=rng)


def test_run_retries_no_port_and_incomplete_result_then_reuses_success(guest):
    guest.replies.extend([
        ("no Revit port", "", 1),
        ("RESULT ok", "no Revit port", 1),
        ("RB 2 missing\n", "", 1),
        (READBACK, "", 0),
    ])
    assert checker.run(LOC_TOOL, "2", ORIG) == READBACK
    assert checker.run(LOC_TOOL, "2", ORIG) == READBACK
    assert guest.sleeps == [90, 180, 270]  # NOTE: delays increase after each failure.
    expected_args = ["python3", str(Path(checker.HERE) / LOC_TOOL), "2024", "2", ORIG]
    assert guest.calls == [
        (expected_args, dict(cwd=checker.WL, capture_output=True, text=True, timeout=43200))
    ] * 4
    assert guest.directories == [(CACHE, True)] * 2


@pytest.mark.parametrize("tries, timeout", [(None, None), (8, 17)])
def test_run_exhaustion_has_no_expectation_verdict(guest, monkeypatch, capsys, tries, timeout):
    if tries is not None:
        monkeypatch.setenv("RVT_EXPECT_SESSION_TRIES", str(tries))
        monkeypatch.setenv("RVT_EXPECT_TIMEOUT", str(timeout))
    # NOTE: the default is six attempts. The final failure sleeps too.
    count = tries or 6
    guest.replies.extend([("RB 2 missing", "", 1)] * count)
    with pytest.raises(SystemExit) as exc:
        checker.run(LOC_TOOL, "2", ORIG)
    assert exc.value.code == 3
    assert capsys.readouterr().out == (
        "INFRA no Revit port (no verdict; rerun when the VM lane is healthy)\n"
    )
    assert guest.sleeps == [min(600, i * 90) for i in range(1, count + 1)]
    assert [options["timeout"] for _, options in guest.calls] == [timeout or 43200] * count
    assert set(guest.files) == {ORIG, OUT}


def test_run_cache_key_includes_content_tool_ids_year_and_guest_source(guest, monkeypatch):
    source = str(Path(checker.HERE) / LOC_TOOL.replace(".py", ".cs"))
    guest.files[source] = guest.rng.randbytes(24)
    guest.replies.extend([(READBACK, "", 0)] * 6)
    assert checker.run(LOC_TOOL, "2,10", ORIG) == READBACK

    # NOTE: year and optional C# source also contribute to the documented key.
    fields = [guest.files[ORIG], LOC_TOOL.encode(), b"2,10", b"2024", guest.files[source]]
    key = hashlib.sha256(b"\0".join(fields)).hexdigest()
    assert guest.files[f"{CACHE}/{key}.txt"] == READBACK

    guest.files[OUT] = guest.files[ORIG]
    assert checker.run(LOC_TOOL, "2,10", OUT) == READBACK
    assert len(guest.calls) == 1
    assert checker.run(LOC_TOOL, "10,2", ORIG) == READBACK
    assert checker.run(PAR_TOOL, "2,10", ORIG) == READBACK
    monkeypatch.setattr(checker, "year", "2025")
    assert checker.run(LOC_TOOL, "2,10", ORIG) == READBACK
    guest.files[source] = guest.rng.randbytes(24)
    assert checker.run(LOC_TOOL, "2,10", ORIG) == READBACK
    guest.files[ORIG] = guest.rng.randbytes(24)
    assert checker.run(LOC_TOOL, "2,10", ORIG) == READBACK
    assert len(guest.calls) == 6


def test_run_result_without_readback_is_repeated(guest):
    # NOTE: a successful RESULT alone is returned without being cached.
    guest.replies.extend([("RESULT ok\n", "", 0), (READBACK, "", 0)])
    assert checker.run(LOC_TOOL, "2", ORIG) == "RESULT ok\n"
    assert checker.run(LOC_TOOL, "2", ORIG) == READBACK
    assert len(guest.calls) == 2
    assert guest.sleeps == []


DIAGNOSTIC = "LOG: absent RB record and no RESULT ok marker\n"


def test_run_cache_currently_treats_diagnostic_as_a_readback(guest):
    guest.replies.append((DIAGNOSTIC, "", 1))
    # NOTE: the cache accepts any stdout containing both substrings.
    assert checker.run(LOC_TOOL, "2", ORIG) == DIAGNOSTIC
    assert checker.run(LOC_TOOL, "2", ORIG) == DIAGNOSTIC
    assert len(guest.calls) == 1


@pytest.mark.xfail(strict=True, reason="Cache accepts RB and RESULT markers inside diagnostics")
def test_run_diagnostic_is_not_a_successful_readback(guest):
    guest.replies.extend([(DIAGNOSTIC, "", 1), (READBACK, "", 0)])
    actual = checker.run(LOC_TOOL, "2", ORIG)
    # NOTE: the diagnostic alone passes the current substring checks and is cached.
    assert actual == READBACK


def test_parse_loc_basis_order_and_existing_element_without_location():
    assert checker.parse_loc(
        "TF 2 X=0,1,0 Y=-1,0,0 Z=0,0,1\n"
        "RB 2 loc=-1.5 2e1 0 rotdeg=270.5\n"
        "RB 3 loc=1 2 3 rotdeg=-\n"
        "RB 4 loc=noloc\nRB 5 missing\nRESULT ok\n"
    ) == {
        2: {"loc": [-1.5, 20, 0], "rot": 270.5,
            "tf": [[0, 1, 0], [-1, 0, 0], [0, 0, 1]]},
        3: {"loc": [1, 2, 3], "rot": None, "tf": None},
        4: {"loc": None, "rot": None},
        5: None,
    }


def test_parse_loc_frame_must_precede_location_record():
    assert checker.parse_loc(
        "RB 2 loc=0 0 0 rotdeg=0\nTF 2 X=1,0,0 Y=0,1,0 Z=0,0,1"
    )[2]["tf"] is None


def test_parse_par_keeps_raw_storage_and_optional_protocol_fields():
    assert checker.parse_par(
        "RB 2|Family and Type storage=ElementId value=17 shown=Family : Type\n"
        "RB 2|Offset storage=Double value=-2.5\n"
        "RB 3|Label storage=String value= len=0 utf16=\n"
        "RB 4|Label storage=String value=placeholder len=301 utf16=LONG allx=61 sha=abc\n"
        "RB 2 missing\nRESULT ok"
    ) == {
        (2, "Family and Type"): ("ElementId", "17", None, "Family : Type", None),
        (2, "Offset"): ("Double", "-2.5", None, "", None),
        (3, "Label"): ("String", "", "", "", "0"),
        (4, "Label"): ("String", "placeholder", "LONG allx=61 sha=abc", "", "301"),
    }


def readbacks(orig_loc="", out_loc="", orig_par="", out_par=""):
    return {
        "orig": {"loc": checker.parse_loc(orig_loc), "par": checker.parse_par(orig_par)},
        "out": {"loc": checker.parse_loc(out_loc), "par": checker.parse_par(out_par)},
    }


def test_evaluate_emits_in_expectation_order_and_counts_local_ids():
    res = readbacks(
        orig_loc="RB 2 loc=noloc\nRB 3 missing\nRB 4 loc=noloc\nRB 5 loc=1 2 3 rotdeg=0",
        out_loc="RB 2 missing\nRB 3 missing\nRB 5 loc=2.5 -0.25 3.125 rotdeg=0",
    )
    expectations = [
        dict(kind="move", eid=5, d=[1.5, -2.25, 0.125]),
        dict(kind="absent", eid=3),
        dict(kind="absent", eid=2),
        dict(kind="absent", eid=4),
        dict(kind="move", eid=5, d=[1.5, -2.25, 1.5]),
        dict(kind="move", eid=4, d=[0, 0, 0]),
    ]
    lines = []
    assert checker.evaluate(expectations, res, lines.append) == (2, 4)
    assert lines == [
        "PASS move (shift [1.5, -2.25, 0.125])",
        "FAIL absent (present before, missing after (orig: missing, out: missing))",
        "PASS absent (present before, missing after (orig: present, out: missing))",
        "FAIL absent (present before, missing after (orig: present, out: present))",
        "FAIL move (shift [1.5, -2.25, 0.125])",
        "FAIL move (shift ?)",
    ]


@pytest.mark.parametrize("delta, passes", [(0.000000999, True), (0.000001, False)])
def test_move_uses_strict_tolerance_in_feet(delta, passes):
    res = readbacks("RB 2 loc=0 0 0 rotdeg=-", f"RB 2 loc=0 {delta} 0 rotdeg=-")
    assert checker.evaluate([dict(kind="move", eid=2, d=[0, 0, 0])], res) == (
        int(passes), int(not passes)
    )


@pytest.mark.parametrize("degree, passes", [(20, True), (20.002, False)])
def test_rotate_without_frame_uses_degrees_modulo_full_turn(degree, passes):
    res = readbacks("RB 2 loc=0 0 0 rotdeg=350", "RB 2 loc=0 0 0 rotdeg=10")
    assert checker.evaluate([dict(kind="rotate", eid=2, deg=degree)], res) == (
        int(passes), int(not passes)
    )


TILTED = "TF 2 X=0.6,0,0.8 Y=0,1,0 Z=-0.8,0,0.6"
TURNED = ("0,0.6,0.8", "-1,0,0", "0,-0.8,0.6")


@pytest.mark.parametrize("basis", [None, 0, 1, 2])
def test_rotate_tilted_frame_checks_each_basis_vector(basis):
    vectors = list(TURNED)
    if basis is not None:
        vectors[basis] = "0,0,1"
    a = TILTED + "\nRB 2 loc=0 0 0 rotdeg=17"
    b = "TF 2 X={} Y={} Z={}\nRB 2 loc=0 0 0 rotdeg=18".format(*vectors)
    lines = []
    assert checker.evaluate([dict(kind="rotate", eid=2, deg=90)],
                            readbacks(a, b), lines.append) == (
        (1, 0) if basis is None else (0, 1)
    )
    assert "Location.Rotation change 1.0" in lines[0]


def test_rotate_frame_allows_small_component_error():
    # NOTE: the rotated components need only agree within 0.001, with a strict bound.
    before = "TF 2 X=1,0,0 Y=0,1,0 Z=0,0,1\nRB 2 loc=0 0 0 rotdeg=-"
    for epsilon, expected in [(0.000999, (1, 0)), (0.001, (0, 1))]:
        after = before.replace("X=1,0,0", f"X=1,{epsilon},0")
        assert checker.evaluate([dict(kind="rotate", eid=2, deg=0)],
                                readbacks(before, after)) == expected


@pytest.mark.xfail(strict=True, reason="zip silently ignores missing basis components")
def test_rotate_rejects_truncated_basis_vector():
    before = TILTED + "\nRB 2 loc=0 0 0 rotdeg=-"
    after = "TF 2 X=0,0.6 Y=-1,0,0 Z=0,-0.8,0.6\nRB 2 loc=0 0 0 rotdeg=-"
    # NOTE: current comparison accepts X without its third component.
    assert checker.evaluate([dict(kind="rotate", eid=2, deg=90)],
                            readbacks(before, after)) == (0, 1)


@pytest.mark.parametrize(
    "kind, before, after, value, expected",
    [
        ("Shown", "Other", "New", {"value": "New"}, (1, 0)),
        ("Shown", "Other", "New", {"value": "17"}, (0, 1)),
        ("Shown", None, "New", {"value": "New"}, (1, 0)),
        ("Shown", "Old", None, {"value": "Old"}, (0, 1)),
        ("Changed", "Old", "New", {}, (1, 0)),
        ("Changed", "Old", "New", {"value": "New"}, (1, 0)),
        ("Changed", "Old", "New", {"value": "Other"}, (0, 1)),
        ("Changed", "New", "New", {}, (0, 1)),
        ("Changed", None, "New", {}, (0, 1)),
    ],
)
def test_type_expectations_compare_display_text(kind, before, after, value, expected):
    def line(shown, storage_value):
        if shown is None:
            return ""
        return f"RB 2|Family and Type storage=ElementId value={storage_value} shown={shown}"

    res = readbacks(orig_par=line(before, 99), out_par=line(after, 17))
    exp = dict(kind="param", eid=2, name="Family and Type", type=kind, **value)
    lines = []
    # NOTE: these parameter modes compare display text instead of API storage values.
    assert checker.evaluate([exp], res, lines.append) == expected
    if after is None:
        assert lines == ["FAIL param (not read)"]


@pytest.mark.xfail(strict=True, reason="Changed treats an explicitly empty target as omitted")
def test_changed_enforces_empty_value_when_given():
    res = readbacks(orig_par="RB 2|Family storage=ElementId value=1 shown=Old",
                    out_par="RB 2|Family storage=ElementId value=2 shown=New")
    exp = dict(kind="param", eid=2, name="Family", type="Changed", value="")
    # NOTE: the output text currently passes despite differing from the supplied value.
    assert checker.evaluate([exp], res) == (0, 1)


@pytest.mark.parametrize("storage, raw, want, expected", [
    ("Double", "0.000000999", 0, (1, 0)),
    ("Double", "0.000001", 0, (0, 1)),
    ("Double", "12.5", 99, (0, 1)),
    ("Integer", "17", 17, (1, 0)),
])
def test_numeric_parameter_uses_storage_value_with_absolute_tolerance(storage, raw, want, expected):
    # NOTE: numeric comparison is tolerant, even though the module says "exact".
    res = readbacks(out_par=f"RB 2|P storage={storage} value={raw} shown=99")
    assert checker.evaluate([dict(kind="param", eid=2, name="P", type=storage,
                                  value=want)], res) == expected


@pytest.mark.xfail(strict=True, reason="Large integer storage values collapse under float conversion")
def test_numeric_parameter_preserves_distinct_storage_integers():
    res = readbacks(out_par="RB 2|P storage=ElementId value=9007199254740993")
    exp = dict(kind="param", eid=2, name="P", type="ElementId", value=9007199254740992)
    # NOTE: both values round to the same float and the discrepancy currently passes.
    assert checker.evaluate([exp], res) == (0, 1)


@pytest.mark.parametrize("value, units, expected", [
    ("", "", (1, 0)),
    ("A\u00e9\U0001f642", "41,E9,D83D,DE42", (1, 0)),
    ("A\u00e9\U0001f642", "41,E9,1F642", (0, 1)),
    ("\u00e9", "65,301", (0, 1)),
])
def test_string_compares_ordered_utf16_code_units(value, units, expected):
    line = f"RB 2|P storage=String value=unused len={len(units.split(',')) if units else 0} utf16={units}"
    assert line.isascii()
    assert checker.evaluate([dict(kind="param", eid=2, name="P", type="String",
                                  value=value)], readbacks(out_par=line)) == expected


@pytest.mark.parametrize("reported_length, corrupt_hash, expected", [
    (300, False, (1, 0)), (301, False, (0, 1)), (300, True, (0, 1)),
])
def test_long_string_requires_length_and_utf16le_digest(reported_length, corrupt_hash, expected):
    value = "\u00e9" * 300
    digest = hashlib.sha256(value.encode("utf-16-le")).hexdigest()
    if corrupt_hash:
        digest = hashlib.sha256(value.encode("utf-8")).hexdigest()
    line = f"RB 2|P storage=String value=unused len={reported_length} utf16=LONG allx=E9 sha={digest}"
    assert line.isascii()
    assert checker.evaluate([dict(kind="param", eid=2, name="P", type="String",
                                  value=value)], readbacks(out_par=line)) == expected


@pytest.mark.xfail(strict=True, reason="LONG length comparison counts code points, not UTF-16 units")
def test_long_astral_string_accepts_utf16_unit_length():
    value = "\U0001f642" * 300
    encoded = value.encode("utf-16-le")
    digest = hashlib.sha256(encoded).hexdigest()
    line = f"RB 2|P storage=String value=unused len={len(encoded) // 2} utf16=LONG sha={digest}"
    exp = dict(kind="param", eid=2, name="P", type="String", value=value)
    # NOTE: current code rejects 600 units because Python len(value) is 300.
    assert checker.evaluate([exp], readbacks(out_par=line)) == (1, 0)


@pytest.mark.parametrize("value, code, verdict, counts", [
    (17, 0, "PASS", (4, 0)),
    (18, 1, "FAIL", (2, 2)),
])
def test_cli_reads_expectation_list_groups_sessions_and_prints_summary(
    guest, monkeypatch, capsys, value, code, verdict, counts
):
    parameter = dict(kind="param", eid=2, name="P", type="Integer", value=value)
    guest.files[EXPECT] = json.dumps([
        parameter, dict(kind="absent", eid=2), dict(kind="absent", eid=10), parameter,
    ])
    before = "RB 2 loc=noloc\nRB 10 loc=noloc\nRESULT ok\n"
    after = "RB 2 missing\nRB 10 missing\nRESULT ok\n"
    par = "RB 2|P storage=Integer value=17\nRESULT ok\n"
    guest.replies.extend([(output, "", 0) for output in (before, par, after, par)])
    monkeypatch.setattr(sys, "argv", [checker.__file__, "2024", ORIG, OUT, EXPECT])
    with pytest.raises(SystemExit) as exc:
        runpy.run_path(checker.__file__, run_name="__main__", init_globals={"open": guest.open})
    assert exc.value.code == code
    assert [args[1:] for args, _ in guest.calls] == [
        [str(Path(checker.HERE) / tool), "2024", ids, file]
        for file in (ORIG, OUT) for tool, ids in ((LOC_TOOL, "10,2"), (PAR_TOOL, "2|P"))
    ]
    lines = capsys.readouterr().out.splitlines()
    assert [line.split(" (", 1)[0] for line in lines[:-1]] == [
        verdict + " param", "PASS absent", "PASS absent", verdict + " param",
    ]
    assert lines[-1] == (
        f"EXPECT-CHECK {{'expectations': 4, 'pass': {counts[0]}, 'fail': {counts[1]}}}"
    )


@pytest.mark.parametrize("kind, session_count", [(None, 0), ("absent", 2)])
def test_cli_skips_unneeded_sessions(guest, monkeypatch, capsys, kind, session_count):
    guest.files[EXPECT] = json.dumps([] if kind is None else [dict(kind=kind, eid=2)])
    guest.replies.extend([("RB 2 loc=noloc\nRESULT ok\n", "", 0), (READBACK, "", 0)])
    monkeypatch.setattr(sys, "argv", [checker.__file__, "2024", ORIG, OUT, EXPECT])
    with pytest.raises(SystemExit) as exc:
        runpy.run_path(checker.__file__, run_name="__main__", init_globals={"open": guest.open})
    assert exc.value.code == 0
    assert len(guest.calls) == session_count
    assert all(Path(args[1]).name == LOC_TOOL for args, _ in guest.calls)
    count = int(kind is not None)
    assert capsys.readouterr().out.splitlines()[-1] == (
        f"EXPECT-CHECK {{'expectations': {count}, 'pass': {count}, 'fail': 0}}"
    )


def test_one_open_judge_uses_shared_evaluator(monkeypatch):
    monkeypatch.setattr(sys, "path", sys.path.copy())
    monkeypatch.setitem(sys.modules, "rvt_expect_check", checker)
    judge = runpy.run_path(str(Path(checker.HERE) / "rvt_judge1.py"))
    control = judge["parse"]("EH 2 abcd1234\nCOMPARE only_original=0 only_resaved=0\n"
                             "BBOXNULL 0\nRBP 2|P storage=Integer value=17\nRESULT ok")
    exp = [dict(kind="param", eid=2, name="P", type="Integer", value=18)]
    emitted = []
    assert judge["verdict"](control, control, exp, {2}, emitted.append) == (
        1, "readback: 1 of 1 expectations fail"
    )
    assert emitted == ["FAIL param (value 17)"]


def test_cli_rerun_only_repeats_failed_session(guest, monkeypatch, capsys):
    guest.files[EXPECT] = json.dumps([dict(kind="absent", eid=2)])
    guest.replies.extend([
        ("RB 2 loc=noloc\nRESULT ok\n", "", 0),
        ("RB 2 missing\n", "", 1),
        (READBACK, "", 0),
    ])
    monkeypatch.setenv("RVT_EXPECT_SESSION_TRIES", "1")
    monkeypatch.setattr(sys, "argv", [checker.__file__, "2024", ORIG, OUT, EXPECT])
    for code in (3, 0):
        with pytest.raises(SystemExit) as exc:
            runpy.run_path(checker.__file__, run_name="__main__", init_globals={"open": guest.open})
        assert exc.value.code == code
        lines = capsys.readouterr().out.splitlines()
        if code == 3:
            assert lines == ["INFRA no Revit port (no verdict; rerun when the VM lane is healthy)"]
        else:
            assert lines[0].startswith("PASS absent ")
            assert lines[1] == "EXPECT-CHECK {'expectations': 1, 'pass': 1, 'fail': 0}"
    assert [args[-1] for args, _ in guest.calls] == [ORIG, OUT, OUT]


def test_run_timeout_propagates_without_verdict(guest, capsys):
    timeout = subprocess.TimeoutExpired("synthetic guest", 43200)
    guest.replies.append(timeout)
    # NOTE: timeout is raised directly, outside the retry and exit-3 path.
    with pytest.raises(subprocess.TimeoutExpired) as exc:
        checker.run(LOC_TOOL, "2", ORIG)
    assert exc.value is timeout
    assert not guest.sleeps
    assert capsys.readouterr().out == ""


def test_long_astral_string_currently_accepts_python_code_point_length():
    value = "\U0001f642" * 300
    digest = hashlib.sha256(value.encode("utf-16-le")).hexdigest()
    line = f"RB 2|P storage=String value=unused len=300 utf16=LONG sha={digest}"
    # NOTE: the digest uses UTF-16LE, while the length check uses code points.
    exp = dict(kind="param", eid=2, name="P", type="String", value=value)
    assert checker.evaluate([exp], readbacks(out_par=line)) == (1, 0)
