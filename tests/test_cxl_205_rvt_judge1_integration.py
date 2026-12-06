import copy
import hashlib
import importlib
import json
import random
import sys
from contextlib import contextmanager
from pathlib import Path

import pytest


SEED = 205
LABELS = {0: "PASS", 1: "FAIL"}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def put_json(path, value):
    path.write_bytes(json.dumps(value, sort_keys=True).encode("ascii"))
    return path


def element(rng):
    return {
        "hash": f"{rng.getrandbits(32):08x}",
        "xyz": [rng.randrange(-100, 101) / 4 for _ in range(3)],
        "angle": rng.randrange(360),
        "label": chr(rng.randrange(65, 91)),
        "count": rng.randrange(1000),
    }


class SyntheticGuest:
    """Render VM protocol records from uploaded JSON bytes and job requests."""

    RD = "/synthetic/lane"

    def __init__(self):
        self.files = {}
        self.jobs = []
        self.shutdowns = []
        self.locks = 0
        self.locked = False
        self.explain_hashes = {}

    @contextmanager
    def vmlock(self):
        assert not self.locked
        self.locks += 1
        self.locked = True
        try:
            yield
        finally:
            self.locked = False

    def fresh(self, year):
        assert self.locked
        return year

    def put(self, source, dest, timeout):
        self.files[dest] = Path(source).read_bytes()

    def gssh(self, command, timeout):
        if command.startswith("(Get-FileHash"):
            return digest(self.files[command.split("'")[1]]).upper()
        assert command.startswith("Remove-Item")
        for path in command.split("'")[1::2]:
            del self.files[path]

    def run_job(self, year, port, script, tag, timeout):
        assert self.locked and year == port
        source, job_tag, loc, par, twin, detail, id_type = script.rstrip("\n").split("\n")
        assert job_tag == tag
        assert id_type == ("long" if year >= 2024 else "int")
        assert not twin
        self.jobs.append((year, tag, loc, par))
        model = json.loads(self.files[source])
        rows = model["elements"]
        lines = ["RESULT ok", "COMPARE only_original=0 only_resaved=0",
                 f"BBOXNULL {model['bboxnull']}", "T_OPEN 7", "T_TOTAL 13"]
        lines.extend(f"DIALOG {dialog}" for dialog in model["dialogs"])
        for eid, row in rows.items():
            value = self.explain_hashes.get(eid, row["hash"]) if tag.startswith("j1x") else row["hash"]
            lines.append(f"EH {eid} {value}")
        for eid in filter(None, loc.split(",")):
            if eid in rows:
                row = rows[eid]
                x, y, z = row["xyz"]
                lines.append(f"RB {eid} loc={x} {y} {z} rotdeg={row['angle']}")
            else:
                lines.append(f"RB {eid} missing")
        for item in filter(None, par.split(chr(30))):
            eid, name = item.split("|", 1)
            if eid not in rows:
                continue
            value = rows[eid][name]
            if isinstance(value, str):
                units = list(value.encode("utf-16-be"))
                code_units = ",".join(f"{hi * 256 + lo:X}" for hi, lo in zip(units[::2], units[1::2]))
                lines.append(f"RBP {item} storage=String value=- len={len(units) // 2} utf16={code_units}")
            else:
                lines.append(f"RBP {item} storage=Integer value={value}")
        for eid in filter(None, detail.split(",")):
            if eid in rows:
                lines.append(f"ED {eid} Synthetic|count={rows[eid]['count']}")
        self.files[f"C:/wl/out/{tag}_j1.txt"] = ("\n".join(lines) + "\n").encode("ascii")
        return ""

    def get(self, source, dest, timeout):
        Path(dest).write_bytes(self.files[source])

    def down(self, year):
        assert self.locked
        self.shutdowns.append(year)


@pytest.fixture
def pipeline(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "tools"))
    judge = importlib.import_module("rvt_judge1")
    sibling = importlib.import_module("rvt_expect_check")
    guest = SyntheticGuest()
    monkeypatch.setitem(sys.modules, "guest", guest)
    script = tmp_path / "script.txt"
    script.write_text(
        "__FILE__\n__TAG__\n__LOCIDS__\n__PARITEMS__\n__TWIN__\n__EDIDS__\n__IDT__\n",
        encoding="ascii",
    )
    monkeypatch.setattr(judge, "CS", str(script))
    monkeypatch.setattr(judge, "CACHE", str(tmp_path / "cache"))
    monkeypatch.setenv("RVT_JUDGE1_LEDGER", str(tmp_path / "ledger.jsonl"))
    monkeypatch.setenv("RVT_JUDGE1_TIMEOUT", "20")
    monkeypatch.setenv("RVT_WARM", "1")
    for flag in ("NOISE", "EXPLAIN", "TWIN", "TWIN_FORCE"):
        monkeypatch.setenv(f"RVT_JUDGE1_{flag}", "0")
    return judge, sibling, guest


