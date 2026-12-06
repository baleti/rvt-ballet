"""Deterministic properties of the stable-read helpers on synthetic files."""
import builtins
import hashlib
import os
from pathlib import Path
import random
import struct

import pytest

from rvtballet import stable


SAMPLE_LIMIT = stable.HEAD + 2 * stable.BLOCK * stable.NSAMPLES
NOW = 10_000
SECTOR = 4096
FREE = 0xFFFFFFFF
END = 0xFFFFFFFE


@pytest.fixture(autouse=True)
def default_stable_settings(monkeypatch):
    for name in (stable.ENV_FULL, stable.ENV_OFF, 'RVTBALLET_ALLOW_ZERO_BLOCKS'):
        monkeypatch.delenv(name, raising=False)


@pytest.mark.parametrize('size', [
    0, 1, 511, 512, 513, 4095, 4096, 4097,
    SAMPLE_LIMIT - 1, SAMPLE_LIMIT, SAMPLE_LIMIT + 1,
])
@pytest.mark.parametrize('full', [False, True])
def test_digest_at_size_boundaries(tmp_path, monkeypatch, size, full):
    data = random.Random(size).randbytes(size)
    path = tmp_path / 'boundary.bin'
    path.write_bytes(data)
    if full:
        monkeypatch.setenv(stable.ENV_FULL, '1')

    spans = stable._offsets(size)
    if size <= SAMPLE_LIMIT:
        assert spans == [(0, size)]
    else:
        assert spans[:2] == [(0, stable.HEAD), (size - stable.HEAD, stable.HEAD)]
        assert [length for _, length in spans[2:]] == [stable.BLOCK] * stable.NSAMPLES

    expected = hashlib.blake2b(digest_size=16)
    if full:
        expected.update(data)
    else:
        for offset, length in spans:
            expected.update(struct.pack('<QQ', offset, length))
            expected.update(data[offset:offset + length])

    with path.open('rb') as stream:
        assert stable.sample_hash(stream.fileno(), size) == expected.hexdigest()
    assert stable.fingerprint(path)[4] == expected.hexdigest()


def test_sparse_growth_across_sampling_cutoff(tmp_path):
    path = tmp_path / 'sparse.bin'
    rng = random.Random(401)
    head, tail = rng.randbytes(32), rng.randbytes(32)
    with path.open('wb') as stream:
        stream.write(head)
        stream.truncate(SAMPLE_LIMIT)
    before = stable.fingerprint(path)
    with path.open('ab') as stream:
        stream.write(tail)
    os.utime(path, ns=(before[1], before[1]))

    grown = stable.fingerprint(path)
    assert grown[0] == SAMPLE_LIMIT + len(tail)
    assert before.diff(grown) == ['size', 'sampled content']
    # The hole contributes the same zero bytes as an explicitly written gap.
    dense = tmp_path / 'dense.bin'
    dense.write_bytes(head + bytes(SAMPLE_LIMIT - len(head)) + tail)
    assert grown[4] == stable.fingerprint(dense)[4]


@pytest.mark.parametrize('quiet', [5, 40])
def test_side_files_expire_during_wait(tmp_path, quiet):
    path = tmp_path / 'fixture.bin'
    path.write_bytes(random.Random(21).randbytes(16))
    os.utime(path, (NOW - 100, NOW - 100))
    window = max(quiet, 30)
    fresh = tmp_path / '.fixture.bin.abcd.sgtmp'
    expired = tmp_path / 'fixture.bin.lock'
    for neighbor, age in [(fresh, window), (expired, window + 1)]:
        neighbor.touch()
        os.utime(neighbor, (NOW - age, NOW - age))

    now = NOW
    sleeps = []

    def sleep(seconds):
        nonlocal now
        sleeps.append(seconds)
        now += seconds

    assert stable.side_files(path, within=window, now=now) == [fresh.name]
    stamp = stable.wait_quiet(path, quiet=quiet, retries=1, sleep=sleep,
                              clock=lambda: now)
    # NOTE: An already old source skips settle sleep. The only sleep is backoff.
    assert sleeps == [1]
    assert stamp == stable.path_stamp(path)
    assert stable.side_files(path, within=window, now=now) == []


def test_guard_rejects_mtime_only_change(tmp_path):
    path = tmp_path / 'mtime.bin'
    data = random.Random(27).randbytes(513)
    path.write_bytes(data)
    os.utime(path, (NOW, NOW))
    with pytest.raises(stable.FileChanged) as caught:
        with stable.guard(path, quiet=1, check=False) as entry:
            os.utime(path, (NOW, NOW + 2))
    after = stable.fingerprint(path)
    assert entry.fingerprint.diff(after) == ['modification time']
    assert caught.value.why == 'modification time changed'
    assert path.read_bytes() == data


