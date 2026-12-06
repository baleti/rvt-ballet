"""Check the same behavioral assertion against stable and a single mutant."""

import errno
import hashlib
import os
import random
import struct
import types
from pathlib import Path

import pytest

from rvtballet import stable


FREE = 0xFFFFFFFF
END = 0xFFFFFFFE


@pytest.fixture(scope="module")
def source():
    return Path(stable.__file__).read_text(encoding="utf-8")


@pytest.fixture
def check_mutation(source, tmp_path):
    def check(before, after, observe, expected):
        def assert_behavior(module):
            actual = observe(module)
            assert actual == expected, f"behavior mismatch: {actual!r} != {expected!r}"

        assert_behavior(stable)
        assert source.count(before) == 1, before
        mutant_path = tmp_path / "stable_mutant.py"
        mutant_path.write_text(source.replace(before, after, 1), encoding="utf-8")
        mutant = types.ModuleType("stable_mutant")
        exec(compile(mutant_path.read_bytes(), str(mutant_path), "exec"), vars(mutant))
        with pytest.raises(AssertionError, match="^behavior mismatch:"):
            assert_behavior(mutant)

    return check


def difat_image(*, declared=1, listed=1, short=False, directory=1):
    """A sector image for the structural checker, with FAT entries via DIFAT."""
    rng = random.Random(162)
    image = bytearray(rng.randbytes(2048))
    struct.pack_into("<Q", image, 0, 0xE11AB1A1E011CFD0)
    struct.pack_into("<H", image, 30, 9)
    struct.pack_into("<II", image, 44, 1, directory)
    struct.pack_into("<II109I", image, 68, 2, declared, *([FREE] * 109))
    struct.pack_into("<128I", image, 512, 0xFFFFFFFD, END, 0xFFFFFFFC,
                     *([FREE] * 125))
    entries = [0, 99][:listed]
    struct.pack_into("<128I", image, 1536, *entries,
                     *([FREE] * (127 - len(entries))), END)
    return image[:-1] if short else image


def check_cfb(module, monkeypatch, image):
    with monkeypatch.context() as patch:
        patch.setattr(module, "os", types.SimpleNamespace(
            path=os.path, environ={},
            fstat=lambda fd: types.SimpleNamespace(st_size=len(image)),
            pread=lambda fd, length, offset: image[offset:offset + length],
        ))
        try:
            module.cfb_check("synthetic.bin", fd=1)
        except module.Damaged as exc:
            return exc.why
    return "accepted"


@pytest.mark.parametrize("before,after,options,expected", [
    pytest.param("and ndifat and guard", "and guard", {"declared": 0},
                 "FAT sector list incomplete", id="difat-count-zero"),
    pytest.param("if len(b) < ss: raise Damaged(path, 'truncated DIFAT')",
                 "if len(b) < ss - 1: raise Damaged(path, 'truncated DIFAT')",
                 {"short": True}, "truncated DIFAT", id="difat-short-read"),
    # NOTE: Extra DIFAT entries are ignored once the declared FAT count is met.
    pytest.param("fat_secs = fat_secs[:nfat]", "fat_secs = fat_secs",
                 {"listed": 2}, "accepted", id="difat-extra-entries"),
    pytest.param("(last + 2) * ss > size", "(last + 2) * ss >= size",
                 {}, "accepted", id="last-sector-exact-eof"),
    pytest.param("if fs >= len(fat_secs)", "if fs > len(fat_secs)",
                 {"directory": 128}, "directory start sector 128 outside the FAT",
                 id="directory-first-uncovered-sector"),
    pytest.param("struct.unpack('<I', e)[0] == 0xFFFFFFFF",
                 "struct.unpack('<I', e)[0] == 0xFFFFFFFE",
                 {"directory": 3}, "directory start sector 3 is marked free in the FAT",
                 id="directory-free-entry"),
])
def test_cfb_conditions(check_mutation, monkeypatch, before, after, options, expected):
    image = difat_image(**options)

    def observe(module):
        # Distinguish leaks of lower-level exceptions from structural errors.
        try:
            return check_cfb(module, monkeypatch, image)
        except (struct.error, IndexError) as exc:
            return type(exc).__name__

    check_mutation(before, after, observe, expected)


