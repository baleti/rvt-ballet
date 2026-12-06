"""Counterexamples for individual source mutations in the offline judge."""
import random
import sys
from contextlib import nullcontext
from pathlib import Path
from types import ModuleType, SimpleNamespace

import pytest


SOURCE_PATH = Path(__file__).resolve().parents[1] / "tools" / "rvt_judge1.py"


@pytest.fixture
def load_judge(monkeypatch):
    oracle = ModuleType("rvt_expect_check")
    oracle.parse_loc = oracle.parse_par = lambda text: text
    oracle.evaluate = lambda exp, views, emit: (len(exp), 0)
    monkeypatch.setitem(sys.modules, oracle.__name__, oracle)
    monkeypatch.setattr(sys, "path", sys.path[:])
    source = SOURCE_PATH.read_text(encoding="utf-8")

    def load(old=None, new=None):
        code = source
        if old is not None:
            assert code.count(old) == 1, old
            code = code.replace(old, new, 1)
        judge = ModuleType("judge_under_test")
        judge.__file__ = str(SOURCE_PATH)
        exec(compile(code, str(SOURCE_PATH), "exec"), judge.__dict__)
        return judge

    return load, oracle


def check_mutation(load, old, new, observe, expected):
    assert observe(load()) == expected
    mutant = load(old, new)
    actual = observe(mutant)
    # Evaluate outside the raises block: an exception in the mutant does not
    # count as a behavioral kill by this assertion.
    with pytest.raises(AssertionError):
        assert actual == expected


def report(hashes=None, *, result="RESULT ok", compare="COMPARE only_original=0 only_resaved=0",
           bbox="BBOXNULL 0", extra=""):
    if hashes is None:
        hashes = {10: hashes_for(1)[0]}
    eh = [f"EH {eid} {value}" for eid, value in hashes.items()]
    return "\n".join([result, compare, bbox, *eh, extra, ""])


def hashes_for(count):
    rng = random.Random(204)
    return [rng.randbytes(4).hex() for _ in range(count)]


@pytest.mark.parametrize(
    "old,new,changes,field,expected",
    [
        pytest.param("'raw_ok': 'RESULT ok' in txt", "'raw_ok': 'RESULT ok' not in txt",
                     {"result": "RESULT fail synthetic"}, "opened", False, id="result-ok"),
        pytest.param("r['cmp'] == ('0', '0')", "r['cmp'] is not None",
                     {"compare": "COMPARE only_original=0 only_resaved=1"},
                     "opened", False, id="compare-zero"),
        pytest.param("and r['bboxnull'] is not None ", "",
                     {"bbox": ""}, "opened", False, id="bbox-required"),
        pytest.param("and 'CorruptModel' not in txt ", "",
                     {"extra": "CorruptModelException"}, "opened", False, id="corrupt-model"),
        pytest.param("and not any('Repair' in d for d in r['dialogs'])", "",
                     {"extra": "DIALOG PreRepairNotice"}, "opened", False, id="repair-dialog"),
        pytest.param(" if not l.startswith('Warning')", "",
                     {"extra": "FAILURE Warning synthetic\nFAILURE Error synthetic"},
                     "failures", ["Error synthetic"], id="warning-filter"),
        pytest.param("if l.startswith(('RB ', 'TF '))", "if l.startswith('RB ')",
                     {"extra": "RB sample\nTF frame\nRBP parameter"},
                     "loc", "RB sample\nTF frame", id="frame-readback"),
        pytest.param("if l.startswith('RBP ')", "if l.startswith('RB ')",
                     {"extra": "RB sample\nRBP parameter"},
                     "par", "RB parameter", id="parameter-readback"),
    ],
)
def test_parse_mutations(load_judge, old, new, changes, field, expected):
    load, _ = load_judge
    check_mutation(load, old, new, lambda judge: judge.parse(report(**changes))[field], expected)


