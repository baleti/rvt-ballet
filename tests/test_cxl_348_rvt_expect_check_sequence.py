"""Offline sequences for the expectation checker and its readback cache."""

import copy
import gc
import os
import random
import subprocess
import sys
import time
from pathlib import Path

import pytest

from tools import rvt_expect_check as checker


TOOL = "synthetic_readback.py"


def random_bytes(rng):
    return bytes(rng.randrange(256) for _ in range(24))


def module_state():
    return (
        checker.year,
        {
            name: copy.deepcopy(value)
            for name, value in vars(checker).items()
            if not name.startswith("__") and isinstance(value, (dict, list, set, bytearray))
        },
    )


@pytest.fixture
def synthetic_vm(tmp_path, monkeypatch):
    monkeypatch.setattr(checker, "HERE", str(tmp_path))
    monkeypatch.setattr(checker, "WL", str(tmp_path))
    monkeypatch.setattr(checker, "year", "2025")
    monkeypatch.setenv("RVT_EXPECT_CACHE", str(tmp_path / "cache"))
    monkeypatch.setenv("RVT_EXPECT_TIMEOUT", "17")
    monkeypatch.setenv("RVT_EXPECT_SESSION_TRIES", "2")
    delays = []
    monkeypatch.setattr(time, "sleep", delays.append)
    return delays


def completed(stdout="", stderr=""):
    return subprocess.CompletedProcess([], 0, stdout, stderr)


@pytest.mark.parametrize("seed", [348, 349])
def test_readback_cache_sequence(seed, tmp_path, monkeypatch, synthetic_vm, capsys):
    rng = random.Random(seed)
    source = tmp_path / "input.xrt"
    companion = tmp_path / "synthetic_readback.cs"
    payloads = [random_bytes(rng) for _ in range(2)]
    revisions = [random_bytes(rng) for _ in range(2)]
    caches = [tmp_path / "cache", tmp_path / "other-cache"]
    model = {}
    calls = []
    responses = []

    def fake_run(args, **kwargs):
        calls.append((args, kwargs))
        response = responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return response

    monkeypatch.setattr(subprocess, "run", fake_run)
    # Isolate each cache input once, then revisit configurations in random order.
    configs = [(0, 0, 0, 0, 0)]
    configs += [tuple(int(i == axis) for i in range(5)) for axis in range(5)]
    actions = [(key, "ok") for key in configs] * 2
    rng.shuffle(actions)
    midpoint = rng.randrange(3, 9)
    actions[midpoint:midpoint] = [
        (configs[0], "retry"),
        (configs[1], "exit"),
        (configs[1], "timeout"),
        (configs[1], "empty"),
        (configs[1], "ok"),
    ]

    for key, mode in actions:
        cache, data, revision, newer, selection = key
        directory = caches[cache]
        source.write_bytes(payloads[data])
        companion.write_bytes(revisions[revision])
        monkeypatch.setattr(checker, "year", str(2025 + newer))
        monkeypatch.setenv("RVT_EXPECT_CACHE", str(directory))
        ids = ("11", "11,22")[selection]
        if mode == "exit":
            monkeypatch.delenv("RVT_EXPECT_SESSION_TRIES")
        else:
            monkeypatch.setenv("RVT_EXPECT_SESSION_TRIES", "2")
        if mode in {"retry", "exit"}:
            for entry in directory.glob("*.txt"):
                entry.unlink()
            model = {k: value for k, value in model.items() if k[0] != cache}

        for _ in range(2):
            calls.clear()
            synthetic_vm.clear()
            stdout = "RB 11 loc=%d 0 0 rotdeg=-\nRESULT ok\n" % rng.randrange(1000)
            delays = []
            if key in model:
                expected = model[key]
            elif mode == "exit":
                # NOTE: The docstring says four tries by default. The code uses six.
                responses.extend(
                    [completed(stderr="no Revit port"), completed("crashed")] * 3
                )
                delays = [90, 180, 270, 360, 450, 540]
            elif mode == "timeout":
                responses.append(subprocess.TimeoutExpired(TOOL, 17))
            elif mode == "empty":
                expected = "RESULT ok\n"
                responses.append(completed(expected))
            else:
                if mode == "retry":
                    responses.append(completed("crashed"))
                    delays = [90]
                responses.append(completed(stdout))
                expected = model[key] = stdout

            expected_calls = len(responses)
            state = module_state()
            if mode == "exit":
                with pytest.raises(SystemExit) as exc:
                    checker.run(TOOL, ids, str(source))
                assert exc.value.code == 3
                assert capsys.readouterr().out.startswith("INFRA no Revit port")
            elif mode == "timeout":
                with pytest.raises(subprocess.TimeoutExpired):
                    checker.run(TOOL, ids, str(source))
            else:
                assert checker.run(TOOL, ids, str(source)) == expected
            assert module_state() == state
            assert not responses
            assert synthetic_vm == delays
            assert calls == [
                (
                    ["python3", str(tmp_path / TOOL), str(2025 + newer), ids, str(source)],
                    dict(cwd=str(tmp_path), capture_output=True, text=True, timeout=17),
                )
            ] * expected_calls
            assert len(list(directory.glob("*.txt"))) == sum(k[0] == cache for k in model)


