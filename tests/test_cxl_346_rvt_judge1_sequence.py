"""Offline state-machine tests for the judge, with synthetic Revit transcripts."""

from contextlib import contextmanager
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import random
import sys
from types import SimpleNamespace

import pytest


CLEAN = "RESULT ok\nCOMPARE only_original=0 only_resaved=0\nBBOXNULL 0\n"
SOURCE = Path(__file__).resolve().parents[1] / "tools" / "rvt_judge1.py"


@pytest.fixture
def judge(monkeypatch, tmp_path):
    monkeypatch.setenv("RVT_JUDGE1_CACHE", str(tmp_path / "cache"))
    monkeypatch.setenv("RVT_JUDGE1_LEDGER", str(tmp_path / "ledger"))
    for name in ("RVT_JUDGE1_NOISE", "RVT_JUDGE1_EXPLAIN", "RVT_JUDGE1_TWIN",
                 "RVT_JUDGE1_TWIN_FORCE", "RVT_WARM"):
        monkeypatch.setenv(name, "0")
    monkeypatch.setenv("RVT_AGENT", "sequence")
    monkeypatch.setattr(sys, "path", sys.path[:])
    spec = importlib.util.spec_from_file_location("rvt_judge1_under_test", SOURCE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.setattr(module, "time", SimpleNamespace(
        time=lambda: 0, strftime=lambda _: "2026-01-01 00:00:00",
        sleep=lambda _: pytest.fail("unexpected real retry delay"),
    ))
    return module


def container_sizes(module):
    return {name: len(value) for name, value in vars(module).items()
            if not name.startswith("__") and isinstance(value, (list, dict, set, tuple))}


def dump(element, fingerprint):
    return CLEAN + f"EH {element} {fingerprint}\n"


class Lane:
    RD = "/synthetic/lane"

    def __init__(self):
        self.locked = False
        self.entries = 0
        self.exits = 0
        self.shutdowns = []

    @contextmanager
    def vmlock(self):
        assert not self.locked
        self.locked = True
        self.entries += 1
        try:
            yield
        finally:
            self.locked = False
            self.exits += 1

    def down(self, year):
        assert self.locked
        self.shutdowns.append(year)


def batch_setup(judge, monkeypatch, tmp_path, rng):
    lane = Lane()
    monkeypatch.setitem(sys.modules, "guest", lane)
    script = tmp_path / "script"
    script.write_bytes(rng.randbytes(32))
    monkeypatch.setattr(judge, "CS", str(script))
    original, output = tmp_path / "original.bin", tmp_path / "output.bin"
    original.write_bytes(rng.randbytes(32))
    output.write_bytes(rng.randbytes(32))
    return lane, dict(year=2024, orig=str(original), out=str(output),
                      exp=[], allowed=set(), name="synthetic")


def run_batch_sequence(judge, monkeypatch, tmp_path, seed):
    rng = random.Random(seed)
    lane, template = batch_setup(judge, monkeypatch, tmp_path, rng)
    wd = tmp_path / "work"
    cache = Path(judge.CACHE)
    ledger = tmp_path / "ledger"
    script = Path(judge.CS)
    original = Path(template["orig"])
    element = rng.randrange(10, 100)
    clean = dump(element, f"{rng.getrandbits(32):08x}")
    dirty = clean + "DIALOG Unexpected\n"
    cache_model, noise_model = set(), set()
    ledger_model = []
    calls = []
    settings = (2024, False, "clean", 1)
    previous = None

    def readback(guest, year, path, loc, par, tag, workdir):
        assert guest is lane and guest.locked
        role = tag[2]
        calls.append((role, year, path, tuple(loc), tuple(par)))
        status = active[2]
        if role == "c" and status == "missing_control":
            return None
        if role == "o":
            return {"missing_output": None, "dialog": dirty}.get(status, clean)
        return clean

    monkeypatch.setattr(judge, "guest_run", readback)
    actions = ["repeat", "reset", "script", "original", "configure", "guest_error",
               "warm", "ledger_error", "ledger_reset"] * 5
    rng.shuffle(actions)
    sizes = container_sizes(judge)
    import_path = sys.path[:]
    completed = 0
    repeats = 0

    for action in actions:
        if action == "reset":
            for entry in cache.glob("*.txt"):
                entry.unlink()
            cache_model.clear()
            noise_model.clear()
        elif action == "ledger_reset":
            ledger.unlink(missing_ok=True)
            ledger_model.clear()
        elif action == "original":
            original.write_bytes(rng.randbytes(32))
        elif action == "script":
            script.write_bytes(rng.randbytes(32))
        elif action == "configure":
            settings = (rng.choice([2023, 2024]), rng.choice([False, True]),
                        rng.choice(["clean", "dialog", "missing_output"]),
                        rng.choice([1, 2]))
        year, noise, status, count = settings
        if action == "guest_error":
            # A fresh control key guarantees that the simulated outage is observed.
            script.write_bytes(rng.randbytes(32))
            status = "missing_control"
        active = year, noise, status, count
        monkeypatch.setenv("RVT_JUDGE1_NOISE", str(int(noise)))
        monkeypatch.setenv("RVT_WARM", str(int(action == "warm")))
        monkeypatch.setenv("RVT_JUDGE1_LEDGER", str(wd if action == "ledger_error" else ledger))
        case = dict(template, year=year)
        cases = [dict(case, name=f"synthetic-{i}") for i in range(count)]
        if count == 2:
            cases[1]["exp"] = [dict(kind="absent", eid=element + 1)]
        request = (str(element + 1),) if count == 2 else ()
        source_bytes = original.read_bytes()
        namespace = (year, source_bytes, script.read_bytes())
        key = namespace, request
        expected_calls = []
        if key not in cache_model:
            expected_calls.append(("c", year, case["orig"], request, ()))
            if status != "missing_control":
                cache_model.add(key)
                # NOTE: The module overview describes one open per file, but
                # a cold control can get a second open to measure noise.
                if noise and namespace not in noise_model:
                    expected_calls.append(("n", year, case["orig"], request, ()))
                    noise_model.add(namespace)

        expected_codes = []
        for i, item in enumerate(cases):
            if status != "missing_control":
                expected_calls.append(("o", year, case["out"], request if i else (), ()))
            if status in {"missing_control", "missing_output"}:
                expected_codes.append(3)
            else:
                code = int(status == "dialog" or i == 1)
                expected_codes.append(code)
                if action != "ledger_error":
                    ledger_model.append((year, item["name"], ("PASS", "FAIL")[code],
                                         hashlib.sha256(source_bytes).hexdigest()[:16]))

        calls.clear()
        result = judge.judge_batch(cases, str(wd))
        completed += 1
        assert [code for _, code, _ in result] == expected_codes
        assert [returned for returned, _, _ in result] == cases
        assert calls == expected_calls
        assert lane.entries == lane.exits == completed and not lane.locked
        assert lane.shutdowns == ([year] if action == "warm" else [])
        lane.shutdowns.clear()
        assert len(list(cache.glob("*.txt"))) == len(cache_model) + len(noise_model)
        rows = [json.loads(line) for line in ledger.read_text().splitlines()] if ledger.exists() else []
        assert [(row["year"], row["name"], row["verdict"], row["orig_sha"])
                for row in rows] == ledger_model
        assert all(row["agent"] == "sequence" and row["lane"] == "lane" for row in rows)
        for item, code, why in result:
            if code != 3:
                report = (wd / (item["name"] + ".verdict.txt")).read_text()
                assert report.splitlines()[-1] == f"{code} {why}"

        verdicts = [(code, why) for _, code, why in result]
        if previous is not None and active == previous[0]:
            assert verdicts == previous[1]
            repeats += 1
        previous = active, verdicts
        assert container_sizes(judge) == sizes
        assert sys.path == import_path
    assert repeats > 0


@pytest.mark.parametrize("seed", [346, 1346])
def test_batch_cache_lock_and_ledger_sequence(judge, monkeypatch, tmp_path, seed):
    run_batch_sequence(judge, monkeypatch, tmp_path, seed)


@pytest.mark.skipif(sys.platform != "linux" or not Path("/proc/self/fd").is_dir(),
                    reason="requires Linux procfs descriptor counts")
def test_batch_sequence_closes_file_descriptors(judge, monkeypatch, tmp_path):
    before = len(os.listdir("/proc/self/fd"))
    run_batch_sequence(judge, monkeypatch, tmp_path, 2346)
    assert len(os.listdir("/proc/self/fd")) == before


class RetryGuest:
    def __init__(self, payload_hash, transcript):
        self.payload_hash = payload_hash
        self.transcript = transcript
        self.reset(())

    def reset(self, plan):
        self.plan = iter(plan)
        self.events = []
        self.kind = None

    def fresh(self, year):
        self.kind = next(self.plan)
        self.events.append(("fresh", year))
        return None if self.kind == "offline" else 1234

    def put(self, path, destination, timeout):
        self.events.append(("put", destination))

    def gssh(self, command, timeout):
        if command.startswith("(Get-FileHash"):
            self.events.append(("hash",))
            return "0" * 64 if self.kind == "mismatch" else self.payload_hash
        assert command.startswith("Remove-Item")
        self.events.append(("cleanup",))

    def run_job(self, year, port, script, tag, timeout):
        self.events.append(("job", script, timeout))
        return "RESULT fail synthetic\n" if self.kind == "fail" else "console\n"

    def get(self, source, destination, timeout):
        self.events.append(("get", source))
        if self.kind == "ok":
            Path(destination).write_text(self.transcript)

    def down(self, year):
        self.events.append(("down", year))


def fd_count():
    if sys.platform == "linux" and Path("/proc/self/fd").is_dir():
        return len(os.listdir("/proc/self/fd"))
    return None


def test_guest_retry_timeout_and_stale_file_sequence(judge, monkeypatch, tmp_path):
    rng = random.Random(3346)
    payload = rng.randbytes(64)
    path = tmp_path / "input.bin"
    path.write_bytes(payload)
    script = tmp_path / "template.txt"
    marker = rng.randbytes(8).hex()
    script.write_text(marker + " __FILE__ __TAG__ __LOCIDS__ __TWIN__ __EDIDS__ __PARITEMS__ __IDT__")
    monkeypatch.setattr(judge, "CS", str(script))
    transcript = dump(rng.randrange(10, 100), f"{rng.getrandbits(32):08x}")
    guest = RetryGuest(hashlib.sha256(payload).hexdigest(), transcript)
    monkeypatch.setattr(judge.time, "sleep", lambda n: guest.events.append(("sleep", n)))
    logfile = tmp_path / "sample_j1.txt"
    actions = ["ok", "miss", "fail", "offline", "mismatch", "exhaust", "repeat"] * 5
    rng.shuffle(actions)
    settings = (("ok",), 2024, 100, 0)
    previous = None
    before = fd_count()
    sizes = container_sizes(judge)

    for action in actions:
        if action != "repeat":
            if action == "exhaust":
                plan = tuple(rng.sample(["miss", "offline", "mismatch"], 3))
            else:
                plan = (action, rng.choice(["ok", "miss", "offline", "mismatch"]), "ok")
            settings = plan, rng.choice([2023, 2024]), rng.randrange(50, 100), rng.choice([0, 420])
        plan, year, default_timeout, override = settings
        guest.reset(plan)
        logfile.write_text("RESULT ok stale\n")
        monkeypatch.setenv("RVT_JUDGE1_TIMEOUT", str(default_timeout))
        expected = None
        events = []
        for attempt in plan:
            events.append(("fresh", year))
            if attempt == "offline":
                events.append(("sleep", 60))
            else:
                events.extend([("put", "C:/wl/sample.bin"), ("hash",)])
                if attempt == "mismatch":
                    continue
                id_type = "long" if year >= 2024 else "int"
                rendered = f"{marker} C:/wl/sample.bin sample 4 edit 7 8|P {id_type}"
                events.extend([("job", rendered, override or default_timeout),
                               ("get", "C:/wl/out/sample_j1.txt"), ("cleanup",)])
                if attempt == "ok":
                    expected = transcript
                    break
                if attempt == "fail":
                    expected = "RESULT fail synthetic\n"
                    break
                events.append(("down", year))

        result = judge.guest_run(guest, year, str(path), ["4"], ["8|P"], "sample",
                                 str(tmp_path), tries=len(plan), ed=[7], twin="edit",
                                 timeout=override)
        assert (result, guest.events) == (expected, events)
        if previous is not None and action == "repeat":
            assert (result, guest.events) == previous
        previous = result, guest.events
        assert container_sizes(judge) == sizes
    if before is not None:
        assert fd_count() == before


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason="judge_batch leaves an implicit RVT_WARM setting in the caller")
def test_batch_preserves_unset_warm_environment(judge, monkeypatch, tmp_path):
    lane, case = batch_setup(judge, monkeypatch, tmp_path, random.Random(4346))
    monkeypatch.setattr(judge, "guest_run", lambda *a: None)
    monkeypatch.delenv("RVT_WARM")
    assert judge.judge_batch([case], str(tmp_path / "work"))[0][1] == 3
    assert lane.entries == lane.exits == 1
    assert "RVT_WARM" not in os.environ


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason="explaining volatile hashes also waives undeclared missing elements")
def test_explain_cannot_waive_missing_elements(judge, monkeypatch, tmp_path):
    rng = random.Random(5346)
    lane, case = batch_setup(judge, monkeypatch, tmp_path, rng)
    changed, missing = rng.sample(range(10, 100), 2)
    fingerprints = [f"{i:08x}" for i in rng.sample(range(2**32), 3)]
    control = dump(changed, fingerprints[0]) + f"EH {missing} {fingerprints[1]}\n"
    output = dump(changed, fingerprints[2])
    unstable_control = dump(changed, fingerprints[2]) + f"EH {missing} {fingerprints[1]}\n"
    transcripts = {"c": control, "o": output, "x": unstable_control, "y": output}
    roles = []

    def readback(guest, year, path, loc, par, tag, workdir, **kwargs):
        assert guest is lane and guest.locked
        roles.append(tag[2])
        return transcripts[tag[2]]

    monkeypatch.setattr(judge, "guest_run", readback)
    wd = str(tmp_path / "work")
    first = judge.judge_batch([dict(case)], wd)[0]
    assert first[1] == 1 and "1 undeclared missing" in first[2]
    monkeypatch.setenv("RVT_JUDGE1_EXPLAIN", "1")
    second = judge.judge_batch([dict(case)], wd)[0]
    assert roles == ["c", "o", "o", "x", "y"]
    assert second[1] == 1, second[2]
