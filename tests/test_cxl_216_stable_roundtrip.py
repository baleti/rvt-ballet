"""Seeded properties for the read-only stable module, using synthetic data."""

from contextlib import contextmanager
import hashlib
import os
from pathlib import Path
import random
import struct
from types import SimpleNamespace

import pytest

from rvtballet import stable


CASES = 300
FREE = 0xFFFFFFFF
END = 0xFFFFFFFE
FAT = 0xFFFFFFFD
SAMPLE_LIMIT = 196608
FULL_READ_SIZE = 8 << 20


@pytest.fixture(autouse=True)
def stable_environment(monkeypatch):
    for name in (stable.ENV_OFF, stable.ENV_FULL, stable.ENV_QUIET,
                 "RVTBALLET_ALLOW_ZERO_BLOCKS"):
        monkeypatch.delenv(name, raising=False)


def compound_bytes(rng, shift, sectors):
    """Build a CFB with a FAT, a root directory and optional free sectors."""
    sector_size = 1 << shift
    major = 3 if shift == 9 else 4
    header = bytearray(sector_size)
    header[:8] = bytes.fromhex("D0CF11E0A1B11AE1")
    struct.pack_into("<HHHHH", header, 24, 0x3E, major, 0xFFFE, shift, 6)
    struct.pack_into("<III", header, 40, int(major == 4), 1, 1)
    struct.pack_into("<IIIII", header, 56, 4096, END, 0, END, 0)
    struct.pack_into("<109I", header, 76, 0, *([FREE] * 108))

    entries = sector_size // 4
    fat = struct.pack(f"<{entries}I", FAT, END, *([FREE] * (entries - 2)))
    directory = bytearray(sector_size)
    name = "Root Entry\0".encode("utf-16le")
    directory[:len(name)] = name
    struct.pack_into("<HBBIII", directory, 64, len(name), 5, 1, FREE, FREE, FREE)
    directory[80:96] = rng.randbytes(16)
    struct.pack_into("<I", directory, 116, END)
    return bytes(header) + fat + bytes(directory) + rng.randbytes(
        (sectors - 2) * sector_size
    )


def test_snapshot_copy_roundtrip_and_cleanup(tmp_path, monkeypatch):
    rng = random.Random(21601)
    source = tmp_path / "source.bin"
    monkeypatch.setattr(stable, "_free", lambda path: 1 << 40)
    real_wait = stable.wait_quiet

    def wait_without_delay(path, **kwargs):
        return real_wait(path, settle=0, **kwargs)

    monkeypatch.setattr(stable, "wait_quiet", wait_without_delay)
    boundaries = [(9, 2), (9, 128), (12, 2), (12, 46), (12, 47), (12, 48)]
    for case in range(CASES):
        if case < len(boundaries):
            shift, sectors = boundaries[case]
        else:
            shift = rng.choice((9, 12))
            sectors = rng.randint(2, 128)
        data = compound_bytes(rng, shift, sectors)
        source.write_bytes(data)
        before = stable.fingerprint(source)
        chunk = (1 << shift) + rng.choice((-1, 0, 1))
        with stable.snapshot(source, tmpdir=tmp_path, quiet=0, chunk=chunk) as first:
            first = Path(first)
            with stable.guard(first, quiet=0) as guard:
                assert guard.fingerprint[0] == before[0], case
                assert guard.fingerprint[4] == before[4], case
                with stable.snapshot(first, tmpdir=tmp_path, quiet=0,
                                     chunk=len(data) + 1) as second:
                    second = Path(second)
                    assert second.read_bytes() == first.read_bytes() == data, case
                    assert second != first
                assert not second.exists()
        assert not first.exists()
        assert stable.fingerprint(source) == before, case
        assert list(tmp_path.iterdir()) == [source]


def test_fingerprint_hash_and_restore(tmp_path, monkeypatch):
    rng = random.Random(21602)
    source = tmp_path / "payload.bin"
    boundaries = (0, 1, 511, 512, 513, 4095, 4096, 4097,
                  SAMPLE_LIMIT - 1, SAMPLE_LIMIT, SAMPLE_LIMIT + 1,
                  FULL_READ_SIZE - 1, FULL_READ_SIZE, FULL_READ_SIZE + 1)
    for case in range(CASES):
        size = boundaries[case] if case < len(boundaries) else rng.randrange(1, 2 * SAMPLE_LIMIT)
        data = rng.randbytes(size)
        source.write_bytes(data)
        ns = 1_700_000_000_000_000_000
        os.utime(source, ns=(ns, ns))

        monkeypatch.setenv(stable.ENV_FULL, "1")
        before = stable.fingerprint(source)
        assert before[:4] == stable.path_stamp(source), case
        assert before[4] == hashlib.blake2b(data, digest_size=16).hexdigest(), case

        monkeypatch.setenv(stable.ENV_FULL, "0")
        sampled = stable.fingerprint(source)
        if size <= SAMPLE_LIMIT:
            framed = struct.pack("<QQ", 0, size) + data
            assert sampled[4] == hashlib.blake2b(framed, digest_size=16).hexdigest(), case

        if size:
            # The first and last bytes are covered in both hashing modes.
            offset = rng.choice((0, size - 1))
            with source.open("r+b") as stream:
                stream.seek(offset)
                stream.write(bytes([data[offset] ^ rng.randrange(1, 256)]))
                stream.flush()
                os.utime(source, ns=(ns, ns))
                changed = stable.fingerprint(source)
                assert sampled.diff(changed) == changed.diff(sampled) == ["sampled content"], case
                stream.seek(offset)
                stream.write(data[offset:offset + 1])
            os.utime(source, ns=(ns, ns))

        assert stable.fingerprint(source) == sampled, case
        monkeypatch.setenv(stable.ENV_FULL, "1")
        assert stable.fingerprint(source) == before, case
        assert source.read_bytes() == data, case


