import hashlib
import io
from pathlib import Path
import random
import subprocess
import time
from unittest.mock import Mock

import pytest

from tools import rvt_expect_check as check


PROJECT = "/synthetic/model.xrt"
TOOL = "readback.py"
CACHE = Path("/synthetic/cache")
READBACK = "RB 7 missing\nRESULT ok\n"


@pytest.fixture
def session(monkeypatch):
    rng = random.Random(151)
    files = {PROJECT: rng.randbytes(32)}
    directories = Mock()
    launch = Mock()
    sleep = Mock()

    def open_memory(path, mode="r"):
        if mode == "w":
            writer = Mock()
            writer.write.side_effect = lambda value: files.__setitem__(path, value)
            return writer
        if path not in files:
            raise FileNotFoundError(path)
        return io.BytesIO(files[path]) if mode == "rb" else io.StringIO(files[path])

    monkeypatch.setattr(check, "open", open_memory, raising=False)
    monkeypatch.setattr(check.os.path, "exists", files.__contains__)
    monkeypatch.setattr(check.os, "makedirs", directories)
    monkeypatch.setattr(check.subprocess, "run", launch)
    monkeypatch.setattr(time, "sleep", sleep)
    monkeypatch.setattr(check, "year", "2025")
    monkeypatch.setenv("RVT_EXPECT_CACHE", str(CACHE))
    monkeypatch.delenv("RVT_EXPECT_SESSION_TRIES", raising=False)
    monkeypatch.delenv("RVT_EXPECT_TIMEOUT", raising=False)
    return files, launch, sleep, directories


def test_run_caches_readback_by_contents_and_request(session):
    files, launch, sleep, directories = session
    script = str(Path(check.HERE) / "readback.cs")
    files[script] = random.Random(152).randbytes(16)
    launch.return_value = subprocess.CompletedProcess([], 0, READBACK, "")
    result = check.run(TOOL, "7", PROJECT)
    assert type(result) is str
    assert result == READBACK

    key = hashlib.sha256(
        b"\0".join((files[PROJECT], b"readback.py", b"7", b"2025", files[script]))
    ).hexdigest()
    assert files[str(CACHE / (key + ".txt"))] == READBACK
    alias = "/synthetic/copy.xrt"
    files[alias] = files[PROJECT]
    assert check.run(TOOL, "7", alias) == READBACK
    launch.assert_called_once_with(
        ["python3", str(Path(check.HERE) / TOOL), "2025", "7", PROJECT],
        cwd=check.WL, capture_output=True, text=True, timeout=43200,
    )
    assert directories.call_count == 2
    directories.assert_called_with(str(CACHE), exist_ok=True)
    sleep.assert_not_called()


def test_run_retries_no_port_and_incomplete_output(session, monkeypatch):
    files, launch, sleep, _ = session
    monkeypatch.setenv("RVT_EXPECT_SESSION_TRIES", "3")
    monkeypatch.setenv("RVT_EXPECT_TIMEOUT", "12")
    launch.side_effect = [
        subprocess.CompletedProcess([], 1, READBACK, "no Revit port"),
        subprocess.CompletedProcess([], 1, "RB 7 missing\n", ""),
        subprocess.CompletedProcess([], 0, READBACK, ""),
    ]
    assert check.run(TOOL, "7", PROJECT) == READBACK
    assert [call.args[0] for call in sleep.call_args_list] == [90, 180]
    assert [call.kwargs["timeout"] for call in launch.call_args_list] == [12] * 3
    assert list(files.values()).count(READBACK) == 1


def test_run_returns_but_does_not_cache_success_without_readback(session):
    files, launch, sleep, _ = session
    launch.return_value = subprocess.CompletedProcess([], 0, "RESULT ok\n", "")
    assert check.run(TOOL, "", PROJECT) == "RESULT ok\n"
    assert check.run(TOOL, "", PROJECT) == "RESULT ok\n"
    assert launch.call_count == 2
    assert set(files) == {PROJECT}
    sleep.assert_not_called()


def test_run_default_exhaustion(session, capsys):
    files, launch, sleep, _ = session
    launch.return_value = subprocess.CompletedProcess([], 1, "", "no Revit port")
    with pytest.raises(SystemExit, match="3") as raised:
        check.run(TOOL, "7", PROJECT)
    assert raised.value.code == 3
    # NOTE: The docstring says four tries. The default is six, with a sleep
    # after the final failure before reporting exhaustion.
    assert launch.call_count == 6
    assert [call.args[0] for call in sleep.call_args_list] == [90, 180, 270, 360, 450, 540]
    assert "INFRA no Revit port (no verdict" in capsys.readouterr().out
    assert set(files) == {PROJECT}


def test_run_missing_input_raises_before_launch(session):
    _, launch, sleep, _ = session
    with pytest.raises(FileNotFoundError, match="missing.xrt"):
        check.run(TOOL, "7", "/synthetic/missing.xrt")
    launch.assert_not_called()
    sleep.assert_not_called()


