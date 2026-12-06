import hashlib
import random
import socket
import subprocess
import sys
from contextlib import contextmanager
from pathlib import Path
from types import ModuleType

import pytest

from tools import rvt_judge1 as judge


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("Unexpected subprocess or network access")

    for module, names in (
        (subprocess, ("run", "Popen")),
        (socket, ("create_connection", "getaddrinfo")),
        (socket.socket, ("connect", "connect_ex")),
    ):
        for name in names:
            monkeypatch.setattr(module, name, forbidden)


@pytest.fixture
def batch(tmp_path, monkeypatch):
    rng = random.Random(22)

    def write_input(name):
        path = tmp_path / name
        path.write_bytes(bytes(rng.randrange(32, 127) for _ in range(32)))
        return str(path)

    def make_case(name, year, orig=None):
        return dict(
            year=year,
            orig=orig or write_input(name + "-control.bin"),
            out=write_input(name + "-output.bin"),
            exp=[],
            allowed=set(),
            name=name,
        )

    guest = ModuleType("guest")
    guest.RD = "/synthetic/lane/"
    events = []

    @contextmanager
    def vmlock():
        events.append("lock")
        try:
            yield
        finally:
            events.append("unlock")

    guest.vmlock = vmlock
    guest.down = lambda year: events.append(("down", year))
    monkeypatch.setitem(sys.modules, "guest", guest)
    monkeypatch.setattr(judge, "CS", write_input("script.txt"))
    monkeypatch.setattr(judge, "CACHE", str(tmp_path / "cache"))
    monkeypatch.setenv("RVT_JUDGE1_LEDGER", str(tmp_path / "ledger.jsonl"))
    monkeypatch.setenv("RVT_WARM", "1")
    for option in ("NOISE", "EXPLAIN", "TWIN", "TWIN_FORCE"):
        monkeypatch.setenv("RVT_JUDGE1_" + option, "0")
    return make_case, guest, events, tmp_path / "work"


def dump(seed=22, *, count=1, bbox=0):
    rng = random.Random(seed)
    hashes = "".join(f"EH {eid} {rng.getrandbits(32):08x}\n" for eid in range(1, count + 1))
    return f"RESULT ok\nCOMPARE only_original=0 only_resaved=0\nBBOXNULL {bbox}\n{hashes}"


def test_batch_keeps_verdicts_in_input_order_after_an_output_timeout(batch, monkeypatch):
    make_case, guest, events, wd = batch
    first = make_case("z-pass", 2025)
    timeout = make_case("a-timeout", 2025, first["orig"])
    last = make_case("m-fail", 2024)
    cases = [first, timeout, last]
    outputs = {
        first["orig"]: dump(),
        last["orig"]: dump(),
        first["out"]: dump(),
        timeout["out"]: None,
        last["out"]: dump(bbox=1),
    }

    def fake_guest_run(guest_arg, year, path, loc, par, tag, workdir, tries=3):
        assert guest_arg is guest
        assert events[0] == "lock"
        assert workdir == wd
        assert tries == 3
        events.append(path)
        return outputs.pop(path)

    monkeypatch.setattr(judge, "guest_run", fake_guest_run)
    result = judge.judge_batch(cases, wd)

    assert [case["name"] for case, _, _ in result] == ["z-pass", "a-timeout", "m-fail"]
    assert [code for _, code, _ in result] == [0, 3, 1]
    assert result[1][2] == "INFRA no Revit output for the output file"
    assert "null bounding box" in result[2][2]
    assert not outputs
    assert events == [
        "lock", last["orig"], first["orig"], first["out"], timeout["out"], last["out"],
        ("down", 2024), ("down", 2025), "unlock",
    ]
    # NOTE: judge_batch retains its caller-owned work directory and completed reports.
    assert sorted(path.name for path in wd.iterdir()) == [
        "m-fail.verdict.txt", "z-pass.verdict.txt",
    ]
    for case, code, why in (result[0], result[2]):
        report = wd / (case["name"] + ".verdict.txt")
        assert report.read_text().splitlines()[-1] == f"{code} {why}"


@pytest.mark.parametrize("recover", [True, False], ids=["recovers", "exhausted"])
def test_batch_guest_retries_missing_timeout_output(batch, monkeypatch, recover):
    make_case, guest, events, wd = batch
    case = make_case("retry", 2025)
    attempts = []
    output_attempts = []
    current = {}

    def put(src, dst, timeout):
        current["src"] = src

    def gssh(command, timeout):
        if command.startswith("(Get-FileHash"):
            with open(current["src"], "rb") as source:
                return hashlib.sha256(source.read()).hexdigest()
        assert command.startswith("Remove-Item ")
        events.append("guest cleanup")

    def run_job(year, port, script, tag, timeout):
        assert timeout == 17
        attempts.append(current["src"])
        if current["src"] == case["out"]:
            output_attempts.append(tag)
            if len(output_attempts) == 1:
                (wd / f"{tag}_j1.txt").write_text(dump())
            if not recover or len(output_attempts) < 3:
                return "Synthetic job timed out"
        return ""

    def get(remote, local, timeout):
        path = Path(local)
        assert not path.exists()
        ready = current["src"] == case["orig"] or (recover and len(output_attempts) == 3)
        if ready:
            path.write_text(dump())

    guest.fresh = lambda year: 1234
    guest.put = put
    guest.gssh = gssh
    guest.run_job = run_job
    guest.get = get
    monkeypatch.setenv("RVT_JUDGE1_TIMEOUT", "17")

    _, code, why = judge.judge_batch([case], wd)[0]

    assert attempts == [case["orig"], case["out"], case["out"], case["out"]]
    assert len(set(output_attempts)) == 1
    assert events.count("guest cleanup") == 4
    assert events.count(("down", 2025)) == (3 if recover else 4)
    assert events[-2:] == [("down", 2025), "unlock"]
    assert code == (0 if recover else 3)
    if not recover:
        assert why == "INFRA no Revit output for the output file"
    # NOTE: local guest logs remain available for diagnosis in the caller's directory.
    tag, = set(output_attempts)
    assert sorted(path.name for path in wd.glob("*_console*.txt")) == [
        f"{tag}_console{k}.txt" for k in range(2 if recover else 3)
    ]
    assert (wd / f"{tag}_j1.txt").exists() is recover


@pytest.mark.xfail(
    strict=True,
    reason="Explain can turn a FAIL into a PASS despite an undeclared missing element",
)
def test_batch_explain_keeps_failure_for_undeclared_missing_element(batch, monkeypatch):
    make_case, _, _, wd = batch
    case = make_case("missing-element", 2025)
    monkeypatch.setenv("RVT_JUDGE1_EXPLAIN", "1")
    outputs = {
        "j1c": dump(count=2),
        "j1o": dump(seed=23),
        "j1x": dump(seed=23, count=2),
        "j1y": dump(seed=23),
    }

    def fake_guest_run(guest, year, path, loc, par, tag, workdir, *, ed=()):
        if tag.startswith(("j1x", "j1y")):
            assert ed == [1]
        return outputs.pop(tag[:3])

    monkeypatch.setattr(judge, "guest_run", fake_guest_run)
    _, code, why = judge.judge_batch([case], wd)[0]

    assert not outputs
    assert code == 1, why
    assert "1 undeclared missing" in why