def build_control(tmp_path):
    rng = random.Random(SEED)
    identifiers = [str(n) for n in rng.sample(range(100, 10000), 7)]
    model = {
        "elements": {eid: element(rng) for eid in identifiers},
        "dialogs": ["SharedDialog"],
        "bboxnull": rng.randrange(1, 10),
    }
    return put_json(tmp_path / "original.json", model), model


def build_case(judge, tmp_path, original, before, index, fault):
    rng = random.Random(SEED + 1 + index)
    after = copy.deepcopy(before)
    rows = after["elements"]
    move, rotate, delete, label, count, untouched, spare = rows
    if rng.randrange(2):
        move, spare = spare, move
    add = str(rng.randrange(10000, 100000))
    delta = [rng.choice((-4, -2, 1, 3)) for _ in range(3)]
    degrees = rng.choice((-270, -45, 90, 270))
    new_label = chr(rng.randrange(0x1F600, 0x1F650)) + chr(rng.randrange(97, 123))
    new_count = rows[count]["count"] + rng.randrange(1, 100)
    expectations = [
        {"kind": "move", "eid": int(move), "d": delta},
        {"kind": "rotate", "eid": int(rotate), "deg": degrees},
        {"kind": "absent", "eid": int(delete)},
        {"kind": "param", "eid": int(label), "name": "label", "type": "String", "value": new_label},
        {"kind": "param", "eid": int(count), "name": "count", "type": "Integer", "value": new_count},
    ]
    for eid in (move, rotate, label, count):
        rows[eid]["hash"] = element(rng)["hash"]
    rows[move]["xyz"] = [x + dx for x, dx in zip(rows[move]["xyz"], delta)]
    rows[rotate]["angle"] = (rows[rotate]["angle"] + degrees) % 360
    rows[label]["label"] = new_label
    rows[count]["count"] = new_count
    removed = rows.pop(delete)
    rows[add] = element(rng)
    if fault == "move":
        rows[move]["xyz"][0] += 1
    elif fault == "rotation":
        rows[rotate]["angle"] += 1
    elif fault == "string":
        rows[label]["label"] += "?"
    elif fault == "integer":
        rows[count]["count"] += 1
    elif fault == "delete":
        rows[delete] = removed
    elif fault == "add":
        del rows[add]
    elif fault in ("hash", "hash_and_missing"):
        rows[untouched]["hash"] = element(rng)["hash"]
        if fault == "hash_and_missing":
            del rows[spare]
    elif fault == "dialog":
        after["dialogs"].append("NewDialog")
    elif fault == "bbox":
        after["bboxnull"] += 1
    name = f"case_{index:03d}"
    year = (2023, 2024)[index % 2]
    output = put_json(tmp_path / f"{name}.json", after)
    exp_file = put_json(tmp_path / f"{name}.expect.json", expectations)
    allowed = ",".join((move, rotate, delete, label, count, add))
    return judge.load_case(year, original, output, exp_file, allowed), exp_file


def check_model(case):
    """Derive the expected result directly from the JSON models and edit intent."""
    original = json.loads(Path(case["orig"]).read_bytes())
    output = json.loads(Path(case["out"]).read_bytes())
    if original["bboxnull"] != output["bboxnull"] or set(output["dialogs"]) - set(original["dialogs"]):
        return 1, []
    before, after = original["elements"], output["elements"]
    checks = []
    for exp in case["exp"]:
        eid = str(exp["eid"])
        kind = exp["kind"]
        if kind == "move":
            passed = after[eid]["xyz"] == [x + d for x, d in zip(before[eid]["xyz"], exp["d"])]
        elif kind == "rotate":
            passed = after[eid]["angle"] % 360 == (before[eid]["angle"] + exp["deg"]) % 360
        elif kind == "absent":
            passed = eid in before and eid not in after
        else:
            passed = after[eid][exp["name"]] == exp["value"]
        checks.append((LABELS[0 if passed else 1], kind))
    allowed = {str(eid) for eid in case["allowed"]}
    old_untouched = {eid: row["hash"] for eid, row in before.items() if eid not in allowed}
    new_untouched = {eid: row["hash"] for eid, row in after.items() if eid not in allowed}
    missing_adds = allowed - (before.keys() | after.keys())
    return int(any(label == "FAIL" for label, _ in checks) or old_untouched != new_untouched or bool(missing_adds)), checks


def snapshot(paths):
    return {Path(path): Path(path).read_bytes() for path in paths}