@pytest.mark.parametrize(
    "old,new,control,output,allowed,failed_readback,expected",
    [
        pytest.param("if not c['raw_ok'] or not c['eh']:", "if not c['raw_ok']:",
                     {"hashes": {}}, {"bbox": ""}, set(), False, (2, "control did not produce"),
                     id="control-dump-required"),
        pytest.param("if not c['opened']:", "if c['opened']:",
                     {"bbox": ""}, {}, set(), False, (2, "control itself"),
                     id="control-open-required"),
        pytest.param("if not o['opened']:", "if o['opened']:",
                     {}, {"bbox": ""}, set(), False, (1, "output open"), id="output-open-required"),
        pytest.param("o['bboxnull'] != c['bboxnull']", "o['bboxnull'] != 0",
                     {"bbox": "BBOXNULL 1"}, {"bbox": "BBOXNULL 1"}, set(), False,
                     (0, "control and output"), id="bbox-relative"),
        pytest.param("if nd: return", "if not nd: return",
                     {"extra": "DIALOG Existing"}, {"extra": "DIALOG Existing\nDIALOG New"},
                     set(), False, (1, "output shows dialogs"), id="new-dialog"),
        pytest.param("if nf: return", "if not nf: return",
                     {"extra": "FAILURE Error Existing"}, {"extra": "FAILURE Error New"},
                     set(), False, (1, "output shows non-warning failures"), id="new-failure"),
        pytest.param("if nfail: return", "if not nfail: return",
                     {}, {}, set(), True, (1, "readback"), id="readback-failure"),
        pytest.param("if missing_new: return", "if not missing_new: return",
                     {}, {}, {20}, False, (1, "ADD:"), id="expected-addition"),
        pytest.param("bad_a = only_a - allowed", "bad_a = only_a",
                     {"hashes": dict(zip((10, 11), hashes_for(2)))},
                     {}, {11}, False, (0, "control and output"), id="allowed-deletion"),
        pytest.param("bad = diff - allowed - vol", "bad = diff - allowed",
                     {"extra": "VOLATILE 10"}, {"hashes": {10: hashes_for(2)[1]}},
                     set(), False, (0, "control and output"), id="volatile-difference"),
        pytest.param("only_b = only_b - allowed      # ADD", "only_b = only_b      # ADD",
                     {}, {"hashes": dict(zip((10, 20), hashes_for(2)))},
                     {20}, False, (0, "control and output"), id="allowed-addition"),
    ],
)
def test_verdict_mutations(load_judge, old, new, control, output, allowed, failed_readback, expected):
    load, oracle = load_judge
    oracle.evaluate = lambda exp, views, emit: (0, int(failed_readback))

    def observe(judge):
        code, why = judge.verdict(
            judge.parse(report(**control)), judge.parse(report(**output)), [{}], allowed, lambda line: None
        )
        return code, why[:len(expected[1])]

    check_mutation(load, old, new, observe, expected)


@pytest.mark.parametrize(
    "old,new,extra,wrong_hash,expected",
    [
        pytest.param("len(ok) < 2 * len(shifted)", "len(ok) <= 2 * len(shifted)",
                     (11, 12, 13), False, 1, id="third-generated-id"),
        pytest.param("nxt = top + 1", "nxt = top + 2",
                     (11, 12), False, 0, id="first-generated-id"),
        pytest.param("k == nxt and b[k] == gen_h", "b[k] == gen_h",
                     (12,), False, 1, id="generated-id-gap"),
        pytest.param("and b[k] == gen_h and len(ok)", "and len(ok)",
                     (11,), True, 1, id="generated-hash"),
    ],
)
def test_generated_block_mutations(load_judge, old, new, extra, wrong_hash, expected):
    load, _ = load_judge
    generic, edited, unrelated = hashes_for(3)
    control = report({10: generic})
    output = report({10: edited, **dict.fromkeys(extra, unrelated if wrong_hash else generic)})

    def observe(judge):
        return judge.verdict(judge.parse(control), judge.parse(output), [], {10}, lambda line: None)[0]

    check_mutation(load, old, new, observe, expected)