def test_run_propagates_subprocess_timeout(session):
    files, launch, sleep, _ = session
    launch.side_effect = subprocess.TimeoutExpired(["python3", TOOL], 43200)
    with pytest.raises(subprocess.TimeoutExpired, match="timed out") as raised:
        check.run(TOOL, "7", PROJECT)
    assert raised.value.timeout == 43200
    launch.assert_called_once()
    sleep.assert_not_called()
    assert set(files) == {PROJECT}


def test_parse_loc_coordinates_and_transform():
    result = check.parse_loc(
        "TF 7 X=1,0,0 Y=0,1,0 Z=0,0,1\r\n"
        "RB 7 loc=-2.5 0 3e-2 rotdeg=-90\r\n"
        "RESULT ok"
    )
    assert type(result) is dict
    assert result == {
        7: {
            "loc": [-2.5, 0.0, 0.03],
            "rot": -90.0,
            "tf": [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]],
        },
    }
    assert type(next(iter(result))) is int
    assert type(result[7]["rot"]) is float
    assert all(type(value) is float for value in result[7]["loc"])
    assert all(type(value) is float for axis in result[7]["tf"] for value in axis)


def test_parse_loc_distinguishes_missing_location_and_rotation():
    assert check.parse_loc(
        "RB 0 loc=noloc\nRB 1 missing\nRB 2 loc=0 0 0 rotdeg=-"
    ) == {
        0: {"loc": None, "rot": None},
        1: None,
        2: {"loc": [0.0, 0.0, 0.0], "rot": None, "tf": None},
    }


def test_parse_loc_later_transform_does_not_update_location():
    # NOTE: A transform only attaches when it precedes the location line.
    assert check.parse_loc(
        "RB 7 loc=0 0 0 rotdeg=0\nTF 7 X=1,0,0 Y=0,1,0 Z=0,0,1"
    ) == {7: {"loc": [0.0, 0.0, 0.0], "rot": 0.0, "tf": None}}


@pytest.mark.parametrize("text", ["", "RESULT ok\nRB invalid loc=0 0 0 rotdeg=0"])
def test_parse_loc_no_matching_records(text):
    assert check.parse_loc(text) == {}


def test_parse_loc_malformed_number_raises():
    with pytest.raises(ValueError, match="could not convert string to float"):
        check.parse_loc("RB 7 loc=oops 0 0 rotdeg=0")


def test_parse_par_plain_and_displayed_fields():
    result = check.parse_par(
        "RB 007|Family and Type storage=ElementId value=003 shown=Wide Type\n"
        "RB 8|Count storage=Integer value=0"
    )
    assert type(result) is dict
    assert result == {
        (7, "Family and Type"): ("ElementId", "003", None, "Wide Type", None),
        (8, "Count"): ("Integer", "0", None, "", None),
    }
    assert all(type(key) is tuple and type(key[0]) is int for key in result)
    assert all(type(record) is tuple for record in result.values())
    assert type(result[8, "Count"][1]) is str


def test_parse_par_utf16_suffix_and_empty_string():
    assert check.parse_par(
        "RB 0|Empty storage=String value= shown= len=0 utf16=\n"
        "RB 1|Label storage=String value=? shown=? len=3 utf16=LONG allx=41 sha=abcdef"
    ) == {
        (0, "Empty"): ("String", "", "", "", "0"),
        (1, "Label"): ("String", "?", "LONG allx=41 sha=abcdef", "?", "3"),
    }


def test_parse_par_last_duplicate_wins_and_malformed_line_is_ignored():
    assert check.parse_par(
        "RB 7|Count storage=Integer value=2\n"
        "RB 7|Count storage=Integer value=3\n"
        "RB 7|Count storage=Integer"
    ) == {(7, "Count"): ("Integer", "3", None, "", None)}


def test_parse_par_empty_input():
    assert check.parse_par("") == {}


def test_parse_par_non_text_raises():
    with pytest.raises(TypeError, match="string pattern on a bytes-like object"):
        check.parse_par(random.Random(153).randbytes(16))


def readbacks(orig_loc="", out_loc="", orig_par="", out_par=""):
    return {
        "orig": {"loc": check.parse_loc(orig_loc), "par": check.parse_par(orig_par)},
        "out": {"loc": check.parse_loc(out_loc), "par": check.parse_par(out_par)},
    }