def test_seeded_batch(pipeline, tmp_path):
    judge, _, guest = pipeline
    original, before = build_control(tmp_path)
    faults = [None, None, "move", "rotation", "string", "integer",
              "delete", "add", "hash", "dialog", "bbox"] * 9 + [None]
    random.Random(SEED).shuffle(faults)
    cases, inputs = [], [original]
    for index, fault in enumerate(faults):
        case, exp_file = build_case(judge, tmp_path, original, before, index, fault)
        cases.append(case)
        inputs.extend((case["out"], exp_file))
    input_bytes = snapshot(inputs)
    expected = [check_model(case) for case in cases]
    assert [code for code, _ in expected] == [int(fault is not None) for fault in faults]

    work = tmp_path / "work"
    results = judge.judge_batch(cases, work)

    assert len(results) == 100
    ledger = [json.loads(line) for line in (tmp_path / "ledger.jsonl").read_text().splitlines()]
    assert len(ledger) == len(results)
    assert {p.name for p in work.glob("*.verdict.txt")} == {c["name"] + ".verdict.txt" for c in cases}
    for case, (result_case, code, why), (want, checks), entry in zip(cases, results, expected, ledger):
        name = case["name"]
        assert (result_case["name"], code) == (name, want)
        lines = (work / f"{name}.verdict.txt").read_text().splitlines()
        assert lines[-1] == f"{want} {why}"
        assert [tuple(line.split()[:2]) for line in lines if line.startswith(("PASS ", "FAIL "))] == checks
        out_sha = digest(input_bytes[Path(case["out"])])
        assert f"sha {out_sha[:12]}]" in why
        assert (entry["name"], entry["year"], entry["verdict"]) == (name, case["year"], LABELS[want])
        assert entry["orig_sha"] == digest(input_bytes[original])[:16]
        assert entry["out_sha"] == out_sha[:16]
    assert guest.locks == 1
    assert guest.shutdowns == [2023, 2024]
    controls = [(year, loc, par) for year, tag, loc, par in guest.jobs if tag.startswith("j1c")]
    assert [year for year, _, _ in controls] == [2023, 2024]
    assert len(guest.jobs) == 102
    for year, loc, par in controls:
        requested = [e for case in cases if case["year"] == year for e in case["exp"]]
        loc_ids = sorted({e["eid"] for e in requested if e["kind"] != "param"})
        par_items = sorted({f"{e['eid']}|{e['name']}" for e in requested if e["kind"] == "param"})
        assert loc == ",".join(map(str, loc_ids))
        assert par == chr(30).join(par_items)
    assert snapshot(inputs) == input_bytes


class InjectedReadbackError(Exception):
    pass


@pytest.fixture
def failed_batch(pipeline, tmp_path, monkeypatch):
    judge, sibling, guest = pipeline
    original, before = build_control(tmp_path)
    case, exp_file = build_case(judge, tmp_path, original, before, 0, None)
    paths = [original, case["out"], exp_file]
    input_bytes = snapshot(paths)
    case_before = copy.deepcopy(case)

    def fail_readback(exp, parsed, emit):
        assert parsed["orig"]["loc"] and parsed["out"]["par"]
        emit("PASS move (injected partial diagnostics)")
        raise InjectedReadbackError("readback interrupted")

    monkeypatch.setattr(sibling, "evaluate", fail_readback)
    work = tmp_path / "work"
    with pytest.raises(InjectedReadbackError, match="readback interrupted"):
        judge.judge_batch([case], work)
    assert len(guest.jobs) == 2
    assert not guest.locked
    assert snapshot(paths) == input_bytes
    return work, tmp_path / "cache", case, case_before


def test_failed_readback_does_not_publish_verdict(failed_batch, tmp_path):
    work, _, _, _ = failed_batch
    assert not list(work.glob("*.verdict.txt"))
    assert not (tmp_path / "ledger.jsonl").exists()


@pytest.mark.xfail(strict=True, reason="judge_batch retains VM dumps and cached control on sibling error")
def test_failed_readback_leaves_no_partial_files(failed_batch):
    work, cache, _, _ = failed_batch
    assert not list(work.iterdir()) + list(cache.iterdir())


@pytest.mark.xfail(strict=True, reason="judge_batch adds osha to the caller's case before readback")
def test_failed_readback_does_not_mutate_case(failed_batch):
    _, _, case, case_before = failed_batch
    assert case == case_before


@pytest.mark.xfail(strict=True, reason="explanation can turn an undeclared deletion into PASS")
def test_explanation_preserves_undeclared_deletion(pipeline, tmp_path, monkeypatch):
    judge, _, guest = pipeline
    monkeypatch.setenv("RVT_JUDGE1_EXPLAIN", "1")
    original, before = build_control(tmp_path)
    case, _ = build_case(judge, tmp_path, original, before, 0, "hash_and_missing")
    after = json.loads(Path(case["out"]).read_bytes())["elements"]
    guest.explain_hashes = {
        eid: row["hash"] for eid, row in after.items()
        if eid in before["elements"] and int(eid) not in case["allowed"]
    }
    expected, _ = check_model(case)
    assert expected == 1
    work = tmp_path / "work"
    (_, actual, why), = judge.judge_batch([case], work)
    assert any(tag.startswith("j1x") for _, tag, _, _ in guest.jobs)
    assert actual == expected, why
