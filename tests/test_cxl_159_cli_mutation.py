"""Run each contract on pristine CLI source and on one source mutant."""

import io
import json
from pathlib import Path
import posixpath
import random
from types import ModuleType, SimpleNamespace

import pytest


SOURCE = Path(__file__).resolve().parents[1] / "rvtballet" / "cli.py"


@pytest.fixture
def load_cli(tmp_path, monkeypatch):
    import rvtballet

    modules = {
        "reader": SimpleNamespace(
            CACHE_DIR="/cache", reader_stamp=lambda: "reader-v1",
            viewer_stamp=lambda: "viewer-v1",
        ),
        "plat": SimpleNamespace(),
        "server": SimpleNamespace(),
    }
    for name, module in modules.items():
        monkeypatch.setattr(rvtballet, name, module, raising=False)

    source = SOURCE.read_text(encoding="utf-8")
    monkeypatch.delenv("RVT_BIG_MB", raising=False)
    monkeypatch.delenv("RVT_FORCE_BIG", raising=False)

    def load(mutation=None):
        code = source
        destination = tmp_path / "cli.py"
        if mutation is not None:
            before, after = mutation
            assert code.count(before) == 1, before
            assert before != after
            code = code.replace(before, after, 1)
        destination.write_text(code, encoding="utf-8")
        module = ModuleType("rvtballet._cxl159_cli")
        module.__file__ = str(destination)
        exec(compile(destination.read_text(encoding="utf-8"), str(destination), "exec"),
             module.__dict__)
        return module

    return load


def detects_mutation(load_cli, mutation, contract):
    contract(load_cli())
    mutant = load_cli(mutation)
    # Only an assertion in the behavioral contract counts as a kill.
    with pytest.raises(AssertionError):
        contract(mutant)


PROJECT = "/input/sample.rvt"
MODEL_ROOT = "/cache/models"
SAMPLE_SIZE = 1536


def cache_candidate(**changes):
    record = dict(src=PROJECT, size=SAMPLE_SIZE, mtime=0.0, built=10)
    record.update(changes)
    return record, {"phase": "done"}


def install_cache(cli, entries, *, root_exists=True, missing_input=False):
    def getsize(path):
        if missing_input:
            raise FileNotFoundError(path)
        return SAMPLE_SIZE

    def listdir(path):
        if path != MODEL_ROOT or not root_exists:
            pytest.fail("unexpected directory scan")
        return list(entries)

    def open_json(path):
        name, filename = path.split("/")[-2:]
        summary, meta = entries[name]
        return io.StringIO(json.dumps({"summary.json": summary, "meta.json": meta}[filename]))

    cli.os = SimpleNamespace(
        path=SimpleNamespace(
            join=posixpath.join, basename=posixpath.basename, splitext=posixpath.splitext,
            abspath=posixpath.abspath, getsize=getsize, getmtime=lambda path: 0.0,
            isdir=lambda path: root_exists and path == MODEL_ROOT,
        ),
        listdir=listdir,
    )
    cli.open = open_json


@pytest.mark.parametrize("before,after,name,changes,phase,accepted", [
    pytest.param("not n.startswith(base) or ", "", "other-a", {}, "done", False, id="basename-prefix"),
    pytest.param(" or n.endswith('.tmp')", "", "sample-a.tmp", {}, "done", False, id="temporary-directory"),
    pytest.param("sm.get('src') != ap or ", "", "sample-a", {"src": "/other/sample.rvt"}, "done", False,
                 id="source-path"),
    pytest.param("sm.get('size') != sz or ", "", "sample-a", {"size": SAMPLE_SIZE + 1}, "done", False,
                 id="source-size"),
    pytest.param("> 1e-3", ">= 1e-3", "sample-a", {"mtime": 0.001}, "done", True,
                 id="mtime-inclusive-boundary"),
    pytest.param("> 1e-3", "> 2e-3", "sample-a", {"mtime": -0.001001}, "done", False,
                 id="mtime-outside-tolerance"),
    pytest.param(").get('phase') != 'done': continue", ").get('phase') == 'done': continue",
                 "sample-a", {}, "building", False, id="incomplete-phase"),
])
def test_cache_candidate_filter(load_cli, before, after, name, changes, phase, accepted):
    summary, meta = cache_candidate(**changes)
    meta["phase"] = phase
    expected = posixpath.join(MODEL_ROOT, name) if accepted else None

    def contract(cli):
        install_cache(cli, {name: (summary, meta)})
        assert cli.best_cached(PROJECT) == expected

    detects_mutation(load_cli, (before, after), contract)


def test_cache_uses_newest_build(load_cli):
    def contract(cli):
        install_cache(cli, {
            "sample-old": cache_candidate(built=10),
            "sample-new": cache_candidate(built=30),
            "sample-middle": cache_candidate(built=20),
        })
        assert cli.best_cached(PROJECT) == MODEL_ROOT + "/sample-new"

    detects_mutation(load_cli, ("> best[0]", "< best[0]"), contract)


def test_cache_keeps_first_build_on_tie(load_cli):
    def contract(cli):
        install_cache(cli, {"sample-a": cache_candidate(), "sample-b": cache_candidate()})
        assert cli.best_cached(PROJECT) == MODEL_ROOT + "/sample-a"

    detects_mutation(load_cli, ("> best[0]", ">= best[0]"), contract)


def test_cache_recovers_after_malformed_metadata(load_cli):
    def contract(cli):
        install_cache(cli, {
            "sample-broken": ([], {"phase": "done"}),
            "sample-good": cache_candidate(),
        })
        assert cli.best_cached(PROJECT) == MODEL_ROOT + "/sample-good"

    detects_mutation(load_cli, ("except Exception: continue", "except Exception: return None"),
                     contract)


