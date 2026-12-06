"""Offline boundaries for the judge's text protocol and VM orchestration."""

import hashlib
import io
import json
import random
import sys
from contextlib import nullcontext
from types import SimpleNamespace

import pytest

from tools import rvt_judge1 as judge


WIDE = (0, -1, 2**31 - 1, 2**31, 2**32 - 1, 2**32, 2**63)


def around(*limits):
    return sorted({limit + offset for limit in limits for offset in (-1, 0, 1)})


def payload(size, seed=345):
    return random.Random(seed).randbytes(size)


HASH = payload(4).hex()
OTHER = payload(4, seed=346).hex()


def dump(hashes=None, *, compare=(0, 0), bbox=0):
    if hashes is None:
        hashes = {1: HASH}
    return (
        f"RESULT ok\nCOMPARE only_original={compare[0]} only_resaved={compare[1]}\n"
        f"BBOXNULL {bbox}\n"
        + "".join(f"EH {eid} {value}\n" for eid, value in hashes.items())
    )


@pytest.mark.parametrize("size", [0, *around(1 << 20)])
def test_sha_chunk_boundary(monkeypatch, size):
    data = payload(size)
    reads = []

    class Stream(io.BytesIO):
        def read(self, count):
            reads.append(count)
            return super().read(count)

    def open_binary(path, mode):
        assert (path, mode) == ("synthetic", "rb")
        return Stream(data)

    monkeypatch.setattr(judge, "open", open_binary, raising=False)
    assert judge.sha("synthetic") == hashlib.sha256(data).hexdigest()
    assert reads == [2**20] * (1 + (size + 2**20 - 1) // 2**20)


@pytest.mark.parametrize("value", sorted(set(WIDE) | set(around(0, 2**31, 2**32, 2**63))))
def test_numeric_protocol(value):
    parsed = judge.parse(
        dump({value: HASH}, bbox=value)
        + f"T_OPEN {value}\nT_TOTAL {value}\nVOLATILE {value}\n"
        + f"ED {value} detail\nEC {value} Class\n"
        + f"RB {value} loc=1 2 3 rotdeg=0\nRBP {value}|P storage=Integer value=3\n"
    )
    valid = value >= 0
    assert parsed["opened"] is valid
    assert parsed["bboxnull"] == (value if valid else None)
    assert parsed["t_open"] == parsed["t_total"] == (str(value) if valid else None)
    assert parsed["eh"] == ({value: HASH} if valid else {})
    assert parsed["ed"] == ({value: "detail"} if valid else {})
    assert parsed["ec"] == ({value: "Class"} if valid else {})
    assert parsed["volatile"] == ({value} if valid else set())
    assert set(parsed["loc"]) == ({value} if valid else set())
    assert set(parsed["par"]) == ({(value, "P")} if valid else set())


@pytest.mark.parametrize("side", [0, 1])
@pytest.mark.parametrize("count", sorted(set(WIDE) | set(around(0))))
def test_compare_counts(side, count):
    counts = [0, 0]
    counts[side] = count
    control = judge.parse(dump())
    candidate = judge.parse(dump(compare=counts))
    assert candidate["cmp"] == (tuple(map(str, counts)) if count >= 0 else None)
    assert judge.verdict(control, candidate, [], set(), lambda _: None)[0] == (count != 0)
    assert judge.verdict(candidate, control, [], set(), lambda _: None)[0] == (2 if count else 0)


@pytest.mark.parametrize("count", sorted(set(WIDE) | set(around(0, 1510))))
def test_bbox_count_is_relative(count):
    control = judge.parse(dump(bbox=1510))
    candidate = judge.parse(dump(bbox=count))
    code, why = judge.verdict(control, candidate, [], set(), lambda _: None)
    assert code == (count != 1510)
    if count >= 0 and count != 1510:
        assert f"control 1510, output {count}" in why


@pytest.mark.parametrize("width", [
    7, 8,
    pytest.param(9, marks=pytest.mark.xfail(
        strict=True, reason="parse accepts the first eight digits of a nine-digit EH hash"
    )),
])
def test_hash_token_width(width):
    control = judge.parse(dump())
    token = (HASH + "a")[:width]
    candidate = judge.parse(dump({1: token}))
    assert judge.verdict(control, candidate, [], set(), lambda _: None)[0] == (width != 8)
    assert candidate["eh"] == ({1: HASH} if width == 8 else {})


@pytest.mark.parametrize("value", WIDE)
def test_case_ids_and_twin_numbers(value):
    case = judge.load_case(str(value), "orig.synthetic", "out.synthetic", "-", f"{value},, 2")
    assert case["year"] == value
    assert case["allowed"] == {value, 2}
    assert case["name"] == "out"

    edits = [
        {"kind": "move", "eid": value, "d": [value, -1, 0]},
        {"kind": "rotate", "eid": 2, "deg": value},
        {"kind": "param", "eid": value, "name": "P", "type": "Integer", "value": value},
    ]
    assert judge.ids_for(edits) == (list(map(str, sorted({value, 2}))), [f"{value}|P"])
    assert judge.twin_string(edits).split(chr(30)) == [
        f"move|{value}|{float(value)!r}|-1.0|0.0",
        f"rotate|2|{float(value)!r}",
        f"param|{value}|P|{value}",
    ]


@pytest.mark.parametrize("codepoint", around(30, ord("|")))
def test_twin_record_separator(codepoint):
    value = "A" + chr(codepoint) + "B"
    edit = {"kind": "param", "eid": 1, "name": "P", "type": "String", "value": value}
    assert judge.twin_string([edit]) == ("" if codepoint in (30, 124) else f"param|1|P|{value}")


@pytest.mark.parametrize("shifted,extra", [(n, e) for n in (0, 1, 2, 3) for e in around(2 * n) if e >= 0])
@pytest.mark.parametrize("top", [2, 2**31 - 1, 2**32 - 1, 2**63])
def test_generated_id_allowance(shifted, extra, top):
    before = {eid: HASH for eid in range(max(top - shifted + 1, 0), top + 1)}
    before[top] = HASH
    allowed = set(range(top - shifted + 1, top + 1))
    after = {eid: OTHER if eid in allowed else HASH for eid in before}
    after.update({eid: HASH for eid in range(top + 1, top + 1 + extra)})
    code, _ = judge.verdict(judge.parse(dump(before)), judge.parse(dump(after)), [], allowed, lambda _: None)
    assert code == (extra > 2 * shifted)


@pytest.mark.parametrize("offset,hash_value", [(0, HASH), (1, HASH), (2, HASH), (1, OTHER)])
def test_generated_id_contiguity(offset, hash_value):
    control = judge.parse(dump({10: HASH}))
    after = {10: OTHER, 10 + offset: hash_value}
    code, _ = judge.verdict(control, judge.parse(dump(after)), [], {10}, lambda _: None)
    assert code == (offset == 2 or hash_value != HASH)


@pytest.mark.parametrize("count", around(0, 1, 5, 10))
def test_element_comparison_and_diagnostic_caps(count):
    ids = list(range(1, max(count, 0) + 1))
    control = judge.parse(dump({0: HASH, **dict.fromkeys(ids, HASH)}))
    output = judge.parse(dump({0: HASH, **dict.fromkeys(ids, OTHER)}))
    lines = []
    code, _ = judge.verdict(control, output, [], set(), lines.append)
    assert code == bool(ids)
    assert f"differing ids outside the allowed list: {len(ids)} {ids[:10]}" in lines
    if ids:
        assert f"ids: differ-outside {ids[:5]} undeclared-missing [] new []" in lines
    control["volatile"] = set(ids)
    lines.clear()
    assert judge.verdict(control, output, [], set(), lines.append)[0] == 0
    if ids:
        assert lines[0].endswith(str(ids[:10]))


@pytest.mark.parametrize("count", [0, 1, 2])
def test_percentage_with_empty_or_small_intersection(count):
    control = judge.parse(dump({1: HASH, 2: HASH}))
    output = judge.parse(dump({eid: HASH if eid == 1 else OTHER for eid in range(1, count + 1)}))
    lines = []
    judge.verdict(control, output, [], set(), lines.append)
    assert f"untouched elements identical in Revit view: {['0.0000', '100.0000', '50.0000'][count]} %" in lines


@pytest.mark.parametrize("count", around(1, 5))
def test_missing_allowed_adds(count):
    added = list(range(2, count + 2))
    control = judge.parse(dump())
    code, why = judge.verdict(control, control, [], set(added), lambda _: None)
    assert code == bool(added)
    if added:
        assert why.startswith(f"ADD: expected new element(s) {added[:5]} missing")


@pytest.mark.parametrize("count", around(0, 3))
@pytest.mark.parametrize("width", around(80))
def test_nonwarning_failure_diagnostic(count, width):
    failures = [str(i) + "x" * (width - 1) for i in range(count)]
    candidate = judge.parse(dump() + "FAILURE Warning ignored\n" + "".join(f"FAILURE {x}\n" for x in failures))
    code, why = judge.verdict(judge.parse(dump()), candidate, [], set(), lambda _: None)
    assert code == bool(failures)
    if failures:
        assert why.endswith(str([item[:80] for item in failures[:3]]))


@pytest.mark.parametrize("role,limit", [("control", 120), ("output", 160)])
@pytest.mark.parametrize("offset", [-1, 0, 1])
def test_error_text_limit(role, limit, offset):
    error = "x" * (limit + offset)
    clean = judge.parse(dump())
    failed = judge.parse(f"RESULT fail {error}\n")
    control, output = (failed, clean) if role == "control" else (clean, failed)
    code, why = judge.verdict(control, output, [], set(), lambda _: None)
    assert code == (2 if role == "control" else 1)
    assert why.count("x") == min(len(error), limit) + (role == "output")  # bboxnull


@pytest.mark.parametrize("eid", WIDE)
@pytest.mark.parametrize("proof,expected", [("dependent", 0), ("transient", 1), ("wrong-class", 2), ("no-twin", 2)])
def test_classification_at_integer_edges(eid, proof, expected):
    control = {"eh": {eid: HASH}}
    output = {"eh": {eid: OTHER}, "ec": {eid: "Synthetic"}}
    twin = {eid: OTHER if proof == "dependent" else HASH} if proof != "no-twin" else None
    classes = {"Synthetic"} if proof != "wrong-class" else {"Different"}
    result = judge.classify_extra([eid], control, output, control, twin, classes)
    assert result == tuple([eid] if i == expected else [] for i in range(3))


@pytest.fixture
def guest_setup(monkeypatch, tmp_path):
    source = tmp_path / "input.synthetic"
    data = payload(73)
    source.write_bytes(data)
    script = tmp_path / "template"
    script.write_text("__IDT__ __EDIDS__ __LOCIDS__ __PARITEMS__ __TWIN__", encoding="ascii")
    monkeypatch.setattr(judge, "CS", str(script))
    monkeypatch.delenv("RVT_JUDGE1_TIMEOUT", raising=False)
    sleeps = []
    monkeypatch.setattr(judge, "time", SimpleNamespace(sleep=sleeps.append))
    return source, hashlib.sha256(data).hexdigest().upper(), sleeps


@pytest.mark.parametrize("year", sorted(set(WIDE) | set(around(2020, 2023, 2024))))
@pytest.mark.parametrize("timeout", sorted(set(WIDE) | set(around(0, 420, 1500))))
def test_guest_year_and_timeout_forwarding(tmp_path, guest_setup, year, timeout):
    source, digest, sleeps = guest_setup
    calls = []

    def get(remote, local, seconds):
        assert remote == "C:/wl/out/tag_j1.txt"
        assert seconds == 600

    def gssh(command, seconds):
        calls.append(seconds)
        return digest

    def run_job(year_arg, port, cs, tag, seconds):
        assert (year_arg, port, tag) == (year, 42, "tag")
        assert cs == f"{'int' if year < 2024 else 'long'} {2**63} 2 3|P{chr(30)}4|Q twin"
        assert seconds == (timeout or 1500)
        return "RESULT fail synthetic"

    guest = SimpleNamespace(
        fresh=lambda _: 42,
        put=lambda f, dst, seconds: calls.append((f, dst, seconds)),
        gssh=gssh,
        run_job=run_job,
        get=get,
    )
    # NOTE: guest_run can return a RESULT failure from console text alone.
    assert judge.guest_run(
        guest, year, str(source), ["2"], ["3|P", "4|Q"], "tag", tmp_path,
        ed=[2**63], twin="twin", timeout=timeout,
    ) == "RESULT fail synthetic"
    assert calls == [(str(source), "C:/wl/tag.synthetic", 900), 600, 60]
    assert sleeps == []


@pytest.mark.parametrize("tries", [*around(0, 2, 3), None])
def test_guest_retry_limit_on_missing_port(tmp_path, guest_setup, tries):
    source, _, sleeps = guest_setup
    years = []
    guest = SimpleNamespace(fresh=years.append)
    kwargs = {} if tries is None else {"tries": tries}
    assert judge.guest_run(guest, 2024, str(source), [], [], "tag", tmp_path, **kwargs) is None
    attempts = 3 if tries is None else max(tries, 0)
    assert years == [2024] * attempts
    assert sleeps == [60] * attempts


@pytest.mark.parametrize("width", around(64))
@pytest.mark.parametrize("match", [False, True])
def test_guest_transfer_hash_width(tmp_path, guest_setup, width, match):
    source, digest, _ = guest_setup
    candidate = digest if match else ("1" if digest[0] == "0" else "0") + digest[1:]
    candidate = (candidate + "0")[:width]
    calls = []
    guest = SimpleNamespace(
        fresh=lambda _: 42,
        put=lambda *args: calls.append("put"),
        gssh=lambda *args: SimpleNamespace(stdout="ignored\n" + candidate.lower()),
        run_job=lambda *args: calls.append("run") or "RESULT fail synthetic",
        get=lambda *args: None,
    )
    rejected = width == 64 and not match
    # NOTE: the guest hash check is applied only to a 64-character response.
    result = judge.guest_run(guest, 2024, str(source), [], [], "tag", tmp_path)
    assert result == (None if rejected else "RESULT fail synthetic")
    assert calls == (["put"] * 3 if rejected else ["put", "run"])


@pytest.mark.parametrize("seconds", WIDE)
def test_guest_environment_timeout(monkeypatch, tmp_path, guest_setup, seconds):
    source, digest, _ = guest_setup
    seen = []
    monkeypatch.setenv("RVT_JUDGE1_TIMEOUT", str(seconds))
    guest = SimpleNamespace(
        fresh=lambda _: 42, put=lambda *args: None, gssh=lambda *args: digest,
        run_job=lambda *args: seen.append(args[-1]) or "RESULT fail synthetic",
        get=lambda *args: None,
    )
    assert judge.guest_run(guest, 2024, str(source), [], [], "tag", tmp_path) == "RESULT fail synthetic"
    assert seen == [seconds]


@pytest.fixture
def batch_setup(monkeypatch, tmp_path):
    script, orig, out = [tmp_path / name for name in ("script", "orig", "out")]
    for seed, path in enumerate((script, orig, out), start=345):
        path.write_bytes(payload(64, seed))
    cache, work, ledger = [tmp_path / name for name in ("cache", "work", "ledger")]
    downs = []
    monkeypatch.setitem(sys.modules, "guest", SimpleNamespace(
        vmlock=nullcontext, RD="/synthetic/lane/", down=downs.append,
    ))
    monkeypatch.setattr(judge, "CS", str(script))
    monkeypatch.setattr(judge, "CACHE", str(cache))
    monkeypatch.setenv("RVT_JUDGE1_LEDGER", str(ledger))
    for option in ("WARM", "NOISE", "EXPLAIN", "TWIN", "TWIN_FORCE"):
        monkeypatch.setenv("RVT_JUDGE1_" + option, "0")
    case = judge.load_case("2024", str(orig), str(out), "-", "")
    return case, work, cache, ledger, downs


@pytest.mark.parametrize("switch", around(1))
def test_batch_cache_tags_and_noise(monkeypatch, batch_setup, switch):
    case, work, cache, ledger, downs = batch_setup
    monkeypatch.setenv("RVT_JUDGE1_NOISE", str(switch))
    monkeypatch.setenv("RVT_WARM", str(switch))
    calls = []

    def guest_run(guest, year, file, loc, par, tag, wd):
        calls.append((tag, file, loc, par))
        return dump({1: OTHER if tag.startswith("j1n") else HASH}) + "T_OPEN 0\nT_TOTAL 1\n"

    monkeypatch.setattr(judge, "guest_run", guest_run)
    osha, outsha = (hashlib.sha256(payload(64, seed)).hexdigest() for seed in (346, 347))
    scriptsha = hashlib.sha256(payload(64)).hexdigest()
    key = hashlib.sha256(f"2024|{osha}|{scriptsha[:12]}||".encode("ascii")).hexdigest()
    for _ in range(2):
        _, code, why = judge.judge_batch([case], work)[0]
        assert code == 0
        assert f"sha {outsha[:12]}]" in why
    expected = [("j1c" + osha[:8], case["orig"], [], [])]
    if switch == 1:
        expected.append(("j1n" + osha[:8], case["orig"], [], []))
    expected.extend([("j1o" + outsha[:8], case["out"], [], [])] * 2)
    assert calls == expected
    expected_cache = {key[:24] + ".txt"}
    if switch == 1:
        expected_cache.add(f"volatile_2024_{osha[:24]}_{scriptsha[:12]}.txt")
    assert {path.name for path in cache.iterdir()} == expected_cache
    assert downs == ([2024, 2024] if switch == 1 else [])
    for line in ledger.read_text(encoding="ascii").splitlines():
        record = json.loads(line)
        assert (record["orig_sha"], record["out_sha"], record["verdict"]) == (osha[:16], outsha[:16], "PASS")


@pytest.mark.parametrize("count", [
    19, 20,
    pytest.param(21, marks=pytest.mark.xfail(
        strict=True, reason="judge_batch upgrades FAIL after proving only the first 20 differences volatile"
    )),
])
def test_batch_explain_requires_proof_for_all_differences(monkeypatch, batch_setup, count):
    case, work, _, _, _ = batch_setup
    monkeypatch.setenv("RVT_JUDGE1_EXPLAIN", "1")
    ids = list(range(1, count + 1))
    calls = []

    def guest_run(guest, year, file, loc, par, tag, wd, *, ed=()):
        if tag.startswith(("j1x", "j1y")):
            calls.append(list(ed))
        changed = ids if tag.startswith(("j1o", "j1y")) else ed
        return dump({eid: OTHER if eid in changed else HASH for eid in ids})

    monkeypatch.setattr(judge, "guest_run", guest_run)
    _, code, _ = judge.judge_batch([case], work)[0]
    assert calls == [ids[:20]] * 2
    assert code == (count > 20)


@pytest.mark.parametrize("force", around(1))
@pytest.mark.parametrize("enable", around(1))
def test_batch_twin_switch_and_job_limits(monkeypatch, batch_setup, force, enable):
    case, work, _, _, _ = batch_setup
    monkeypatch.setenv("RVT_JUDGE1_TWIN_FORCE", str(force))
    monkeypatch.setenv("RVT_JUDGE1_TWIN", str(enable))
    case["exp"] = [{"kind": "rotate", "eid": 1, "deg": 0}]
    calls = []

    def guest_run(guest, year, file, loc, par, tag, wd, **kwargs):
        if tag.startswith("j1t"):
            calls.append(kwargs)
            return "TWIN applied\n" + dump()
        return dump() + "RB 1 loc=0 0 0 rotdeg=0\n"

    monkeypatch.setattr(judge, "guest_run", guest_run)
    assert judge.judge_batch([case], work)[0][1] == 0
    assert calls == ([{"tries": 2, "twin": "rotate|1|0.0", "timeout": 420}] if force == enable == 1 else [])


@pytest.mark.parametrize("count", [0, 1, 2])
def test_readback_failure_count(count):
    clean = judge.parse(dump() + "RB 1 loc=0 0 0 rotdeg=0\n")
    expectations = [{"kind": "rotate", "eid": 1, "deg": 1}] * count
    code, why = judge.verdict(clean, clean, expectations, set(), lambda _: None)
    assert code == bool(count)
    assert ("readback exact (0 expectations)" if not count else f"{count} of {count} expectations fail") in why


@pytest.mark.parametrize("width", around(150))
def test_batch_failed_twin_excerpt(monkeypatch, batch_setup, width):
    case, work, _, _, _ = batch_setup
    monkeypatch.setenv("RVT_JUDGE1_TWIN_FORCE", "1")
    monkeypatch.setenv("RVT_JUDGE1_TWIN", "1")
    case["exp"] = [{"kind": "rotate", "eid": 1, "deg": 0}]
    message = "a\n" + "b" * (width - 2)

    def guest_run(guest, year, file, loc, par, tag, wd, **kwargs):
        return message if tag.startswith("j1t") else dump() + "RB 1 loc=0 0 0 rotdeg=0\n"

    monkeypatch.setattr(judge, "guest_run", guest_run)
    assert judge.judge_batch([case], work)[0][1] == 0
    assert f"TWIN: no usable twin ({message[:150].replace(chr(10), ' ')})" in (
        work / f"{case['name']}.verdict.txt"
    ).read_text(encoding="ascii")


@pytest.mark.parametrize("width", around(160, 600))
@pytest.mark.parametrize("equal_params", [False, True])
def test_batch_explain_text_caps(monkeypatch, batch_setup, width, equal_params):
    case, work, _, _, _ = batch_setup
    monkeypatch.setenv("RVT_JUDGE1_EXPLAIN", "1")
    detail_width = width if equal_params else width - len("Class|key:  -> b")
    before, after = "a" * detail_width, "b" * (width if equal_params else 1)

    def guest_run(guest, year, file, loc, par, tag, wd, **kwargs):
        if file == case["orig"]:
            return dump() + f"ED 1 Class|{'key=' if not equal_params else ''}{before}\n"
        return dump({1: OTHER}) + f"ED 1 Class|{'key=' if not equal_params else ''}{after}\n"

    monkeypatch.setattr(judge, "guest_run", guest_run)
    assert judge.judge_batch([case], work)[0][1] == 1
    explanation = (
        f"params equal; tail {('Class|' + before)[-160:]!r} -> {('Class|' + after)[-160:]!r}"
        if equal_params else f"Class|key: {before} -> {after}"[:600]
    )
    assert f"EXPLAIN 1 Class: {explanation}" in (work / f"{case['name']}.verdict.txt").read_text(encoding="ascii").splitlines()


@pytest.mark.parametrize("count", around(8, 10))
@pytest.mark.parametrize("force", [False, True])
def test_batch_twin_proof_excerpts(monkeypatch, batch_setup, count, force):
    case, work, _, _, _ = batch_setup
    monkeypatch.setenv("RVT_JUDGE1_TWIN_FORCE", str(int(force)))
    monkeypatch.setenv("RVT_JUDGE1_TWIN", "1")
    case["exp"] = [{"kind": "rotate", "eid": 1, "deg": 0}]
    case["allowed"] = {1}
    ids = list(range(2, count + 2))

    def guest_run(guest, year, file, loc, par, tag, wd, **kwargs):
        if tag.startswith("j1t"):
            return "TWIN applied\n" + dump({eid: OTHER for eid in [1, *ids]})
        changed = tag.startswith("j1o") and not force
        return dump({eid: OTHER if changed else HASH for eid in [1, *ids]}) + "RB 1 loc=0 0 0 rotdeg=0\n"

    monkeypatch.setattr(judge, "guest_run", guest_run)
    assert judge.judge_batch([case], work)[0][1] == 0
    report = (work / f"{case['name']}.verdict.txt").read_text(encoding="ascii")
    if force:
        assert f"ids differing output vs twin (outside allowed, not volatile): {ids[:10]}" in report
    else:
        assert f"TWIN: {count} differing ids: {count} Revit-derived dependents {ids[:8]}" in report


@pytest.mark.parametrize("outcome", [0, 1, 2, 3])
@pytest.mark.parametrize("batch", [False, True])
def test_cli_verdict_codes(monkeypatch, tmp_path, batch_setup, capsys, outcome, batch):
    import builtins
    import runpy

    case, work, cache, _, _ = batch_setup
    monkeypatch.setenv("RVT_JUDGE1_CACHE", str(cache))
    batch_file = tmp_path / "cases"
    fields = [str(case["year"]), case["orig"], case["out"], "-", ""]
    batch_file.write_text("# synthetic cases\n\n" + "\t".join(fields) + "\n", encoding="ascii")
    arguments = ["--batch", str(batch_file)] if batch else fields
    monkeypatch.setattr(sys, "argv", [judge.__file__, *arguments, str(work)])
    real_open = builtins.open
    data = {case[key]: hashlib.sha256(payload(64, seed)).hexdigest() for key, seed in (("orig", 346), ("out", 347))}
    remote = {}
    results = {}

    def open_with_template(path, *args, **kwargs):
        if str(path).endswith("/tools/rvt_judge1.cs"):
            return io.BytesIO(payload(64)) if args == ("rb",) else io.StringIO("__TAG__")
        return real_open(path, *args, **kwargs)

    def put(path, destination, timeout):
        remote[destination] = path

    def gssh(command, timeout):
        if command.startswith("(Get-FileHash"):
            return data[remote[command.split("'")[1]]]
        return ""

    def run_job(year, port, cs, tag, timeout):
        control = tag.startswith("j1c")
        if control:
            results[tag] = "" if outcome == 3 else dump({} if outcome == 2 else None)
        else:
            results[tag] = dump(compare=(1, 0) if outcome == 1 else (0, 0))
        return ""

    def get(remote_path, path, timeout):
        tag = remote_path.rsplit("/", 1)[1].removesuffix("_j1.txt")
        with real_open(path, "w", encoding="ascii") as stream:
            stream.write(results[tag])

    monkeypatch.setattr(builtins, "open", open_with_template)
    monkeypatch.setitem(sys.modules, "guest", SimpleNamespace(
        vmlock=nullcontext, RD="/synthetic/lane/", down=lambda _: None,
        fresh=lambda _: 42, put=put, gssh=gssh, run_job=run_job, get=get,
    ))
    # run_path executes the entry point in a fresh namespace and adjusts sys.path.
    monkeypatch.setattr(sys, "path", sys.path.copy())
    with pytest.raises(SystemExit) as exc:
        runpy.run_path(judge.__file__, run_name="__main__")
    assert exc.value.code == (int(outcome != 0) if batch else outcome)
    output = capsys.readouterr().out
    label = ("PASS", "FAIL", "NOORACLE", "INFRA")[outcome]
    assert (f"'{label}': 1" if batch else f"JUDGE {label}") in output


@pytest.mark.parametrize("count", [
    0,
    pytest.param(1, marks=pytest.mark.xfail(
        strict=True, reason="EXPLAIN upgrades FAIL despite an undeclared element set change"
    )),
])
@pytest.mark.parametrize("delta", ["missing", "new"])
def test_explain_preserves_element_set_failures(monkeypatch, batch_setup, count, delta):
    case, work, _, _, _ = batch_setup
    monkeypatch.setenv("RVT_JUDGE1_EXPLAIN", "1")
    ids = list(range(2, count + 2))

    def guest_run(guest, year, file, loc, par, tag, wd, **kwargs):
        output = file == case["out"]
        hashes = {1: HASH if tag.startswith("j1c") else OTHER}
        if output == (delta == "new"):
            hashes.update(dict.fromkeys(ids, HASH))
        return dump(hashes)

    monkeypatch.setattr(judge, "guest_run", guest_run)
    assert judge.judge_batch([case], work)[0][1] == bool(count)


@pytest.mark.parametrize("argc", [0, 1, *around(5, 6)])
def test_cli_single_argument_threshold(monkeypatch, tmp_path, argc):
    import runpy

    args = ["2024", "orig.synthetic", "out.synthetic", "-", "", str(tmp_path), "extra"]
    monkeypatch.setattr(sys, "argv", [judge.__file__, *args[:argc]])
    monkeypatch.setattr(sys, "path", sys.path.copy())
    locks = []

    def lock():
        locks.append(True)
        raise RuntimeError("synthetic lane unavailable")

    monkeypatch.setitem(sys.modules, "guest", SimpleNamespace(vmlock=lock))
    # Intercept the first batch operation so explicit and default workdirs stay synthetic.
    import os

    workdirs = []

    def makedirs(path, exist_ok):
        workdirs.append(path)
        raise RuntimeError("synthetic workdir unavailable")

    monkeypatch.setattr(os, "makedirs", makedirs)
    if argc < 5:
        with pytest.raises(SystemExit, match="single:"):
            runpy.run_path(judge.__file__, run_name="__main__")
        assert not workdirs
    else:
        with pytest.raises(RuntimeError, match="synthetic workdir unavailable"):
            runpy.run_path(judge.__file__, run_name="__main__")
        assert workdirs == ([str(tmp_path)] if argc >= 6 else [os.path.expanduser("~/c4x-judge1/single")])
    assert not locks


@pytest.mark.parametrize("tries", WIDE)
def test_guest_wide_retry_count_with_early_return(tmp_path, guest_setup, tries):
    source, digest, _ = guest_setup
    attempts = []
    guest = SimpleNamespace(
        fresh=lambda year: attempts.append(year) or 42,
        put=lambda *args: None, gssh=lambda *args: digest,
        run_job=lambda *args: "RESULT fail synthetic",
        get=lambda *args: None,
    )
    result = judge.guest_run(guest, 2024, str(source), [], [], "tag", tmp_path, tries=tries)
    assert result == ("RESULT fail synthetic" if tries > 0 else None)
    assert attempts == ([2024] if tries > 0 else [])


@pytest.mark.parametrize("argc", [
    pytest.param(1, marks=pytest.mark.xfail(
        strict=True, raises=IndexError, reason="--batch without CASES.tsv raises IndexError"
    )),
    2, 3, 4,
])
def test_cli_batch_argument_positions(monkeypatch, tmp_path, argc):
    import builtins
    import os
    import runpy

    listing = tmp_path / "cases"
    work = tmp_path / "work"
    args = ["--batch", str(listing), str(work), "extra"]
    monkeypatch.setattr(sys, "argv", [judge.__file__, *args[:argc]])
    monkeypatch.setattr(sys, "path", sys.path.copy())
    monkeypatch.setattr(judge.time, "time", lambda: 345)
    real_open = builtins.open
    seen = []

    def batch_open(path, *args, **kwargs):
        if str(path) == str(listing):
            return io.StringIO("# synthetic empty batch\n")
        return real_open(path, *args, **kwargs)

    def makedirs(path, exist_ok):
        seen.append(path)
        raise RuntimeError("synthetic workdir unavailable")

    monkeypatch.setattr(builtins, "open", batch_open)
    monkeypatch.setattr(os, "makedirs", makedirs)
    monkeypatch.setitem(sys.modules, "guest", SimpleNamespace())
    if argc == 1:
        with pytest.raises(SystemExit, match="CASES.tsv"):
            runpy.run_path(judge.__file__, run_name="__main__")
        assert seen == []
    else:
        with pytest.raises(RuntimeError, match="synthetic workdir unavailable"):
            runpy.run_path(judge.__file__, run_name="__main__")
        assert seen == ([str(work)] if argc >= 3 else [os.path.expanduser("~/c4x-judge1/batch_345")])
