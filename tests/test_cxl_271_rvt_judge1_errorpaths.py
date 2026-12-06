"""Offline error-path tests for the one-open judge."""

from contextlib import nullcontext
from copy import deepcopy
import hashlib
import importlib
import io
import json
from pathlib import Path
import random
import re
import sys
from types import SimpleNamespace

import pytest


@pytest.fixture
def judge(monkeypatch):
    # The module modifies sys.path at import time.
    monkeypatch.setattr(sys, "path", sys.path[:])
    module = importlib.import_module("tools.rvt_judge1")
    monkeypatch.syspath_prepend(str(Path(module.__file__).parent))
    return module


def payload(seed, size=32):
    rng = random.Random(seed)
    return bytes(rng.getrandbits(8) for _ in range(size))


def snapshot(root):
    return {
        path.relative_to(root).as_posix(): path.read_bytes()
        for path in root.rglob("*")
        if path.is_file()
    }


@pytest.fixture
def files(judge, monkeypatch, tmp_path):
    source = tmp_path / "input.xrt"
    source.write_bytes(payload(271))
    script = tmp_path / "stub.cs"
    script.write_text("// " + payload(272).hex(), encoding="ascii")
    monkeypatch.setattr(judge, "CS", str(script))
    return SimpleNamespace(root=tmp_path, source=source, before=snapshot(tmp_path))


def fault(error, message):
    def fail(*args, **kwargs):
        raise error(message)

    return fail


def oracle(*entries):
    return "RESULT ok\nCOMPARE only_original=0 only_resaved=0\nBBOXNULL 0\n" + "".join(
        f"EH {eid} {payload(seed, 4).hex()}\n" for eid, seed in entries
    )


class FakeGuest:
    def __init__(self, source):
        self.digest = hashlib.sha256(source.read_bytes()).hexdigest()
        self.jobs = []
        self.transfers = []
        self.commands = []

    def fresh(self, year):
        return 1234

    def put(self, source, destination, timeout):
        self.transfers.append(destination)

    def gssh(self, command, timeout):
        self.commands.append(command)
        if command.startswith("(Get-FileHash"):
            return self.digest
        return ""

    def run_job(self, year, port, script, tag, timeout):
        self.jobs.append(tag)
        return ""

    def get(self, source, destination, timeout):
        Path(destination).write_text(oracle((1, 273)), encoding="ascii")


def run_guest(judge, files, guest):
    return judge.guest_run(
        guest, 2024, str(files.source), [], [], "probe", files.root, tries=1, timeout=1
    )


@pytest.mark.parametrize("operation", ["checksum", "cleanup"])
def test_guest_run_swallows_oserror(judge, files, monkeypatch, operation):
    guest = FakeGuest(files.source)
    original_gssh = guest.gssh
    error = PermissionError(f"{operation} denied")
    intercepted = []

    def gssh(command, timeout):
        checking = command.startswith("(Get-FileHash")
        if checking == (operation == "checksum"):
            intercepted.append(error)
            raise error
        return original_gssh(command, timeout)

    monkeypatch.setattr(guest, "gssh", gssh)
    result = run_guest(judge, files, guest)

    assert intercepted == [error]
    assert isinstance(intercepted[0], PermissionError)
    assert f"{operation} denied" in str(intercepted[0])
    assert result == oracle((1, 273))
    assert guest.jobs == ["probe"]
    assert snapshot(files.root) == {
        **files.before, "probe_j1.txt": result.encode("ascii"),
    }


@pytest.mark.parametrize("operation", ["checksum", "cleanup"])
def test_guest_run_does_not_swallow_interrupt(judge, files, monkeypatch, operation):
    guest = FakeGuest(files.source)
    original_gssh = guest.gssh

    def gssh(command, timeout):
        if command.startswith("(Get-FileHash") == (operation == "checksum"):
            raise KeyboardInterrupt(f"{operation} interrupted")
        return original_gssh(command, timeout)

    monkeypatch.setattr(guest, "gssh", gssh)
    with pytest.raises(KeyboardInterrupt, match=f"{operation} interrupted"):
        run_guest(judge, files, guest)

    expected = files.before.copy()
    if operation == "cleanup":
        expected["probe_j1.txt"] = oracle((1, 273)).encode("ascii")
    assert snapshot(files.root) == expected


def test_guest_run_rejects_known_checksum_mismatch(judge, files, monkeypatch, capsys):
    guest = FakeGuest(files.source)
    monkeypatch.setattr(guest, "gssh", lambda *args: payload(274).hex())

    assert run_guest(judge, files, guest) is None
    assert "re-sending" in capsys.readouterr().out
    assert guest.jobs == []
    assert snapshot(files.root) == files.before