def test_cache_accepts_legacy_record_without_mtime(load_cli):
    def contract(cli):
        summary, meta = cache_candidate()
        del summary["mtime"]
        install_cache(cli, {"sample-legacy": (summary, meta)})
        # NOTE: Legacy summaries can omit mtime despite the docstring's same-mtime rule.
        assert cli.best_cached(PROJECT) == MODEL_ROOT + "/sample-legacy"

    detects_mutation(load_cli, ("sm.get('mtime') is not None and ", ""), contract)


def test_cache_returns_none_when_source_stat_fails(load_cli):
    def contract(cli):
        install_cache(cli, {"sample-a": cache_candidate()}, missing_input=True)
        assert cli.best_cached(PROJECT) is None

    detects_mutation(load_cli, ("except OSError: return None", "except OSError: return ap"),
                     contract)


@pytest.mark.parametrize("error,expected,before,after", [
    pytest.param(ValueError("gzip"), "the file looks truncated or corrupted (ValueError: gzip)",
                 "'gzip' in t or ", "", id="gzip"),
    pytest.param(ValueError("zlib"), "the file looks truncated or corrupted (ValueError: zlib)",
                 "'zlib' in t or ", "", id="zlib"),
    pytest.param(ValueError("Incorrect header"),
                 "the file looks truncated or corrupted (ValueError: Incorrect header)",
                 "'Incorrect header' in t or ", "", id="incorrect-header"),
    pytest.param(ValueError("TRUNCATED"),
                 "the file looks truncated or corrupted (ValueError: TRUNCATED)",
                 "'truncated' in t.lower()", "'truncated' in t", id="case-insensitive"),
    pytest.param(ValueError("NotOleFile"), "not a Revit file (ValueError: NotOleFile)",
                 "if 'NotOleFile' in t:", "if 'NotOleFile' not in t:", id="not-ole"),
    pytest.param(MemoryError("allocation"), "out of memory while reading this file",
                 "if isinstance(ex, MemoryError):", "if not isinstance(ex, MemoryError):",
                 id="memory-error"),
    pytest.param(ValueError("gzip" + "x" * 115),
                 "the file looks truncated or corrupted (ValueError: gzip" + "x" * 104 + ")",
                 "corrupted (%s)' % t[:120]", "corrupted (%s)' % t[:119]", id="corrupt-message-limit"),
    pytest.param(ValueError("x" * 189), "ValueError: " + "x" * 188,
                 "return t[:200]", "return t[:199]", id="fallback-message-limit"),
])
def test_friendly_error(load_cli, error, expected, before, after):
    def contract(cli):
        assert cli.friendly_error(error) == expected

    detects_mutation(load_cli, (before, after), contract)


@pytest.mark.xfail(strict=True, reason="NaN cached timestamp passes the mtime comparison")
def test_cache_rejects_nonfinite_mtime(load_cli):
    cli = load_cli()
    install_cache(cli, {
        "sample-good": cache_candidate(),
        "sample-invalid": cache_candidate(mtime=float("nan"), built=20),
    })
    assert cli.best_cached(PROJECT) == MODEL_ROOT + "/sample-good"


@pytest.mark.parametrize("before,after,extra,size,expected", [
    pytest.param("> BIG_MB * 1e6", ">= BIG_MB * 1e6", [], SAMPLE_SIZE, 0,
                 id="threshold-is-inclusive"),
    pytest.param("> BIG_MB * 1e6", "> BIG_MB * 1e6 + 1", [], SAMPLE_SIZE + 1, 3,
                 id="reject-one-byte-over"),
    pytest.param("and not a.force and", "and a.force and", ["--force"], SAMPLE_SIZE + 1, 0,
                 id="force-bypasses-limit"),
    pytest.param("len(big) == len(a.files)", "len(big) > len(a.files)", [], SAMPLE_SIZE + 1, 3,
                 id="all-oversize-exits"),
])
def test_open_size_guard(load_cli, before, after, extra, size, expected):
    def contract(cli):
        # Supply size metadata only. Input header validation has its own suite.
        cli.BIG_MB = SAMPLE_SIZE / 1e6
        cli.check_input = lambda path: None
        cli.os = SimpleNamespace(
            environ={},
            path=SimpleNamespace(exists=lambda path: True, getsize=lambda path: size,
                                 basename=posixpath.basename),
        )
        prepared = []
        cli.prepare = prepared.extend
        try:
            cli.main(["open", PROJECT, "--prepare", *extra])
        except SystemExit as error:
            status = error.code
        else:
            status = 0
        assert status == expected
        assert prepared == ([PROJECT] if expected == 0 else [])

    detects_mutation(load_cli, (before, after), contract)


def test_cache_survivor_equivalent_return_guard(load_cli):
    mutation = ("return best[1] if best else None",
                "return best[1] if best is not None else None")
    for candidate in (load_cli(), load_cli(mutation)):
        for entries, expected in (
            ({}, None),
            ({"sample-a": cache_candidate()}, MODEL_ROOT + "/sample-a"),
        ):
            install_cache(candidate, entries)
            assert candidate.best_cached(PROJECT) == expected


def test_input_probe_reads_full_signature(load_cli):
    # The fixed format signature precedes a deterministic synthetic payload.
    data = bytes.fromhex("D0CF11E0A1B11AE1") + random.Random(159).randbytes(1536)

    def contract(cli):
        cli.open = lambda path, mode: io.BytesIO(data)
        cli.os = SimpleNamespace(path=SimpleNamespace(
            exists=lambda path: True, isdir=lambda path: False,
            getsize=lambda path: len(data), basename=posixpath.basename,
        ))
        assert cli.check_input(PROJECT) is None

    detects_mutation(load_cli, ("head = f.read(8)", "head = f.read(7)"), contract)