@pytest.mark.xfail(
    strict=True, raises=AssertionError,
    reason="cfb_check follows one DIFAT link past the declared count",
)
def test_cfb_rejects_fat_found_only_in_undeclared_difat(monkeypatch):
    image = difat_image()
    # The single declared DIFAT sector supplies no FAT entries and links on.
    struct.pack_into("<128I", image, 1536, *([FREE] * 127), 3)
    image.extend(random.Random(163).randbytes(512))
    struct.pack_into("<128I", image, 2048, 0, *([FREE] * 126), END)
    assert check_cfb(stable, monkeypatch, image) == "FAT sector list incomplete"


@pytest.mark.xfail(
    strict=True, raises=AssertionError,
    reason="cfb_check accepts an end-of-chain marker as the directory start",
)
def test_cfb_rejects_missing_directory_start(monkeypatch):
    image = difat_image(directory=END)
    assert check_cfb(stable, monkeypatch, image) != "accepted"


@pytest.mark.parametrize("before,after,scenario,expected", [
    # NOTE: The zero-block checks are skipped for files sampled as one span.
    pytest.param("if len(offs) < 3: return", "if len(offs) < 1: return",
                 "small", "accepted", id="zero-small-file-skip"),
    pytest.param("if z(*offs[1]):", "if False:",
                 "tail", "the last 64 KB", id="zero-entire-tail"),
    pytest.param("and z(size - 4096, 4096)", "and z(size - 4097, 4096)",
                 "last-page", "the last 4 KB", id="zero-last-page-offset"),
    pytest.param("len(b) >= 4096", "len(b) > 4096",
                 "last-page", "the last 4 KB", id="zero-minimum-length"),
    pytest.param("b.count(0) == len(b)", "b.count(0) >= len(b) - 1",
                 "one-nonzero", "accepted", id="zero-requires-all-bytes"),
    pytest.param("if z(o, ln)) >= 2", "if z(o, ln)) >= 3",
                 "spread", "several sampled regions", id="zero-two-spread-blocks"),
])
def test_zero_block_conditions(check_mutation, monkeypatch, before, after, scenario, expected):
    size = 262144
    rng = random.Random(164)
    data = rng.randbytes(size)
    zeros = bytes(rng.randrange(1) for _ in range(65536))
    if scenario == "small":
        data = data[:8192]
    elif scenario == "tail":
        data = data[:-65536] + zeros
    elif scenario in ("last-page", "one-nonzero"):
        nonzero = bytes([rng.randrange(1, 256)])
        prefix = data[:-4097] + nonzero
        data = prefix + (zeros[:4096] if scenario == "last-page"
                         else zeros[:4095] + nonzero)
    else:
        data = bytearray(data)
        for offset, length in stable._offsets(size)[2:4]:
            data[offset:offset + length] = zeros[:length]

    def observe(module):
        fake_os = types.SimpleNamespace(
            path=os.path, pread=lambda fd, length, offset: data[offset:offset + length],
        )
        with monkeypatch.context() as patch:
            patch.setattr(module, "os", fake_os)
            try:
                module._zero_blocks("synthetic.bin", 1, len(data))
            except module.Damaged as exc:
                return exc.why.split(" are all zero")[0]
            except IndexError:
                return "tried to sample an absent tail block"
        return "accepted"

    check_mutation(before, after, observe, expected)


@pytest.mark.parametrize("before,after,setting,short", [
    pytest.param("os.environ.get(ENV_FULL) == '1'", "os.environ.get(ENV_FULL) != '1'",
                 "0", False, id="full-hash-exact-switch"),
    pytest.param("while off < size:", "while off <= size:",
                 "1", False, id="full-hash-stop-at-size"),
    # NOTE: An early EOF returns the digest of the bytes read so far.
    pytest.param("if not b: break", "if not b: return None",
                 "1", True, id="full-hash-eof-returns-digest"),
    pytest.param("off += len(b)", "off += 8 << 20",
                 "1", False, id="full-hash-short-nonempty-read"),
])
def test_hash_conditions(check_mutation, monkeypatch, before, after, setting, short):
    data = random.Random(165).randbytes(12)
    size = len(data) + short
    payload = struct.pack("<QQ", 0, len(data)) + data if setting == "0" else data
    expected_reads = [0] if setting == "0" else [0, 4, 8] + ([12] if short else [])

    def observe(module):
        reads = []

        def pread(fd, length, offset):
            reads.append(offset)
            limit = length if setting == "0" else min(4, length)
            return data[offset:offset + limit]

        with monkeypatch.context() as patch:
            patch.setattr(module, "os", types.SimpleNamespace(
                environ={stable.ENV_FULL: setting}, pread=pread,
            ))
            return module.sample_hash(1, size), reads

    check_mutation(before, after, observe,
                   (hashlib.blake2b(payload, digest_size=16).hexdigest(), expected_reads))