def compound_file(seed):
    """Build a v4 CFB with one regular stream and 50 data sectors."""
    stream_sectors = 50
    header = bytearray(SECTOR)
    header[:8] = bytes.fromhex('D0CF11E0A1B11AE1')
    struct.pack_into('<HHHHH', header, 24, 0x3E, 4, 0xFFFE, 12, 6)
    struct.pack_into('<IIIIIIIII', header, 40, 1, 1, 1, 0, 4096, END, 0, END, 0)
    struct.pack_into('<109I', header, 76, 0, *([FREE] * 108))

    entries = [0xFFFFFFFD, END, *range(3, stream_sectors + 2), END]
    fat = struct.pack('<1024I', *entries, *([FREE] * (1024 - len(entries))))
    directory = bytearray(SECTOR)
    for offset, name, kind in [(0, 'Root Entry', 5), (128, 'Payload', 2)]:
        encoded = (name + '\0').encode('utf-16le')
        directory[offset:offset + len(encoded)] = encoded
        child = 1 if kind == 5 else FREE
        struct.pack_into('<HBBIII', directory, offset + 64,
                         len(encoded), kind, 1, FREE, FREE, child)
        first, size = (END, 0) if kind == 5 else (2, stream_sectors * SECTOR)
        struct.pack_into('<IQ', directory, offset + 116, first, size)

    payload = random.Random(seed).randbytes(stream_sectors * SECTOR)
    return bytes(header) + fat + bytes(directory) + payload


@pytest.mark.parametrize('seed', [14, 105])
def test_cfb_v4_tail_and_truncation(tmp_path, monkeypatch, seed):
    path = tmp_path / 'synthetic.cfb'
    data = compound_file(seed)
    path.write_bytes(data)
    assert stable.cfb_check(path) is None

    path.write_bytes(data[:-SECTOR] + bytes(SECTOR))
    with pytest.raises(stable.Damaged, match='last 4 KB are all zero'):
        stable.cfb_check(path)
    monkeypatch.setenv('RVTBALLET_ALLOW_ZERO_BLOCKS', '1')
    assert stable.cfb_check(path) is None

    path.write_bytes(data[:-1])
    with pytest.raises(stable.Damaged, match='truncated: sector'):
        stable.cfb_check(path)


@pytest.mark.xfail(strict=True, raises=pytest.fail.Exception,
                   reason='cfb_check accepts an end-of-chain directory start')
def test_cfb_rejects_missing_directory_chain(tmp_path):
    path = tmp_path / 'invalid.cfb'
    data = bytearray(compound_file(80))
    struct.pack_into('<I', data, 48, END)
    path.write_bytes(data)
    with pytest.raises(stable.Damaged):
        stable.cfb_check(path)


def test_snapshot_retries_when_source_is_restored_mid_copy(tmp_path, monkeypatch):
    path = tmp_path / 'source.cfb'
    original = compound_file(41)
    path.write_bytes(original)
    before = stable.fingerprint(path)
    changed = random.Random(42).randbytes(SECTOR)
    reads = []
    real_wait = stable.wait_quiet

    def write_block(data):
        with path.open('r+b') as stream:
            stream.seek(3 * SECTOR)
            stream.write(data)
        os.utime(path, ns=(before[1], before[1]))

    class SourceReader:
        def __init__(self, stream):
            self.stream = stream

        def __enter__(self):
            self.stream.__enter__()
            return self

        def __exit__(self, *args):
            return self.stream.__exit__(*args)

        def read(self, size):
            offset = self.stream.tell()
            if offset != 3 * SECTOR or reads:
                return self.stream.read(size)
            write_block(changed)
            try:
                data = self.stream.read(size)
                reads.append(data)
                return data
            finally:
                write_block(original[offset:offset + size])

    def open_with_hook(name, mode):
        if Path(name) == path and mode == 'rb':
            return SourceReader(builtins.open(name, mode, buffering=0))
        return builtins.open(name, mode)

    def wait(name, **kwargs):
        return real_wait(name, **kwargs, sleep=lambda _: None, clock=lambda: NOW)

    monkeypatch.setattr(stable, 'open', open_with_hook, raising=False)
    monkeypatch.setattr(stable, 'wait_quiet', wait)
    monkeypatch.setattr(stable, '_free', lambda _: 1 << 30)
    messages = []
    with stable.snapshot(path, tmpdir=tmp_path, quiet=0, attempts=2,
                         chunk=SECTOR, log=messages.append) as copy:
        assert reads == [changed]
        assert stable.fingerprint(path) == before
        assert Path(copy).read_bytes() == original
        assert len(list(tmp_path.glob('rvtsnap-*'))) == 1
    assert len(messages) == 2
    assert messages[0].endswith('source changed during the copy')
    assert messages[1].endswith('stable')
    assert list(tmp_path.iterdir()) == [path]


def test_sweep_stale_snapshots_age_and_scope(tmp_path, monkeypatch):
    max_age = 120
    monkeypatch.setattr(stable.time, 'time', lambda: NOW)
    expected = {'rvtsnap-young', 'rvtsnap-exact', 'other-old'}
    for name, age in [('rvtsnap-young', max_age - 1), ('rvtsnap-exact', max_age),
                      ('rvtsnap-old', max_age + 1), ('other-old', max_age + 1)]:
        folder = tmp_path / name
        folder.mkdir()
        (folder / 'payload.bin').write_bytes(random.Random(age).randbytes(13))
        os.utime(folder, (NOW - age, NOW - age))
    link = tmp_path / 'rvtsnap-link'
    link.symlink_to(tmp_path / 'other-old', target_is_directory=True)
    os.utime(link, (NOW - max_age - 1,) * 2, follow_symlinks=False)

    stable.sweep_stale_snapshots(tmp_path, max_age=max_age)
    assert {p.name for p in tmp_path.iterdir()} == expected | {link.name}
    assert (link / 'payload.bin').read_bytes() == random.Random(max_age + 1).randbytes(13)
