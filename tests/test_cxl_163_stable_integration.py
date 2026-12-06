"""Run stable's public wrapper with real sibling readers on synthetic CFBs."""

import gzip
import json
import os
from pathlib import Path
import random
import struct
import tempfile

import pytest

from rvtballet import gzcheck, rvtfile, stable


SECTOR = 512
FREE = 0xFFFFFFFF
END = 0xFFFFFFFE
FAT = 0xFFFFFFFD
OLD_NS = 1_000_000_000_000_000_000


def directory_entry(name, kind, start, size, *, right=FREE, child=FREE, color=1):
    entry = bytearray(128)
    label = (name + "\0").encode("utf-16le")
    entry[:len(label)] = label
    struct.pack_into("<HBBIII", entry, 64, len(label), kind, color, FREE, right, child)
    struct.pack_into("<IQ", entry, 116, start, size)
    return entry


def compound_file(info, partition):
    """Build a v3 CFB with two regular streams, one FAT and one directory."""
    header = bytearray(SECTOR)
    header[:8] = bytes.fromhex("D0CF11E0A1B11AE1")
    struct.pack_into("<5H", header, 24, 0x3E, 3, 0xFFFE, 9, 6)
    struct.pack_into("<8I", header, 44, 1, 1, 0, 4096, END, 0, END, 0)
    struct.pack_into("<109I", header, 76, 0, *([FREE] * 108))

    allocation = [FAT, END]
    directory = directory_entry("Root Entry", 5, END, 0, child=1)
    stream_data = bytearray()
    for index, (name, data) in enumerate(
        (("BasicFileInfo", info), ("PartitionData", partition))
    ):
        assert len(data) >= 4096
        start = len(allocation)
        sectors = (len(data) + SECTOR - 1) // SECTOR
        allocation.extend(range(start + 1, start + sectors))
        allocation.append(END)
        directory.extend(directory_entry(
            name, 2, start, len(data),
            right=2 if index == 0 else FREE, color=1 - index,
        ))
        stream_data.extend(data.ljust(sectors * SECTOR, b"\0"))
    assert len(allocation) <= 128
    fat_sector = struct.pack("<128I", *allocation, *([FREE] * (128 - len(allocation))))
    return bytes(header + fat_sector + directory.ljust(SECTOR, b"\0") + stream_data)


def synthetic_case(seed):
    rng = random.Random(seed)
    fields = {
        "Worksharing": rng.choice(("Enabled", "Disabled")),
        "Build": rng.randbytes(5).hex(),
        "Username": rng.randbytes(8).hex(),
    }
    info = "".join(f"{key}: {value}\r\n" for key, value in fields.items()).encode("utf-16le")
    frames = []
    for _ in range(rng.randint(2, 5)):
        raw = rng.randbytes(rng.randint(2100, 3300))
        member = bytearray(gzip.compress(raw, mtime=0))
        if rng.randrange(3) == 0:
            member[rng.choice((-8, -4))] ^= 1  # Flip CRC32 or ISIZE.
        frames.append((bytes(member), raw))
    partition = bytearray(rng.randbytes(24))
    for index, (member, _) in enumerate(frames):
        if index:
            partition.extend(rng.randbytes(rng.choice((32, 48, 96))))
        partition.extend(member)
    return compound_file(info.ljust(4096, b"\0"), partition), fields, frames


def check_report(messages, fields, frames):
    """Use the generated fields and gzip's full-member validation as the oracle."""
    bad = []
    for index, (member, raw) in enumerate(frames):
        try:
            decoded = gzip.decompress(member)
        except gzip.BadGzipFile:
            bad.append(index)
        else:
            assert decoded == raw
    assert len(messages) == 1
    assert json.loads(messages[0]) == {
        "info": fields, "members": len(frames), "bad": bad, "stop": None,
    }


@pytest.fixture
def workspace(tmp_path, monkeypatch):
    monkeypatch.delenv(stable.ENV_OFF, raising=False)
    snapshots = tmp_path / "snapshots"
    snapshots.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(snapshots))
    return tmp_path, snapshots