@pytest.mark.xfail(strict=True, raises=AssertionError, reason="An unverified transfer is judged")
def test_guest_run_requires_checksum_verification(judge, files, monkeypatch):
    guest = FakeGuest(files.source)
    monkeypatch.setattr(guest, "gssh", fault(OSError, "checksum unavailable"))
    # The fake upload is damaged, but the fake oracle can still open it.
    guest_copy = []

    def put(*args):
        guest_copy.append(payload(275))

    monkeypatch.setattr(guest, "put", put)
    result = run_guest(judge, files, guest)

    assert guest_copy == [payload(275)]
    after = snapshot(files.root)
    assert {name: after[name] for name in files.before} == files.before
    assert (result, guest.jobs, after) == (None, [], files.before)


@pytest.mark.xfail(strict=True, raises=AssertionError, reason="Failed download leaves a partial dump")
def test_guest_run_removes_interrupted_download(judge, files, monkeypatch):
    guest = FakeGuest(files.source)

    def get(source, destination, timeout):
        Path(destination).write_bytes(payload(276, 5))
        raise OSError("download interrupted")

    monkeypatch.setattr(guest, "get", get)
    with pytest.raises(OSError, match="download interrupted"):
        run_guest(judge, files, guest)

    after = snapshot(files.root)
    assert {name: after[name] for name in files.before} == files.before
    assert after == files.before


def test_sha_propagates_read_error(judge, files, monkeypatch):
    class Unreadable(io.BytesIO):
        def read(self, size=-1):
            raise OSError("hash read interrupted")

    stream = Unreadable(files.before["input.xrt"])
    monkeypatch.setattr(judge, "open", lambda *args: stream, raising=False)

    with pytest.raises(OSError, match="hash read interrupted"):
        judge.sha(files.source)

    assert stream.closed
    assert snapshot(files.root) == files.before


@pytest.mark.parametrize(
    ("function", "args", "error", "message"),
    [
        ("ids_for", ([{"kind": "move", "eid": "bad-id"}],), ValueError, "bad-id"),
        ("parse", ("RB 1 loc=bad-coordinate 0 0 rotdeg=-",), ValueError, "bad-coordinate"),
        ("verdict", ({}, {}, [], set()), KeyError, "raw_ok"),
        ("twin_string", ([{"kind": "rotate", "eid": 1, "deg": "bad-angle"}],),
         ValueError, "bad-angle"),
        ("classify_extra", ([1], {}, {"eh": {}}, None, {}, set()), KeyError, "1"),
    ],
)
def test_helpers_propagate_invalid_input(judge, tmp_path, function, args, error, message):
    original = deepcopy(args)
    with pytest.raises(error, match=message):
        getattr(judge, function)(*args)
    assert args == original
    assert snapshot(tmp_path) == {}


@pytest.mark.parametrize(
    ("year", "allowed", "contents", "error", "message"),
    [
        ("bad-year", "", b"[]", ValueError, "bad-year"),
        ("2024", "bad-id", b"[]", ValueError, "bad-id"),
        ("2024", "", b"[", json.JSONDecodeError, "Expecting value"),
    ],
)
def test_load_case_rejects_malformed_input(judge, files, year, allowed, contents, error, message):
    exp = files.root / "expect.json"
    exp.write_bytes(contents)
    before = snapshot(files.root)

    with pytest.raises(error, match=message):
        judge.load_case(year, files.source, files.source, exp, allowed)

    assert snapshot(files.root) == before


@pytest.fixture
def batch(judge, files, monkeypatch):
    ledger = files.root / "ledger.jsonl"
    cache = files.root / "cache"
    monkeypatch.setitem(sys.modules, "guest", SimpleNamespace(
        vmlock=nullcontext, RD="/fake-lane", down=lambda year: None,
    ))
    monkeypatch.setattr(judge, "CACHE", str(cache))
    monkeypatch.setenv("RVT_WARM", "0")
    monkeypatch.setenv("RVT_JUDGE1_NOISE", "0")
    monkeypatch.setenv("RVT_JUDGE1_EXPLAIN", "0")
    monkeypatch.setenv("RVT_JUDGE1_TWIN", "0")
    monkeypatch.setenv("RVT_JUDGE1_LEDGER", str(ledger))
    monkeypatch.setattr(judge, "guest_run", lambda *args, **kwargs: oracle((1, 273)))
    out = files.root / "output.xrt"
    out.write_bytes(payload(277))
    case = judge.load_case("2024", files.source, out, "-", "", "probe")
    cases = [case]
    before = snapshot(files.root)
    return SimpleNamespace(
        run=lambda: judge.judge_batch(cases, files.root),
        ledger=ledger, case=case, before=before, root=files.root,
    )