@pytest.mark.parametrize(
    "old,new,twin_kind,second_kind,noise,expected",
    [
        pytest.param("pt.get(k) == po['eh'][k]", "pt.get(k) != po['eh'][k]",
                     "edited", None, set(), ([10], [], []), id="dependent-twin-hash"),
        pytest.param("elif pe and pt is not None and", "elif pe and pt is None and",
                     "original", "original", {"Curve"}, ([], [10], []), id="transient-usable-twin"),
        pytest.param("and pe['eh'].get(k) == pc['eh'][k] ", "",
                     "other", "other", {"Curve"}, ([], [], [10]), id="transient-settled-control"),
        pytest.param("and pt.get(k) == pe['eh'][k] ", "",
                     "other", "original", {"Curve"}, ([], [], [10]), id="transient-settled-twin"),
        pytest.param("and po['ec'].get(k) in volcls", "",
                     "original", "original", {"Other"}, ([], [], [10]), id="transient-noise-class"),
    ],
)
def test_classify_mutations(load_judge, old, new, twin_kind, second_kind, noise, expected):
    load, _ = load_judge
    values = dict(zip(("original", "edited", "other"), hashes_for(3)))
    control = {"eh": {10: values["original"]}}
    output = {"eh": {10: values["edited"]}, "ec": {10: "Curve"}}
    second = {"eh": {10: values[second_kind]}} if second_kind else None
    twin = {10: values[twin_kind]}
    check_mutation(
        load, old, new,
        lambda judge: judge.classify_extra([10], control, output, second, twin, noise),
        expected,
    )


@pytest.mark.parametrize(
    "old,new,value,kind,expected",
    [
        pytest.param(" and '|' not in str(e['value'])", "", "a|b", "String", "", id="pipe"),
        pytest.param(" and RS not in str(e['value'])", "", "a\x1eb", "String", "", id="record-separator"),
        pytest.param("('Integer', 'Double', 'String')", "('Integer', 'Double')",
                     "sample", "String", "param|10|Label|sample", id="supported-type"),
    ],
)
def test_twin_string_mutations(load_judge, old, new, value, kind, expected):
    load, _ = load_judge
    exp = [{"kind": "param", "eid": 10, "name": "Label", "value": value, "type": kind}]
    check_mutation(load, old, new, lambda judge: judge.twin_string(exp), expected)


@pytest.mark.parametrize(
    "defect",
    [
        pytest.param("missing", marks=pytest.mark.xfail(
            strict=True, reason="EXPLAIN promotion ignores undeclared missing elements")),
        pytest.param("new", marks=pytest.mark.xfail(
            strict=True, reason="EXPLAIN promotion ignores undeclared new elements")),
        pytest.param("beyond_limit", marks=pytest.mark.xfail(
            strict=True, reason="EXPLAIN promotion ignores differences beyond its 20-id probe")),
    ],
)
def test_batch_explain_does_not_clear_unproven_differences(load_judge, monkeypatch, tmp_path, defect):
    load, _ = load_judge
    judge = load()
    guest = SimpleNamespace(vmlock=nullcontext, RD="synthetic")
    monkeypatch.setitem(sys.modules, "guest", guest)
    monkeypatch.setattr(judge, "CACHE", str(tmp_path / "cache"))
    monkeypatch.setenv("RVT_WARM", "0")
    monkeypatch.setenv("RVT_JUDGE1_NOISE", "0")
    monkeypatch.setenv("RVT_JUDGE1_EXPLAIN", "1")
    monkeypatch.setenv("RVT_JUDGE1_TWIN", "0")
    monkeypatch.delenv("RVT_JUDGE1_TWIN_FORCE", raising=False)
    monkeypatch.setenv("RVT_JUDGE1_LEDGER", str(tmp_path / "ledger.jsonl"))

    original, edited, script = hashes_for(3)
    file_hashes = {"synthetic-orig": original, "synthetic-out": edited, judge.CS: script}
    monkeypatch.setattr(judge, "sha", file_hashes.__getitem__)
    count = 21 if defect == "beyond_limit" else 1
    changed = range(1, count + 1)
    control = {**dict.fromkeys(changed, original), 100: original}
    output = {**dict.fromkeys(changed, edited), 100: original}
    if defect == "missing":
        del output[100]
    elif defect == "new":
        output[101] = edited

    def guest_run(_guest, _year, _file, _loc, _par, tag, _wd, *, ed=()):
        if tag.startswith("j1c"):
            return report(control)
        if tag.startswith("j1x"):
            assert list(ed) == list(changed)[:20]
            return report(control | dict.fromkeys(ed, edited))
        assert tag.startswith(("j1o", "j1y"))
        return report(output)

    monkeypatch.setattr(judge, "guest_run", guest_run)
    case = dict(year=2024, orig="synthetic-orig", out="synthetic-out", name=defect, exp=[], allowed=set())
    assert judge.verdict(judge.parse(report(control)), judge.parse(report(output)), [], set())[0] == 1
    _, code, why = judge.judge_batch([case], str(tmp_path))[0]
    assert code == 1, why