@pytest.fixture
def reader():
    return pytest.importorskip("olefile")


def write_source(workspace, data):
    root, _ = workspace
    source = root / "synthetic.rvt"
    source.write_bytes(data)
    # An old mtime keeps the real quiet check fast without patching the guard.
    os.utime(source, ns=(OLD_NS, OLD_NS))
    return source


def inspect_file(reader, argv, say):
    with reader.OleFileIO(argv[0]) as ole:
        info = rvtfile.basic_info(ole)
        members, bad, stop = gzcheck.member_report(ole.openstream("PartitionData").read())
    say(json.dumps({"info": info, "members": members, "bad": bad, "stop": stop}))
    return 0


@pytest.mark.parametrize("seed", range(16300, 16400))
def test_stable_pipeline(seed, workspace, reader, capsys):
    data, fields, frames = synthetic_case(seed)
    source = write_source(workspace, data)
    _, snapshots = workspace
    before = source.read_bytes()
    use_snapshot = seed % 2 == 1
    argv = [str(source), "--quiet-secs=1"]
    if use_snapshot:
        argv.append("--snapshot")
    messages = []

    def query(args, say):
        [path] = map(Path, args)
        if use_snapshot:
            assert path.parent.parent == snapshots
            assert path.read_bytes() == before
        else:
            assert path == source
        return inspect_file(reader, args, say)

    assert stable.run(argv, query, messages.append) == 0
    check_report(messages, fields, frames)
    assert source.read_bytes() == before
    assert list(snapshots.iterdir()) == []
    output = capsys.readouterr()
    assert output.out == ""
    if use_snapshot:
        assert len(output.err.splitlines()) == 1
        assert "snapshot 1:" in output.err and "stable" in output.err
    else:
        assert output.err == ""


@pytest.mark.parametrize("use_snapshot", [False, True], ids=["guard", "snapshot"])
def test_sibling_failure_emits_no_answer(use_snapshot, workspace, reader, monkeypatch, capsys):
    data, fields, frames = synthetic_case(16400)
    source = write_source(workspace, data)
    _, snapshots = workspace
    before = source.read_bytes()
    events = []
    read_info = rvtfile.basic_info

    def record_info(ole):
        info = read_info(ole)
        assert info == fields
        events.append("metadata read")
        return info

    def fail_partition(payload):
        assert frames[0][0] in payload
        events.append("partition read")
        raise PermissionError("injected partition read failure")

    monkeypatch.setattr(rvtfile, "basic_info", record_info)
    monkeypatch.setattr(gzcheck, "member_report", fail_partition)
    argv = [str(source), "--quiet-secs=1"]
    if use_snapshot:
        argv.append("--snapshot")
    messages = []

    def query(args, say):
        return inspect_file(reader, args, say)

    assert stable.run(argv, query, messages.append) == 75
    assert events == ["metadata read", "partition read"]
    assert source.read_bytes() == before
    assert set(source.parent.iterdir()) == {source, snapshots}
    assert list(snapshots.iterdir()) == []
    assert messages == []
    output = capsys.readouterr()
    assert output.out == ""
    diagnostics = output.err.splitlines()
    assert len(diagnostics) == (2 if use_snapshot else 1)
    assert "file changed during read (PermissionError)" in diagnostics[-1]


@pytest.mark.xfail(
    strict=True, reason="stable.run publishes the answer before the closing fingerprint"
)
def test_late_change_suppresses_answer(workspace, reader, capsys):
    data, _, _ = synthetic_case(16401)
    source = write_source(workspace, data)
    before = source.read_bytes()
    messages = []

    def query(args, say):
        status = inspect_file(reader, args, say)
        # Model an external save notification after reading and before guard exit.
        os.utime(source, ns=(OLD_NS, OLD_NS + 2_000_000_000))
        return status

    assert stable.run([str(source), "--quiet-secs=1"], query, messages.append) == 75
    output = capsys.readouterr()
    assert "modification time changed" in output.err
    assert source.read_bytes() == before
    # NOTE: The closing check detects the change, but the callback already emitted
    # the answer. This assertion captures run's documented no-answer guarantee.
    assert messages == []