def assert_batch_inputs(batch, original_case):
    after = snapshot(batch.root)
    assert {name: after[name] for name in batch.before} == batch.before
    # NOTE: judge_batch adds a derived hash to the caller's case dict.
    assert batch.case == {
        **original_case,
        "osha": hashlib.sha256(batch.before["input.xrt"]).hexdigest(),
    }


@pytest.mark.parametrize("error", [PermissionError, KeyboardInterrupt])
def test_judge_batch_ledger_open_failure(judge, batch, monkeypatch, capsys, error):
    def open_file(path, *args, **kwargs):
        if Path(path) == batch.ledger:
            raise error("ledger append denied")
        return open(path, *args, **kwargs)

    original_case = deepcopy(batch.case)
    monkeypatch.setattr(judge, "open", open_file, raising=False)
    if error is KeyboardInterrupt:
        with pytest.raises(KeyboardInterrupt, match="ledger append denied"):
            batch.run()
        assert "ledger write failed" not in capsys.readouterr().out
    else:
        [(case, code, why)] = batch.run()
        assert (case, code) == (batch.case, 0)
        assert "readback exact" in why
        assert "ledger write failed ledger append denied" in capsys.readouterr().out

    assert_batch_inputs(batch, original_case)
    after = snapshot(batch.root)
    created = set(after) - batch.before.keys()
    [cached] = [name for name in created if re.fullmatch(r"cache/[0-9a-f]{24}\.txt", name)]
    assert created == {cached, "probe.verdict.txt"}
    assert after[cached] == oracle((1, 273)).encode("ascii")
    assert after["probe.verdict.txt"].splitlines()[-1].startswith(b"0 control and output open clean")


@pytest.mark.xfail(strict=True, raises=AssertionError, reason="The ledger retains an incomplete JSON record")
def test_judge_batch_preserves_ledger_on_failed_append(judge, batch, monkeypatch, capsys):
    original_ledger = ('{"name":"' + payload(278, 4).hex() + '"}\n').encode("ascii")
    batch.ledger.write_bytes(original_ledger)
    original_case = deepcopy(batch.case)

    class PartialAppend:
        def write(self, record):
            with batch.ledger.open("a", encoding="ascii") as stream:
                stream.write(record[:5])
            raise OSError("ledger append interrupted")

    def open_file(path, *args, **kwargs):
        if Path(path) == batch.ledger:
            return PartialAppend()
        return open(path, *args, **kwargs)

    monkeypatch.setattr(judge, "open", open_file, raising=False)
    [(_, code, _)] = batch.run()
    assert code == 0
    assert "ledger write failed ledger append interrupted" in capsys.readouterr().out
    assert_batch_inputs(batch, original_case)
    assert batch.ledger.read_bytes() == original_ledger


@pytest.mark.xfail(strict=True, raises=AssertionError, reason="Volatility can mask undeclared deletion")
def test_judge_batch_keeps_undeclared_deletion_failure(judge, batch, monkeypatch):
    def guest_run(guest, year, path, loc, par, tag, wd, **kwargs):
        if tag.startswith("j1c"):
            return oracle((1, 279), (2, 280))
        return oracle((1, 281))

    original_case = deepcopy(batch.case)
    monkeypatch.setattr(judge, "guest_run", guest_run)
    monkeypatch.setenv("RVT_JUDGE1_EXPLAIN", "1")

    [(_, code, why)] = batch.run()
    assert_batch_inputs(batch, original_case)
    assert code == 1 and "1 undeclared missing" in why


@pytest.mark.xfail(strict=True, raises=AssertionError, reason="Failed verdict write leaves a partial file")
def test_judge_batch_removes_incomplete_verdict(judge, batch, monkeypatch):
    verdict_path = batch.root / "probe.verdict.txt"
    original_case = deepcopy(batch.case)

    class PartialWrite:
        def write(self, record):
            verdict_path.write_text(record[:5], encoding="ascii")
            raise OSError("verdict write interrupted")

    def open_file(path, *args, **kwargs):
        if Path(path) == verdict_path:
            return PartialWrite()
        return open(path, *args, **kwargs)

    monkeypatch.setattr(judge, "open", open_file, raising=False)
    with pytest.raises(OSError, match="verdict write interrupted"):
        batch.run()

    assert_batch_inputs(batch, original_case)
    assert not batch.ledger.exists()
    assert not verdict_path.exists()