def test_cli_option_normalization(tmp_path, monkeypatch):
    rng = random.Random(21603)
    path = str(tmp_path / "synthetic.rte")
    # Model path discovery without creating a project-named file.
    monkeypatch.setattr(stable, "os", SimpleNamespace(
        path=SimpleNamespace(isfile=lambda candidate: candidate == path),
        environ=os.environ,
    ))
    seen = []

    def record(mode):
        @contextmanager
        def enter(path, quiet, **kwargs):
            seen.append((mode, path, quiet))
            yield path

        return enter

    monkeypatch.setattr(stable, "guard", record("guard"))
    monkeypatch.setattr(stable, "snapshot", record("snapshot"))
    for case in range(CASES):
        value = rng.randrange(1 << 53) / 1024 if case else 0.0
        token = repr(value)
        monkeypatch.setenv(stable.ENV_QUIET, token)
        assert stable.quiet_default() == value, case

        args = [path, f"--payload={rng.getrandbits(32)}"]
        mode = ["--snapshot"] if case % 2 else []
        dispatch = "snapshot" if mode else "guard"
        inline = f"--quiet-secs={token}"
        split = ["--quiet-secs", token]
        # Independent options can move around the payload. The two quiet
        # spellings have the same effect with either dispatch mode.
        for options in ([*mode, inline, *args], [*args, *split, *mode]):
            original = options[:]
            assert stable.run(options, lambda argv, say: argv) == args, case
            assert options == original, case
            assert seen.pop() == (dispatch, path, value), case

        normalized = stable.run([*mode, inline, *args], lambda argv, say: argv)
        assert seen.pop() == (dispatch, path, value), case
        assert stable.run(normalized, lambda argv, say: argv) == normalized, case
        # NOTE: replay preserves callback arguments. Removed options are not
        # replayed, so the wrapper uses the guard with its default quiet value.
        assert seen.pop() == ("guard", path, None), case
        assert not seen


def test_side_file_filter_commutes_with_listing_order(tmp_path, monkeypatch):
    rng = random.Random(21606)
    path = tmp_path / "scratch.bin"
    names = []
    mtimes = {}
    # Model a directory listing without writing any side files.
    monkeypatch.setattr(stable, "os", SimpleNamespace(
        path=os.path,
        listdir=lambda directory: names[:],
        stat=lambda candidate: SimpleNamespace(st_mtime=mtimes[Path(candidate).name]),
    ))
    now = 10_000
    for case in range(CASES):
        within = rng.randint(0, 120)
        ages = [-61, -60, within, within + 1] + [
            rng.randint(-100, 200) for _ in range(rng.randint(0, 12))
        ]
        mtimes = {f"scratch.bin.{index}.tmp": now - age
                  for index, age in enumerate(ages)}
        expected = sorted(name for name, mtime in mtimes.items()
                          if -60 <= now - mtime <= within)
        mtimes.update({"scratch.bin": now, "unrelated.tmp": now})
        names[:] = mtimes
        rng.shuffle(names)
        assert stable.side_files(path, within=within, now=now) == expected, case
        rng.shuffle(names)
        assert stable.side_files(path, within=within, now=now) == expected, case
        names[:] = expected
        assert stable.side_files(path, within=within, now=now) == expected, case


def test_sweep_is_idempotent(tmp_path, monkeypatch):
    rng = random.Random(21604)
    now = 1_700_000_000
    max_age = 3600
    monkeypatch.setattr(stable.time, "time", lambda: now)
    survivors = set()
    for case in range(CASES):
        prefix = "rvtsnap-" if case < 3 else rng.choice(("rvtsnap-", "unrelated-"))
        age = (max_age - 1, max_age, max_age + 1)[case] if case < 3 else rng.randrange(7201)
        directory = tmp_path / f"{prefix}{case}"
        directory.mkdir()
        os.utime(directory, (now - age, now - age))
        if prefix != "rvtsnap-" or age <= max_age:
            survivors.add(directory.name)

    stable.sweep_stale_snapshots(tmp_path, max_age=max_age)
    assert {entry.name for entry in tmp_path.iterdir()} == survivors
    stable.sweep_stale_snapshots(tmp_path, max_age=max_age)
    assert {entry.name for entry in tmp_path.iterdir()} == survivors


@pytest.mark.xfail(strict=True, reason="cfb_check ignores FAT links past EOF")
def test_fat_link_past_end_is_rejected(tmp_path):
    data = bytearray(compound_bytes(random.Random(21605), shift=9, sectors=2))
    path = tmp_path / "container.bin"
    path.write_bytes(data)
    assert stable.cfb_check(path) is None

    # The root directory starts at sector 1. Its next sector (2) is absent.
    struct.pack_into("<I", data, 512 + 4, 2)
    path.write_bytes(data)
    with pytest.raises(stable.Damaged):
        stable.cfb_check(path)
