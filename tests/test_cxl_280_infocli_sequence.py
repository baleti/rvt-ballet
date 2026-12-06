"""Stateful infocli tests using synthetic scan and process boundaries."""
import importlib.util
import json
import os
from pathlib import Path
import random
import shutil
import sys
from types import SimpleNamespace

import pytest

import rvtballet
from rvtballet import categories, fastquery, rvtfile


@pytest.fixture
def info(monkeypatch, tmp_path):
    # Load a private module instance because the source checkout lacks these
    # platform and reader modules.
    reader = SimpleNamespace(CACHE_DIR=str(tmp_path / "cache"))
    plat = SimpleNamespace(proc=SimpleNamespace())
    monkeypatch.setattr(rvtballet, "reader", reader, raising=False)
    monkeypatch.setattr(rvtballet, "plat", plat, raising=False)
    monkeypatch.setenv("RVT_ALLREC_MB", "120")
    spec = importlib.util.find_spec("rvtballet.infocli")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def container_sizes(module):
    return {
        key: len(value)
        for key, value in vars(module).items()
        if not key.startswith("__") and isinstance(value, (dict, list, set, tuple))
    }


@pytest.fixture
def resources(info):
    before = container_sizes(info)
    yield
    assert container_sizes(info) == before


@pytest.fixture
def fd_count():
    if not sys.platform.startswith("linux") or not os.path.isdir("/proc/self/fd"):
        pytest.skip("descriptor counting requires Linux procfs")

    def count():
        return len(os.listdir("/proc/self/fd"))

    return count


@pytest.fixture
def cache(info, monkeypatch, tmp_path):
    pytest.importorskip("numpy")
    rng = random.Random(280)
    code = []
    for module in (fastquery, rvtfile, categories):
        path = tmp_path / (module.__name__ + ".stamp")
        path.write_bytes(rng.randbytes(8))
        monkeypatch.setattr(module, "__file__", str(path))
        code.append(path)
    scans = []

    def scan(path, *, log, want_elements):
        assert want_elements
        payload = list(Path(path).read_bytes())
        scans.append(path)
        return {"payload": payload, "arrays": {"id": payload}}

    monkeypatch.setattr(fastquery, "scan", scan)
    return Path(info.reader.CACHE_DIR), code[0], scans


@pytest.mark.parametrize("seed", [280, 281])
def test_cache_sequence(info, cache, resources, seed, tmp_path):
    root, code, scans = cache
    rng = random.Random(seed)
    paths = [str(tmp_path / name) for name in ("one.bin", "two.bin")]
    live = {path: rng.randbytes(8) for path in paths}
    for path, data in live.items():
        Path(path).write_bytes(data)
    # Model only the currently reachable cache entry for each source.
    cached = {}
    actions = ["read", "refresh", "clear", "corrupt", "rewrite", "code", "missing"]
    steps = actions + rng.choices(actions, k=14)
    rng.shuffle(steps)
    for step, action in enumerate(steps):
        path = rng.choice(paths)
        if action == "clear":
            shutil.rmtree(root, ignore_errors=True)
            cached.clear()
        elif action == "corrupt":
            entry = Path(info.cache_file(path))
            entry.parent.mkdir(exist_ok=True)
            entry.write_bytes(b"{" + rng.randbytes(7).hex().encode("ascii"))
            cached.pop(path, None)
        elif action == "rewrite":
            live[path] = rng.randbytes(len(live[path]) + 1)
            Path(path).write_bytes(live[path])
            cached.pop(path, None)
        elif action == "code":
            code.write_bytes(rng.randbytes(8))
            cached.clear()
        elif action == "missing":
            path = str(tmp_path / "absent.bin")

        refresh = action == "refresh"
        for repeat in range(2):
            nscans = len(scans)
            if path not in live:
                with pytest.raises(FileNotFoundError):
                    info._scan_cached(path, refresh=refresh)
                assert len(scans) == nscans
                continue
            miss = refresh or path not in cached
            expected = list(live[path])
            if miss:
                cached[path] = expected
            actual = info._scan_cached(path, refresh=refresh)
            assert actual == {"payload": cached[path]}, (seed, step, action, repeat)
            assert scans[nscans:] == ([path] if miss else [])
            actual["payload"].clear()
        if path in live:
            with info._elements(path) as elements:
                assert elements["id"].tolist() == list(live[path])
    assert not list(root.glob("*.tmp*"))