def test_evaluate_absence_and_move_tolerance():
    res = readbacks(
        orig_loc="RB 1 loc=noloc\nRB 2 loc=noloc\nRB 3 loc=0 0 0 rotdeg=-",
        out_loc="RB 1 missing\nRB 3 loc=0.000001 0 0 rotdeg=-",
    )
    exp = [
        {"kind": "absent", "eid": 1},
        {"kind": "absent", "eid": 2},
        {"kind": "move", "eid": 3, "d": [0.000001, 0, 0]},
        {"kind": "move", "eid": 3, "d": [0, 0, 0]},
    ]
    lines = []
    result = check.evaluate(exp, res, lines.append)
    assert type(result) is tuple
    assert all(type(count) is int for count in result)
    assert result == (2, 2)
    # NOTE: The absence verdict correctly fails for an unread output ID,
    # but the diagnostic labels it present.
    assert lines == [
        "PASS absent (present before, missing after (orig: present, out: missing))",
        "FAIL absent (present before, missing after (orig: present, out: present))",
        "PASS move (shift [1e-06, 0.0, 0.0])",
        "FAIL move (shift [1e-06, 0.0, 0.0])",
    ]


def test_evaluate_rotation_wraps_angles_and_prefers_frame():
    res = readbacks(
        orig_loc=(
            "RB 1 loc=0 0 0 rotdeg=350\n"
            "TF 2 X=1,0,0 Y=0,1,0 Z=0,0,1\nRB 2 loc=0 0 0 rotdeg=-"
        ),
        out_loc=(
            "RB 1 loc=0 0 0 rotdeg=10\n"
            "TF 2 X=0,1,0 Y=-1,0,0 Z=0,0,1\nRB 2 loc=0 0 0 rotdeg=-"
        ),
    )
    exp = [
        {"kind": "rotate", "eid": 1, "deg": 20},
        {"kind": "rotate", "eid": 2, "deg": 90},
    ]
    lines = []
    assert check.evaluate(exp, res, lines.append) == (2, 0)
    assert lines == [
        "PASS rotate (rotation change -340.0)",
        "PASS rotate (frame rotated 90 deg about Z (max basis error 0.00000; "
        "Location.Rotation change ?))",
    ]


def test_evaluate_parameter_storage_display_and_utf16():
    long_value = "A" * 256
    digest = hashlib.sha256(long_value.encode("utf-16-le")).hexdigest()
    res = readbacks(
        orig_par="RB 7|Type storage=ElementId value=1 shown=Before",
        out_par=(
            "RB 7|Type storage=ElementId value=2 shown=After\n"
            "RB 7|Number storage=Double value=0.000001\n"
            "RB 7|Near storage=Double value=0.0000005\n"
            "RB 7|Short storage=String value=? len=3 utf16=41,D83D,DE00\n"
            f"RB 7|Long storage=String value=? len=256 utf16=LONG sha={digest}"
        ),
    )
    exp = [
        {"kind": "param", "eid": 7, "name": name, "type": kind, "value": value}
        for name, kind, value in [
            ("Type", "Changed", "After"),
            ("Type", "Shown", "Before"),
            ("Number", "Double", 0),
            ("Near", "Double", 0),
            ("Short", "String", "A\U0001F600"),
            ("Long", "String", long_value),
            ("Unread", "Integer", 0),
        ]
    ]
    lines = []
    # NOTE: Numeric parameters use a strict 1e-6 tolerance despite the
    # module docstring describing parameter comparisons as exact.
    assert check.evaluate(exp, res, lines.append) == (4, 3)
    assert lines == [
        "PASS param (shown 'Before' -> 'After')",
        "FAIL param (shown 'After')",
        "FAIL param (value 0.000001)",
        "PASS param (value 0.0000005)",
        "PASS param (utf16 41,D83D,DE00)",
        f"PASS param (long value: len 256, sha256(UTF-16) match True; "
        f"guest G sha={digest} want {digest})",
        "FAIL param (not read)",
    ]


def test_evaluate_empty_expectations_never_reads_results_or_emits():
    emit = Mock()
    assert check.evaluate([], {}, emit) == (0, 0)
    emit.assert_not_called()


def test_evaluate_invalid_numeric_storage_raises_without_emitting():
    res = readbacks(out_par="RB 7|Count storage=Integer value=oops")
    exp = [{"kind": "param", "eid": 7, "name": "Count", "type": "Integer", "value": 1}]
    emit = Mock()
    with pytest.raises(ValueError, match="could not convert string to float"):
        check.evaluate(exp, res, emit)
    emit.assert_not_called()


@pytest.mark.xfail(strict=True, reason="Rotation comparison accepts incomplete basis vectors")
def test_evaluate_rejects_truncated_output_basis():
    # NOTE: zip drops the missing Y and Z components, producing a false PASS.
    res = readbacks(
        orig_loc="TF 7 X=1,0,0 Y=0,1,0 Z=0,0,1\nRB 7 loc=0 0 0 rotdeg=0",
        out_loc="TF 7 X=1 Y=0 Z=0\nRB 7 loc=0 0 0 rotdeg=90",
    )
    exp = [{"kind": "rotate", "eid": 7, "deg": 0}]
    assert check.evaluate(exp, res, Mock()) == (0, 1)
