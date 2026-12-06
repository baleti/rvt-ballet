"""Exercise CLI dispatch on generated compound files."""

import importlib
import io
import json
import os
import random
import struct
import sys
import time
import types
import zipfile

import pytest


SECTOR = 512
FREE, END, FAT = 0xFFFFFFFF, 0xFFFFFFFE, 0xFFFFFFFD


def directory_entry(name, kind, *, right=FREE, child=FREE, start=END, size=0):
    entry = bytearray(128)
    name_bytes = (name + "\0").encode("utf-16le")
    entry[:len(name_bytes)] = name_bytes
    color = 0 if name == "ProjectInformation" else 1
    struct.pack_into("<HBBIII", entry, 64, len(name_bytes), kind, color, FREE, right, child)
    struct.pack_into("<IQ", entry, 116, start, size)
    return entry


def compound_file(basic, project):
    """Build a CFB v3 container with two regular FAT streams."""
    header = bytearray(SECTOR)
    header[:8] = bytes.fromhex("D0CF11E0A1B11AE1")
    struct.pack_into("<5H", header, 24, 0x3E, 3, 0xFFFE, 9, 6)
    struct.pack_into("<9I", header, 40, 0, 1, 1, 0, 4096, END, 0, END, 0)
    struct.pack_into("<109I", header, 76, 0, *([FREE] * 108))

    chain = [FAT, END]
    entries = []
    data = bytearray()
    for index, (name, stream) in enumerate(
        [("BasicFileInfo", basic), ("ProjectInformation", project)]
    ):
        assert len(stream) >= 4096
        start = len(chain)
        blocks = (len(stream) + SECTOR - 1) // SECTOR
        chain.extend(range(start + 1, start + blocks))
        chain.append(END)
        data.extend(stream.ljust(blocks * SECTOR, b"\0"))
        entries.append(directory_entry(
            name, 2, right=2 if index == 0 else FREE, start=start, size=len(stream)
        ))

    assert len(chain) <= 128
    fat = struct.pack("<128I", *chain, *([FREE] * (128 - len(chain))))
    root = directory_entry("Root Entry", 5, child=1)
    return bytes(header + fat + (root + b"".join(entries)).ljust(SECTOR, b"\0") + data)


def sample(tmp_path, seed, *, damaged_project=False):
    rng = random.Random(seed)
    info = {
        "Worksharing": rng.choice(["Enabled", "Disabled"]),
        "Format": str(rng.randrange(2020, 2027)),
        "Build": rng.randbytes(8).hex(),
    }
    project = {
        "title": rng.randbytes(10).hex(),
        "ProjectNumber": str(rng.randrange(100000)),
        "Author": rng.randbytes(5).hex(),
    }
    lines = "\r\n".join(f"{key}: {value}" for key, value in info.items()) + "\r\n"
    basic = lines.ljust(2048).encode("utf-16le")
    xml = "<Project>" + "".join(f"<{key}>{value}</{key}>" for key, value in project.items()) + "</Project>"
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w") as zipped:
        entry = zipfile.ZipInfo("project.xml")
        entry.compress_type = rng.choice([zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED])
        zipped.writestr(entry, xml.encode("ascii"))
        zipped.comment = rng.randbytes(rng.randrange(4096, 8193))
    project_stream = archive.getvalue()
    if damaged_project:
        # Keep the CFB structure and stream lengths intact while losing the ZIP.
        project_stream = rng.randbytes(len(project_stream))

    path = tmp_path / f"input-{seed}.rvt"
    path.write_bytes(compound_file(basic, project_stream))
    mtime = 1700000000 + rng.randrange(100000)
    os.utime(path, (mtime, mtime))
    expected = {
        "file_size": path.stat().st_size,
        "info": info,
        "project": project,
        "editors": [],
        "partitions": 0,
        "mtime": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(mtime)),
    }
    return path, expected


@pytest.fixture
def cli(monkeypatch):
    import rvtballet

    # These modules are absent from the source-only checkout. The read-only
    # info path needs them at import time but does not call their APIs.
    for name in ("reader", "plat"):
        module = types.ModuleType(f"rvtballet.{name}")
        monkeypatch.setitem(sys.modules, module.__name__, module)
        monkeypatch.setattr(rvtballet, name, module, raising=False)
    monkeypatch.setenv("RVT_CAPPED", "1")
    monkeypatch.delenv("RVTBALLET_NO_STABLE", raising=False)
    monkeypatch.delenv("RVT_INFO_TRACE", raising=False)
    return importlib.import_module("rvtballet.cli")