def test_cache_descriptors(info, cache, resources, fd_count, tmp_path):
    root, _, _ = cache
    rng = random.Random(282)
    path = str(tmp_path / "source.bin")
    payload = rng.randbytes(8)
    Path(path).write_bytes(payload)
    # Warm optional imports before measuring the command sequence.
    info._scan_cached(path)
    with info._elements(path) as elements:
        assert elements["id"].tolist() == list(payload)

    before = fd_count()
    for action in rng.choices(["hit", "clear", "refresh", "missing"], k=24):
        if action == "missing":
            with pytest.raises(FileNotFoundError):
                info._scan_cached(str(tmp_path / "absent.bin"))
        else:
            if action == "clear":
                shutil.rmtree(root)
            assert info._scan_cached(path, refresh=action == "refresh") == {
                "payload": list(payload)
            }
            with info._elements(path) as elements:
                assert elements["id"].tolist() == list(payload)
        assert fd_count() == before


@pytest.mark.xfail(strict=True, raises=FileNotFoundError,
                   reason="JSON cache hit does not rebuild a missing NPZ companion")
def test_cache_rebuilds_incomplete_entry(info, cache, resources, tmp_path):
    rng = random.Random(283)
    path = str(tmp_path / "source.bin")
    payload = rng.randbytes(8)
    Path(path).write_bytes(payload)
    assert info._scan_cached(path) == {"payload": list(payload)}
    Path(info.cache_file(path)).with_suffix(".npz").unlink()
    assert info._scan_cached(path) == {"payload": list(payload)}
    with info._elements(path) as elements:
        assert elements["id"].tolist() == list(payload)


