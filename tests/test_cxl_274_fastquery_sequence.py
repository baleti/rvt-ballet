"""Seeded state transitions for fastquery, using synthetic streams only."""

import ctypes
import ctypes.util
import gzip
import io
import os
import random
import struct
import sys
from types import SimpleNamespace

import pytest

from rvtballet import fastquery as fq


@pytest.fixture(autouse=True)
def isolated_state(monkeypatch):
    monkeypatch.setattr(fq, "_G", {})
    monkeypatch.setattr(fq, "_LD", [])
    monkeypatch.setenv("RVT_Q_ZLIB", "1")
    before = {
        key: len(value)
        for key, value in vars(fq).items()
        if isinstance(value, (dict, list, set)) and not key.startswith("__")
    }
    yield
    for key, size in before.items():
        if key not in {"_G", "_LD"}:
            assert len(getattr(fq, key)) == size


def operations(rng, *cases):
    """Shuffle balanced blocks so every transition is exercised in 24 steps."""
    assert 24 % len(cases) == 0
    actions = list(cases) * (24 // len(cases))
    rng.shuffle(actions)
    return actions


def fd_count():
    return len(os.listdir("/proc/self/fd"))


def test_backend_and_worker_environment_sequence(monkeypatch):
    rng = random.Random(274)
    native = SimpleNamespace(
        libdeflate_alloc_decompressor=SimpleNamespace(),
        libdeflate_deflate_decompress_ex=SimpleNamespace(),
        libdeflate_crc32=SimpleNamespace(),
    )
    probes = []
    available = True

    def load(name):
        probes.append(name)
        if not available:
            raise OSError(name)
        return native

    monkeypatch.setattr(ctypes, "CDLL", load)
    monkeypatch.setattr(ctypes.util, "find_library", lambda name: None)
    monkeypatch.setattr(os, "cpu_count", lambda: 8)
    monkeypatch.setenv("RVT_Q_MEM_GB", "0.5")
    monkeypatch.delenv("RVT_Q_WORKERS", raising=False)
    force_zlib = True
    cold = object()
    cached = cold

    for action in operations(rng, "reset", "toggle", "available", "workers"):
        if action == "reset":
            fq._LD.clear()
            cached = cold
        elif action == "toggle":
            force_zlib = not force_zlib
            if force_zlib:
                monkeypatch.setenv("RVT_Q_ZLIB", "1")
            else:
                monkeypatch.delenv("RVT_Q_ZLIB")
        elif action == "available":
            available = not available
        else:
            worker_setting = rng.choice(["0", "2", "bad"])
            monkeypatch.setenv("RVT_Q_WORKERS", worker_setting)
            for _ in range(2):
                if worker_setting == "bad":
                    with pytest.raises(ValueError):
                        fq._workers()
                else:
                    assert fq._workers() == {"0": 3, "2": 2}[worker_setting]
            continue

        before = len(probes)
        probing = cached is cold and not force_zlib
        if cached is cold:
            cached = (native, ctypes) if not force_zlib and available else None
        # NOTE: RVT_Q_ZLIB is consulted only on a cold backend cache.
        first = fq._libdeflate()
        assert first == cached
        assert fq._libdeflate() is first
        assert (len(probes) > before) == probing
        assert fq._LD == [cached]
        assert fq._G == {}


def test_schema_and_owner_cache_sequence():
    np = pytest.importorskip("numpy")
    rng = random.Random(275)
    owner = {}
    cached = set()
    for action in operations(rng, "reset", "views", "groups", "owners"):
        if action == "reset" or "cls" not in fq._G:
            suffix = str(rng.randrange(1_000_000))
            schema = [
                {"name": "DBView"}, {"name": "View" + suffix, "parent": 12},
                {"name": "ElementGroup"}, {"name": "Group" + suffix, "parent": 14},
                {"name": "ElementGroupType"}, {"name": "Unrelated"},
            ]
            fq._G.clear()
            fq._G["cls"] = schema
            views = {"DBView", "View" + suffix}
            groups = {"ElementGroup", "ElementGroupType", "Group" + suffix}
            owner = {}
            cached = {"cls"}
        if action == "views":
            assert fq._view_classes() == fq._view_classes() == views
            cached.add("views")
        elif action == "groups":
            assert fq._group_classes() == fq._group_classes() == groups
            cached.add("groups")
        elif action == "owners":
            ids = rng.sample(range(1, 8), rng.randrange(1, 8))
            vals = rng.sample(range(10, 30), len(ids))
            owner = dict(zip(ids, vals))
            fq._owner_map(np.array(ids, dtype=np.uint64), np.array(vals, dtype=np.uint64))
            cached.update(("own_ids", "own_vals"))
            assert len(fq._G["own_ids"]) == len(fq._G["own_vals"]) == len(owner)
        probe = rng.randrange(1, 9)
        assert fq.owner_of(probe) == fq.owner_of(probe) == owner.get(probe)
        assert fq._G.keys() == cached
        assert fq._LD == []


def partition(rng, damage=None):
    """Build a tiny partition with two Revit-framed gzip members."""
    bodies = [rng.randbytes(rng.randrange(40, 96)) for _ in range(2)]
    stored = bytearray()
    segments = []
    for index, body in enumerate(bodies):
        member = bytearray(gzip.compress(body, mtime=0))
        if index == 1 and damage == "crc":
            member[-8] ^= 1
        elif index == 1 and damage == "isize":
            member[-4] ^= 1
        member.extend(rng.randbytes(8))
        segments.append((len(stored) + 24, len(member), len(body)))
        stored.extend(struct.pack("<6I", 0, 0, len(member), len(body), 0, 0))
        stored.extend(member)

    blob = bytes(stored)
    ole = SimpleNamespace(
        direntries=[SimpleNamespace(size=len(blob))],
        sectorsize=512,
        minisectorcutoff=4096,
        _find=lambda name: 0,
        openstream=lambda name: io.BytesIO(blob),
    )
    return fq.Stream(ole, "Partitions/Test"), segments, bodies


@pytest.mark.parametrize("seed", [274, 104729])
def test_engine_walk_reset_and_damage_sequence(seed, monkeypatch):
    rng = random.Random(seed)
    # The stream is in memory, so no worker file or allocator setup is needed.
    monkeypatch.setattr(fq, "_winit", lambda: None)
    warm = False
    for action in operations(rng, "reset", "clean", "crc", "error"):
        if action == "reset":
            fq._G.clear()
            fq._LD.clear()
            warm = False
        stream, segs, _ = partition(rng, action)
        fq._G.update(fd=None, pns=["Test"], streams={"Test": stream}, rd=None, damaged=0)
        engine = fq.Engine(1, lambda message: None)
        engine.plan_kw = {"task_mb": 1, "ovl": 1}
        try:
            for repetition in (1, 2):
                if action == "error":
                    with pytest.raises(KeyError, match="Missing"):
                        fq._job(("walk", 0, "Missing"))
                    assert fq._G["damaged"] == 0
                else:
                    table, tasks, results = engine.walk_and_decode([], False)
                    assert table == {"Test": segs}
                    assert tasks == {(0, 0): ((0, 0), "Test", segs, 2)}
                    assert results == {(0, 0): ([], [], None)}
                    assert fq._G["damaged"] == repetition * (action == "crc")
                    warm = True
        finally:
            engine.close()
        assert fq._G.keys() == {"fd", "pns", "streams", "rd", "damaged"}
        assert len(fq._G["streams"]) == 1
        assert fq._LD == ([None] if warm else [])


@pytest.mark.skipif(sys.platform != "linux" or not os.path.isdir("/proc/self/fd"),
                    reason="descriptor count requires Linux procfs")
def test_consistency_and_handle_reset_sequence(tmp_path, monkeypatch):
    rng = random.Random(276)
    path = tmp_path / "synthetic"
    path.write_bytes(rng.randbytes(32))
    monkeypatch.setattr(fq, "_winit", lambda: None)
    baseline = fd_count()
    current = None
    try:
        for action in operations(rng, "reset", "check", "write", "replace"):
            if current is None or action == "reset":
                if current is not None:
                    current.close()
                current = path.open("rb")
                st = os.fstat(current.fileno())
                fq._G.update(fd=current.fileno(), path=path,
                             st0=(st.st_size, st.st_mtime_ns, st.st_ino, st.st_dev))
                changed = False
            if action == "write":
                with path.open("ab") as writer:
                    writer.write(rng.randbytes(1))
                changed = True
            elif action == "replace":
                replacement = tmp_path / "replacement"
                replacement.write_bytes(rng.randbytes(32))
                replacement.replace(path)
                changed = True

            # Exercise the consistency check through the engine cleanup path.
            engine = fq.Engine(1, lambda message: None)
            for _ in range(2):
                if changed:
                    with pytest.raises(fq.FileChanged):
                        engine.close()
                else:
                    assert engine.close() is None
            assert fd_count() == baseline + 1
            assert fq._G.keys() == {"fd", "path", "st0"}
            assert fq._LD == []
    finally:
        if current is not None:
            current.close()
    assert fd_count() == baseline


@pytest.mark.xfail(strict=True, raises=AssertionError, reason="gzip ISIZE mismatch is ignored")
def test_inflate_run_reports_wrong_isize():
    stream, segs, bodies = partition(random.Random(277), "isize")
    bad = []
    sizes = []
    assert fq.inflate_run(stream.small, 0, segs, sizes, bad) == b"".join(bodies)
    assert sizes == list(map(len, bodies))
    assert bad == [segs[1][0]]


@pytest.mark.xfail(strict=True, raises=AssertionError, reason="Engine.run drops damage counts")
def test_engine_followup_pass_preserves_damage(monkeypatch):
    stream, segs, _ = partition(random.Random(278), "crc")
    fq._G.update(fd=None, streams={"Test": stream}, rd=None, damaged=0)
    monkeypatch.setattr(fq, "_winit", lambda: None)
    engine = fq.Engine(1, lambda message: None)
    job = ((0, 0), "Test", segs, 2, [], False, None)
    try:
        # Establish that the worker detects the CRC error before aggregation.
        assert fq._job(("dec",) + job)[1][3][3] == 1
        assert engine.run([job], "headers") == {(0, 0): ([], [], None)}
    finally:
        engine.close()
    assert fq._G["damaged"] == 1


def test_cli_retry_and_output_sequence(tmp_path, monkeypatch, capsys):
    rng = random.Random(279)
    path = tmp_path / "synthetic"
    path.write_bytes(rng.randbytes(32))
    sleeps = []
    monkeypatch.setattr(fq.time, "sleep", sleeps.append)
    monkeypatch.delenv("RVT_Q_NO_DAMAGE_RETRY", raising=False)
    monkeypatch.delenv("RVT_Q_TRACE", raising=False)
    attempts = []

    def query(args, say, log):
        outcome = attempts.pop(0)
        fq._G["damaged"] = int(outcome == "crc")
        say(outcome)
        if outcome == "torn":
            raise fq.FileChanged(args.file, "synthetic save")
        if outcome == "error":
            raise OSError("synthetic read error")
        return 0

    monkeypatch.setattr(fq, "_query", query)
    # Each row is a reference trace (outcomes, status, published lines).
    traces = {
        "clean": (["clean"], 0, ["clean"]),
        "error": (["error"], 1, []),
        "retry": (["torn", "crc", "clean"], 0, ["clean"]),
        "damage": (["crc", "crc", "crc"], 3, ["crc"]),
        "torn": (["torn", "torn", "torn"], 75, []),
        "reset": (["clean"], 0, ["clean"]),
    }
    monkeypatch.setenv("RVT_Q_RETRIES", "2")
    for action in operations(rng, *traces):
        script, status, output = traces[action]
        if action == "reset":
            fq._G.clear()
        for _ in range(2):
            attempts[:] = script
            sleeps.clear()
            lines = []
            assert fq._main(["grids", str(path)], lines.append) == status
            assert lines == output
            assert attempts == []
            assert sleeps == [2] * (len(script) - 1)
            assert fq._G == {"damaged": int(script[-1] == "crc")}
            assert fq._LD == []
            capsys.readouterr()
