"""Measure CLI work with in-memory filesystem and service boundaries."""

import importlib.util
import io
import json
import os
import random
import time
import tracemalloc
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = "/synthetic/cache/models"
CFB_SIGNATURE = bytes.fromhex("d0cf11e0a1b11ae1")


class Models:
    def __init__(self):
        self.m = {}

    def add(self, key, directory, label):
        self.m[key] = {"dir": directory, "label": label}


@pytest.fixture
def cli(monkeypatch):
    import rvtballet

    def unexpected(*args, **kwargs):
        pytest.fail(f"unexpected external operation: {args!r}")

    def serve(models, *, port, ready):
        ready(port)
        module.served_count = len(models.m)

    def convert(path, out):
        if (path, out) != getattr(module, "expected_conversion", None):
            unexpected(path, out)
        module.converted = out

    # Load an isolated copy so a stubbed import cannot leak into other tests.
    for name, stub in {
        "reader": SimpleNamespace(
            CACHE_DIR="/synthetic/cache",
            reader_stamp=lambda: "reader",
            viewer_stamp=lambda: "viewer",
        ),
        "plat": SimpleNamespace(),
        "server": SimpleNamespace(Models=Models, serve=serve),
        "build": SimpleNamespace(convert=convert),
    }.items():
        monkeypatch.setattr(rvtballet, name, stub, raising=False)
    path = Path(rvtballet.__file__).with_name("cli.py")
    spec = importlib.util.spec_from_file_location("rvtballet._bench_cli", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.print = lambda *args, **kwargs: None
    module.subprocess = SimpleNamespace(run=unexpected, Popen=unexpected)
    module.shutil = SimpleNamespace(rmtree=unexpected)
    return module


def filesystem(cli, *, blobs, entries=(), large=()):
    directories = {ROOT, *(f"{ROOT}/{name}" for name in entries)}
    cli.os = SimpleNamespace(
        path=SimpleNamespace(
            abspath=os.path.abspath,
            basename=os.path.basename,
            dirname=os.path.dirname,
            expanduser=os.path.expanduser,
            join=os.path.join,
            splitext=os.path.splitext,
            exists=lambda path: path in blobs or path in directories,
            isfile=blobs.__contains__,
            isdir=directories.__contains__,
            getsize=lambda path: int(1e9) if path in large else len(blobs[path]),
            getmtime=lambda path: 1.0,
        ),
        environ={},
        listdir=lambda path: list(entries) if path == ROOT else [],
        walk=lambda path: [(path, [], ["meta.json"])],
    )
    cli.open = lambda path, mode="r": (
        io.BytesIO(blobs[path]) if mode == "rb" else io.StringIO(blobs[path])
    )


def workload(cli, case, count):
    rng = random.Random(161)
    if case == "convert":
        path = "/synthetic/source.rvt"
        out = f"{ROOT}/converted"
        blob = CFB_SIGNATURE + rng.randbytes(count - len(CFB_SIGNATURE))
        filesystem(cli, blobs={path: blob})
        cli.os.environ["RVT_CAPPED"] = "1"
        cli.expected_conversion = (path, out)
        args = ["convert", path, out]

        def run_convert():
            cli.converted = None
            cli.main(args)
            return cli.converted

        return run_convert, out

    tokens = [f"{i:06d}-{rng.getrandbits(64):016x}" for i in range(count)]
    files = [f"/synthetic/{token}.rvt" for token in tokens]
    if case == "normalize":
        args = tuple(files)
        return lambda: cli.normalize_argv(args), ["open", *files]
    if case == "serve":
        dirs = [f"{ROOT}/{token}" for token in tokens]
        filesystem(cli, blobs={})
        args = ["serve", *dirs]
        return lambda: open_or_serve(cli, args), count

    if case == "open-older":
        files = [f"/synthetic/{token}/shared.rvt" for token in tokens]
    # Fixed CFB signature for the CLI's header sniff, followed by seeded bytes.
    blobs = {path: CFB_SIGNATURE + rng.randbytes(24) for path in files}
    large = set(files[::2]) if case == "open-oversized" else set()
    if case == "open-invalid":
        for path in files[::2]:
            blobs[path] = rng.randbytes(32)
    filesystem(cli, blobs=blobs, large=large)

    entries = []
    if case in ("best-cached", "open-older"):
        source = files[-1]
        for i, token in enumerate(tokens):
            path = files[i] if case == "open-older" else source
            name = f"{cli.os.path.splitext(cli.os.path.basename(path))[0]}-{token}"
            directory = f"{ROOT}/{name}"
            entries.append(name)
            blobs[f"{directory}/summary.json"] = json.dumps(
                {"src": path, "size": len(blobs[path]), "mtime": 1.0, "built": i}
            )
            blobs[f"{directory}/meta.json"] = '{"phase": "done"}'
        filesystem(cli, blobs=blobs, entries=entries)
        if case == "best-cached":
            return lambda: cli.best_cached(source), f"{ROOT}/{entries[-1]}"
    else:
        for path in files:
            if path not in large and blobs[path].startswith(CFB_SIGNATURE):
                blobs[f"{cli.model_dir(path)}/meta.json"] = '{"phase": "done"}'

    if case == "prepare":
        return lambda: cli.prepare(files), None
    args = ["open", "--no-browser", "--", *files]
    expected_count = count // 2 if case in ("open-invalid", "open-oversized") else count
    return lambda: open_or_serve(cli, args), expected_count


def open_or_serve(cli, args):
    cli.served_count = None
    cli.main(args)
    return cli.served_count


class ScalingRegression(AssertionError):
    pass


def quadratic(case, n, bytes_per_item, reason):
    return pytest.param(
        case, n, bytes_per_item,
        marks=pytest.mark.xfail(strict=True, reason=reason, raises=ScalingRegression),
        id=case,
    )


@pytest.mark.parametrize(
    "case,n,bytes_per_item",
    [
        pytest.param("normalize", 16384, 49, id="normalize"),
        pytest.param("convert", 4096, 19, id="convert"),
        pytest.param("serve", 512, 1200, id="serve"),
        pytest.param("open", 256, 1700, id="open"),
        pytest.param("prepare", 256, 1500, id="prepare"),
        pytest.param("best-cached", 128, 100, id="best-cached"),
        quadratic("open-invalid", 512, 1200, "rebuilds invalid-path set per input"),
        quadratic("open-oversized", 2048, 900, "scans oversized-path list per input"),
        quadratic("open-older", 64, 2600, "scans cache per same-basename input"),
    ],
)
def test_cli_scaling(cli, case, n, bytes_per_item):
    times = []
    peaks = []
    for count in (n, 2 * n, 4 * n, 8 * n):
        run, expected = workload(cli, case, count)
        assert run() == expected
        samples = []
        for _ in range(3):
            start = time.perf_counter()
            result = run()
            samples.append(time.perf_counter() - start)
            assert result == expected
            del result
        times.append(min(samples))

        tracemalloc.start()
        try:
            result = run()
            _, peak = tracemalloc.get_traced_memory()
        finally:
            tracemalloc.stop()
        assert result == expected
        del result
        peaks.append(peak)

    ratio = times[-1] / times[0]
    sizes = (n, 2 * n, 4 * n, 8 * n)
    print(f"{case}: seconds={times}, peaks={peaks}, ratio={ratio:.2f}")
    assert times[-1] < 3, times
    for peak, count in zip(peaks, sizes):
        assert peak < bytes_per_item * count, (count, peak, bytes_per_item)
    if ratio >= 20:
        raise ScalingRegression(f"{case}: 8n/n={ratio:.2f}, times={times}")


@pytest.mark.xfail(strict=True, raises=AssertionError, reason="ensure reuses failed metadata")
def test_ensure_rebuilds_failed_conversion(cli, monkeypatch):
    import rvtballet

    path = "/synthetic/failed.rvt"
    blobs = {path: CFB_SIGNATURE + random.Random(161).randbytes(24)}
    filesystem(cli, blobs=blobs)
    directory = cli.model_dir(path)
    blobs[f"{directory}/meta.json"] = '{"phase": "error"}'
    calls = []
    monkeypatch.setattr(cli.shutil, "rmtree", lambda *args, **kwargs: None)
    monkeypatch.setattr(cli.os, "rename", lambda *args: None, raising=False)
    monkeypatch.setattr(rvtballet.build, "convert", lambda *args: calls.append(args[:2]))
    assert cli.ensure(path, log=lambda message: None) == directory
    assert calls == [(path, directory + ".tmp")]


def test_best_cached_accepts_summary_without_mtime(cli):
    path = "/synthetic/legacy.rvt"
    entry = "legacy-old"
    directory = f"{ROOT}/{entry}"
    payload = CFB_SIGNATURE + random.Random(161).randbytes(24)
    filesystem(
        cli,
        entries=[entry],
        blobs={
            path: payload,
            f"{directory}/summary.json": json.dumps(
                {"src": path, "size": len(payload), "built": 1}
            ),
            f"{directory}/meta.json": '{"phase": "done"}',
        },
    )

    # NOTE: The docstring promises matching mtime, but an absent mtime is accepted.
    assert cli.best_cached(path) == directory