@pytest.fixture
def cap(info, monkeypatch, tmp_path):
    for key in ("RVT_CAPPED", "RVT_NO_CAP", "RVT_INFO_MEM_GB", "RVT_Q_MEM_GB",
                "RVT_CHECK_MB", "RVT_INFO_TRACE"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("RVTBALLET_NO_STABLE", "1")
    path = tmp_path / "source.bin"
    path.write_bytes(random.Random(284).randbytes(8))
    monkeypatch.setattr(rvtballet, "cli", SimpleNamespace(
        check_input=lambda candidate: None if candidate == str(path) else "missing",
    ), raising=False)
    monkeypatch.setattr(rvtfile, "file_info", lambda path: {"synthetic": True})
    launches = []

    def launch(argv, *, mem_gb, env):
        launches.append((argv[3:], mem_gb, env["RVT_Q_MEM_GB"], env["RVT_CAPPED"]))
        return SimpleNamespace(wait=lambda: 0)

    monkeypatch.setattr(info.plat.proc, "popen_capped", launch, raising=False)
    return str(path), launches


def test_cap_sequence(info, cap, resources, monkeypatch, capsys):
    path, launches = cap
    rng = random.Random(284)
    modes = ["default", "override", "query_override", "child", "no_cap", "missing"]
    steps = modes + rng.choices(modes, k=18)
    rng.shuffle(steps)
    for mode in steps:
        with monkeypatch.context() as env:
            if mode == "override":
                env.setenv("RVT_INFO_MEM_GB", "1.25")
            elif mode == "query_override":
                env.setenv("RVT_Q_MEM_GB", "0.75")
            elif mode in ("child", "no_cap"):
                env.setenv("RVT_CAPPED" if mode == "child" else "RVT_NO_CAP", "1")

            argv = ["info", path if mode != "missing" else path + ".missing", "--json"]
            before = dict(os.environ)
            results = []
            for _ in range(2):
                lines = []
                n = len(launches)
                status = info.main(argv, say=lines.append)
                err = capsys.readouterr().err
                results.append((status, lines, err))
                if mode == "missing":
                    assert (status, lines, err) == (2, [], "rvt-ballet: missing\n")
                    assert launches[n:] == []
                elif mode in ("child", "no_cap"):
                    # NOTE: _capped returns None for the child, despite its docstring
                    # saying False. None lets _main continue with local execution.
                    assert (status, lines, err) == (0, ['{\n "synthetic": true\n}'], "")
                    assert launches[n:] == []
                else:
                    gb = 1.25 if mode == "override" else 0.9
                    query = "0.75" if mode == "query_override" else str(gb)
                    assert (status, lines, err) == (0, [], "")
                    assert launches[n:] == [(argv, gb, query, "1")]
                assert dict(os.environ) == before
            assert results[0] == results[1]


@pytest.mark.xfail(strict=True, reason="check sets a parent cap that later info calls inherit")
def test_heavy_command_cap_is_call_local(info, cap, resources, monkeypatch):
    path, launches = cap
    rng = random.Random(285)
    expected = []
    for _ in range(12):
        with monkeypatch.context() as env:
            # Record even an absent key for rollback of the module's mutation.
            env.setenv("RVT_INFO_MEM_GB", "unused")
            override = rng.choice([None, None, "1.75"])
            if override is None:
                env.delenv("RVT_INFO_MEM_GB")
            else:
                env.setenv("RVT_INFO_MEM_GB", override)
            for command, default in (("check", "3.5"), ("info", "0.9")):
                argv = [command, path]
                assert info.main(argv) == 0
                limit = override or default
                expected.append((argv, float(limit), limit, "1"))
    assert launches == expected


class StaleCacheResult(AssertionError):
    pass


@pytest.mark.xfail(strict=True, raises=StaleCacheResult,
                   reason="a same-size, same-mtime replacement reuses old scan data")
def test_cache_rejects_same_stamp_replacement(info, cache, resources, tmp_path):
    rng = random.Random(286)
    path = tmp_path / "source.bin"
    initial = rng.randbytes(8)
    replacement = rng.randbytes(8)
    path.write_bytes(initial)
    assert info._scan_cached(path) == {"payload": list(initial)}
    stamp = path.stat()
    updated = tmp_path / "replacement.bin"
    updated.write_bytes(replacement)
    os.utime(updated, ns=(stamp.st_atime_ns, stamp.st_mtime_ns))
    updated.replace(path)

    result = info._scan_cached(path)
    if result == {"payload": list(initial)}:
        raise StaleCacheResult(result)
    assert result == {"payload": list(replacement)}


def test_check_sequence(info, cap, resources, monkeypatch, tmp_path):
    path, launches = cap
    rng = random.Random(287)
    clean, damaged = rng.randbytes(8), rng.randbytes(8)
    savegate = SimpleNamespace(adapters=SimpleNamespace(
        RvtAdapter=lambda: SimpleNamespace(
            source_damage=lambda data: [] if data == clean else ["synthetic damage"],
        ),
    ))
    monkeypatch.setitem(sys.modules, "savegate", savegate)
    monkeypatch.setattr(rvtfile, "_paths", lambda: None)
    monkeypatch.setattr(info, "time", SimpleNamespace(time=lambda: 100.0))
    # Keep the adapter search-path registration isolated from the real home.
    home = tmp_path / "home"
    monkeypatch.setenv("HOME", str(home))
    savegate_path = os.path.expanduser("~/src/savegate")
    monkeypatch.setattr(sys, "path", [p for p in sys.path if p != savegate_path])
    initial_path = list(sys.path)

    monkeypatch.setenv("RVT_CAPPED", "1")
    monkeypatch.setenv("RVT_INFO_MEM_GB", "3.5")
    steps = [False, True] + rng.choices([False, True], k=18)
    rng.shuffle(steps)
    for step, broken in enumerate(steps):
        if step % 4 == 0:
            sys.path[:] = initial_path
        payload = damaged if broken else clean
        Path(path).write_bytes(payload)
        expected = {
            "file": Path(path).name,
            "size": len(payload),
            "problems": ["synthetic damage"] if broken else [],
            "seconds": 0.0,
        }
        results = []
        for _ in range(2):
            lines = []
            status = info.main(["check", path, "--json"], say=lines.append)
            assert status == int(broken)
            assert len(lines) == 1
            assert json.loads(lines[0]) == expected
            assert sys.path == initial_path + [savegate_path]
            assert launches == []
            results.append(lines)
        assert results[0] == results[1]


@pytest.mark.xfail(strict=True, reason="cache_file relies on finalization to close stamp files")
def test_cache_file_closes_stamp_handles(info, cache, resources, monkeypatch, tmp_path):
    path = tmp_path / "source.bin"
    path.write_bytes(random.Random(288).randbytes(8))
    handles = []

    def tracked_open(*args, **kwargs):
        handle = open(*args, **kwargs)
        handles.append(handle)
        return handle

    # Retain real handles to check explicit closure without depending on when
    # the Python implementation runs finalizers.
    monkeypatch.setattr(info, "open", tracked_open, raising=False)
    try:
        info.cache_file(path)
        assert all(handle.closed for handle in handles)
    finally:
        for handle in handles:
            handle.close()