@pytest.mark.parametrize("before,after,age,quiet,expected", [
    pytest.param("skew = age < -300", "skew = age <= -300", -300, 5,
                 ("modified -300.0 s ago", []), id="clock-skew-exact-boundary"),
    # NOTE: A sufficiently future mtime skips the age check, then settles.
    pytest.param("if quiet and age < quiet and not skew:",
                 "if quiet and age < quiet:",
                 -301, 5, ("settled", [0.25]), id="clock-skew-still-settles"),
    # NOTE: Negative quiet values are used as supplied.
    pytest.param("if settle and not (quiet and age >= quiet and not skew)",
                 "if settle and not (quiet and age >= quiet)",
                 -301, -400, ("settled", [0.25]), id="negative-quiet-skew-still-settles"),
    pytest.param("elif quiet and side_files(path,", "elif side_files(path,",
                 0, 0, ("settled", [0.25]), id="zero-quiet-ignores-side-files"),
])
def test_quiet_conditions(check_mutation, monkeypatch, before, after, age, quiet, expected):
    def observe(module):
        sleeps = []
        with monkeypatch.context() as patch:
            patch.setattr(module, "path_stamp", lambda path: (12, (1000 - age) * 10**9, 1, 1))
            patch.setattr(module, "side_files", lambda *args, **kwargs:
                          ["synthetic.bin.lock"] if quiet == 0 else [])
            try:
                module.wait_quiet("synthetic.bin", quiet=quiet, retries=0, settle=0.25,
                                  sleep=sleeps.append, clock=lambda: 1000)
            except module.InUse as exc:
                return exc.why, sleeps
        return "settled", sleeps

    check_mutation(before, after, observe, expected)


@pytest.mark.parametrize("before,after,mismatch,expected", [
    pytest.param("_free(base) < size + (64 << 20)", "_free(base) <= size + (64 << 20)",
                 None, ("accepted", []), id="snapshot-exact-free-space"),
    pytest.param("and fd[0] == f0[0]", "", "size",
                 ("rejected", []), id="snapshot-copy-size-mismatch"),
    pytest.param("and fd[4] == f0[4]", "", "digest",
                 ("rejected", []), id="snapshot-copy-digest-mismatch"),
])
def test_snapshot_conditions(check_mutation, monkeypatch, tmp_path,
                             before, after, mismatch, expected):
    data = random.Random(166).randbytes(17)
    path = tmp_path / "source.bin"
    path.write_bytes(data)
    copies = tmp_path / "copies"
    copies.mkdir()

    def observe(module):
        def fingerprint(name):
            copied = Path(name) != path
            digest = hashlib.blake2b(Path(name).read_bytes(), digest_size=16)
            if copied and mismatch == "digest":
                digest.update(random.Random(167).randbytes(1))
            return module.Fingerprint((len(data) + (copied and mismatch == "size"),
                                       1, 1, 1, digest.hexdigest()))

        with monkeypatch.context() as patch:
            patch.setattr(module, "wait_quiet", lambda *args, **kwargs: None)
            patch.setattr(module, "_free", lambda base: len(data) + (64 << 20))
            patch.setattr(module, "fingerprint", fingerprint)
            patch.setattr(module, "cfb_check", lambda name: None)
            try:
                with module.snapshot(path, tmpdir=copies, attempts=1) as copy:
                    status = "accepted" if Path(copy).read_bytes() == data else "wrong bytes"
            except module.InUse:
                status = "rejected"
            except OSError as exc:
                if exc.errno != errno.ENOSPC:
                    raise
                status = "no space"
        return status, list(copies.iterdir())

    check_mutation(before, after, observe, expected)