def test_parse_and_evaluate_sequence():
    rng = random.Random(350)
    state = module_state()
    orig, out, expectations, verdicts = [], [], [], []
    for step in range(24):
        if step % 6 == 0:
            orig, out, expectations, verdicts = [], [], [], []
        eid = rng.randrange(1, 10000)
        while any(e["eid"] == eid for e in expectations):
            eid = rng.randrange(1, 10000)
        kind = ("move", "rotate", "absent", "param")[step % 4]
        matches = rng.choice([True, False])
        e = dict(kind=kind, eid=eid)
        start = rng.randrange(-20, 21)
        if kind == "move":
            shift = rng.randrange(-10, 11)
            e["d"] = [shift, 0, 0]
            orig.append("RB %d loc=%d 0 0 rotdeg=-" % (eid, start))
            out.append("RB %d loc=%d 0 0 rotdeg=-" % (eid, start + shift + (not matches)))
        elif kind == "rotate":
            e["deg"] = 90
            orig.append("RB %d loc=0 0 0 rotdeg=%d" % (eid, start))
            out.append("RB %d loc=0 0 0 rotdeg=%d" % (eid, start - 270 + (not matches)))
        elif kind == "absent":
            orig.append("RB %d loc=noloc" % eid)
            out.append("RB %d %s" % (eid, "missing" if matches else "loc=noloc"))
        else:
            value = chr(0x10000 + rng.randrange(1024))
            e.update(name="Label", type="String", value=value)
            actual = value if matches else chr(ord(value) + 1)
            raw = actual.encode("utf-16-le")
            units = ",".join("%X" % int.from_bytes(raw[i:i + 2], "little") for i in (0, 2))
            out.append("RB %d|Label storage=String value= len=2 utf16=%s" % (eid, units))
        expectations.append(e)
        verdicts.append(("PASS" if matches else "FAIL", kind))

        def replay():
            return {
                side: dict(loc=checker.parse_loc("\n".join(lines)),
                           par=checker.parse_par("\n".join(lines)))
                for side, lines in (("orig", orig), ("out", out))
            }

        with pytest.raises(ValueError):
            checker.parse_loc("RB %d loc=bad 0 0 rotdeg=-" % eid)
        result = replay()
        original = copy.deepcopy((expectations, result))
        outputs = []
        for _ in range(2):
            lines = []
            assert checker.evaluate(expectations, result, emit=lines.append) == (
                sum(status == "PASS" for status, _ in verdicts),
                sum(status == "FAIL" for status, _ in verdicts),
            )
            assert [tuple(line.split()[:2]) for line in lines] == verdicts
            outputs.append(lines)
        assert outputs[0] == outputs[1]
        assert (expectations, result) == original
        result["out"]["loc"].clear()
        result["out"]["par"].clear()
        assert replay() == original[1]
        assert module_state() == state


@pytest.mark.skipif(sys.platform != "linux", reason="requires Linux /proc/self/fd")
def test_readback_sequence_does_not_leak_file_descriptors(tmp_path, monkeypatch, synthetic_vm):
    rng = random.Random(351)
    source = tmp_path / "input.xrt"
    source.write_bytes(random_bytes(rng))
    (tmp_path / "synthetic_readback.cs").write_bytes(random_bytes(rng))
    stdout = "RB 11 missing\nRESULT ok\n"
    monkeypatch.setattr(subprocess, "run", lambda *args, **kwargs: completed(stdout))
    fd_path = Path("/proc/self/fd")
    if not fd_path.is_dir():
        pytest.skip("/proc/self/fd is unavailable")
    gc.collect()
    before = len(list(fd_path.iterdir()))
    for step in range(24):
        if step % 6 == 0:
            for entry in (tmp_path / "cache").glob("*.txt"):
                entry.unlink()
        ids = str(rng.choice([11, 22]))
        assert checker.run(TOOL, ids, str(source)) == stdout
    assert len(list(fd_path.iterdir())) == before


@pytest.mark.xfail(strict=True, raises=AssertionError, reason="A diagnostic mentioning RB poisons the cache")
def test_diagnostic_is_not_cached_as_readback(tmp_path, monkeypatch, synthetic_vm):
    source = tmp_path / "input.xrt"
    source.write_bytes(random_bytes(random.Random(352)))
    diagnostic = "INFO No RB lines produced\nRESULT ok\n"
    actual = "RB 11 missing\nRESULT ok\n"
    responses = iter([completed(diagnostic), completed(actual)])
    monkeypatch.setattr(subprocess, "run", lambda *args, **kwargs: next(responses))
    assert checker.run(TOOL, "11", str(source)) == diagnostic
    assert checker.run(TOOL, "11", str(source)) == actual


@pytest.mark.xfail(strict=True, raises=AssertionError, reason="Rotation comparison accepts a truncated basis vector")
def test_rotation_rejects_truncated_basis():
    orig = checker.parse_loc("TF 11 X=1,0,0 Y=0,1,0 Z=0,0,1\nRB 11 loc=0 0 0 rotdeg=-")
    out = checker.parse_loc("TF 11 X=0,1,0 Y=-1,0,0 Z=0,0\nRB 11 loc=0 0 0 rotdeg=-")
    res = {"orig": {"loc": orig}, "out": {"loc": out}}
    assert checker.evaluate([dict(kind="rotate", eid=11, deg=90)], res) == (0, 1)