@pytest.fixture
def info_pipeline(monkeypatch, cli):
    pytest.importorskip("olefile")
    # The synthetic CFB has no increment table, so no decompressor is needed.
    # rvtfile imports rvtfmt before attempting to open the absent stream.
    monkeypatch.setitem(sys.modules, "rvtfmt", types.ModuleType("rvtfmt"))

    from rvtballet import rvtfile

    monkeypatch.setattr(rvtfile, "_paths", lambda: None)
    return cli


def run_info(cli, path, capsys):
    with pytest.raises(SystemExit) as exit_info:
        cli.main(["info", str(path), "--json", "--quiet-secs", "1"])
    return exit_info.value.code, capsys.readouterr()


def check_info(output, expected):
    # The oracle comes from the generated fields and filesystem metadata.
    assert json.loads(output) == expected


@pytest.mark.parametrize("seed", range(16000, 16100))
def test_seeded_info_pipeline(info_pipeline, tmp_path, capsys, seed):
    path, expected = sample(tmp_path, seed)
    before = path.read_bytes()

    status, captured = run_info(info_pipeline, path, capsys)

    assert status == 0
    assert captured.err == ""
    check_info(captured.out, expected)
    assert path.read_bytes() == before
    assert list(tmp_path.iterdir()) == [path]


def test_info_failure_after_basic_info(info_pipeline, tmp_path, capsys, monkeypatch):
    from rvtballet import rvtfile

    path, expected = sample(tmp_path, 16100)
    before = path.read_bytes()
    stages = []
    basic_info = rvtfile.basic_info

    def read_basic(container):
        result = basic_info(container)
        stages.append(result)
        return result

    def fail_project(container, names):
        stages.append("ProjectInformation")
        raise OSError("injected project metadata read failure")

    monkeypatch.setattr(rvtfile, "basic_info", read_basic)
    monkeypatch.setattr(rvtfile, "project_information", fail_project)

    status, captured = run_info(info_pipeline, path, capsys)

    assert stages == [expected["info"], "ProjectInformation"]
    assert status == 1
    assert captured.out == ""
    assert captured.err.splitlines() == [
        f"rvt-ballet: cannot read {path.name}: OSError: injected project metadata read failure"
    ]
    assert path.read_bytes() == before
    assert list(tmp_path.iterdir()) == [path]


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason="info silently reports a damaged ProjectInformation ZIP as empty")
def test_info_rejects_damaged_project_archive(info_pipeline, tmp_path, capsys):
    path, _ = sample(tmp_path, 16101, damaged_project=True)
    before = path.read_bytes()

    status, captured = run_info(info_pipeline, path, capsys)

    assert path.read_bytes() == before
    assert (status, captured.out) == (1, "")


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason="cli.main convert leaves model artifacts written before build.convert raises")
def test_convert_failure_leaves_no_partial_model(cli, tmp_path, capsys, monkeypatch):
    import rvtballet

    path, _ = sample(tmp_path, 16102)
    before = path.read_bytes()
    output = tmp_path / "output"
    artifact = "mesh.bin"
    payload = random.Random(16103).randbytes(64)

    def fail_convert(source, destination):
        assert source == str(path)
        assert destination == str(output)
        output.mkdir()
        (output / artifact).write_bytes(payload)
        raise RuntimeError("injected failure after writing mesh")

    build = types.ModuleType("rvtballet.build")
    build.convert = fail_convert
    server = types.ModuleType("rvtballet.server")
    for module in (build, server):
        monkeypatch.setitem(sys.modules, module.__name__, module)
        monkeypatch.setattr(rvtballet, module.__name__.split(".")[-1], module, raising=False)
    monkeypatch.setenv("RVT_FORCE_BIG", "1")
    with pytest.raises(SystemExit) as exit_info:
        cli.main(["convert", str(path), str(output)])

    captured = capsys.readouterr()
    assert exit_info.value.code == 1
    assert captured.out == ""
    assert "injected failure after writing mesh" in captured.err
    assert path.read_bytes() == before
    # A diagnostic progress file is allowed, but a partial mesh is not.
    remaining = {entry.name for entry in output.iterdir()} if output.exists() else set()
    assert remaining <= {"progress.json"}
