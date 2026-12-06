"""Scaling checks over repeatable, synthetic CFBs and directory listings."""

import math
import os
import random
import struct
import time
import tracemalloc
from functools import partial

import pytest

from rvtballet import stable


SCALES = (1, 2, 4, 8)
SECTOR = 512
FREE, END, FAT = 0xFFFFFFFF, 0xFFFFFFFE, 0xFFFFFFFD


def compound_file(stream_sectors, *, broken_link=False):
    """Build a version 3 CFB with one regular stream and header-only DIFAT."""
    rng = random.Random(164)
    fat_count = math.ceil((stream_sectors + 1) / 127)
    assert 8 <= stream_sectors and fat_count <= 109
    first = fat_count + 1
    total = first + stream_sectors
    header = bytearray(SECTOR)
    header[:8] = bytes.fromhex('D0CF11E0A1B11AE1')
    struct.pack_into('<HHHHH', header, 24, 0x3E, 3, 0xFFFE, 9, 6)
    struct.pack_into('<II', header, 44, fat_count, fat_count)
    struct.pack_into('<IIIII', header, 56, 4096, END, 0, END, 0)
    struct.pack_into('<109I', header, 76, *range(fat_count), *([FREE] * (109 - fat_count)))

    directory = bytearray(SECTOR)
    for offset, label, kind, child, start, size in (
        (0, 'Root Entry', 5, 1, END, 0),
        (128, 'Synthetic', 2, FREE, first, stream_sectors * SECTOR),
    ):
        name = (label + '\0').encode('utf-16le')
        directory[offset:offset + len(name)] = name
        struct.pack_into('<HBBIII', directory, offset + 64, len(name), kind, 1,
                         FREE, FREE, child)
        struct.pack_into('<IQ', directory, offset + 116, start, size)

    entries = [FAT] * fat_count + [END] + list(range(first + 1, total)) + [END]
    if broken_link:
        entries[first] = total
    entries.extend([FREE] * (128 * fat_count - len(entries)))
    return (bytes(header) + struct.pack(f'<{len(entries)}I', *entries)
            + directory + rng.randbytes(stream_sectors * SECTOR))


@pytest.fixture(autouse=True)
def stable_environment(monkeypatch):
    for name in (stable.ENV_OFF, stable.ENV_FULL, 'RVTBALLET_ALLOW_ZERO_BLOCKS'):
        monkeypatch.delenv(name, raising=False)
    # Keep the real quiet checks, without the intentional wall-clock delay.
    monkeypatch.setattr(stable, 'wait_quiet', partial(stable.wait_quiet, settle=0))


def measure(workloads, repeats):
    times, peaks = [], []
    for operation in workloads:
        operation()
        samples = []
        for _ in range(3):
            start = time.perf_counter()
            for _ in range(repeats):
                operation()
            samples.append((time.perf_counter() - start) / repeats)
        times.append(min(samples))

        tracemalloc.start()
        try:
            operation()
            peaks.append(tracemalloc.get_traced_memory()[1])
        finally:
            tracemalloc.stop()
    return times, peaks


class SuperlinearRuntime(AssertionError):
    pass


def check_bounds(workloads, sizes, repeats, bytes_per_unit):
    times, peaks = measure(workloads, repeats)
    print(f'sizes={sizes} seconds={times} peaks={peaks}')
    assert times[-1] < 3, times
    assert all(peak < bytes_per_unit * size for peak, size in zip(peaks, sizes)), peaks
    ratio = times[-1] / times[0]
    if ratio >= 20:
        raise SuperlinearRuntime(f'8n/n timing ratio {ratio:.2f}: {times}')


@pytest.mark.parametrize('entry, repeats, bytes_per_unit', [
    ('fingerprint-sampled', 30, 2),
    ('fingerprint-full', 10, 95),
    ('cfb_check', 30, 1),
    ('guard', 20, 2),
    ('snapshot', 5, 5),
])
def test_container_scaling(entry, repeats, bytes_per_unit, tmp_path, monkeypatch):
    if entry == 'fingerprint-full':
        monkeypatch.setenv(stable.ENV_FULL, '1')
    if entry == 'snapshot':
        # Make the benchmark independent of the host's free-space quota.
        monkeypatch.setattr(stable, '_free', lambda path: 1 << 30)

    def guarded(path):
        with stable.guard(path, quiet=0):
            pass

    def copied(path):
        with stable.snapshot(path, tmpdir=tmp_path, quiet=0, chunk=64 << 10):
            pass

    operation = {
        'fingerprint-sampled': stable.fingerprint,
        'fingerprint-full': stable.fingerprint,
        'cfb_check': stable.cfb_check,
        'guard': guarded,
        'snapshot': copied,
    }[entry]
    workloads, sizes = [], []
    for scale in SCALES:
        # All sizes stay in the sampled fingerprint's fixed-read regime.
        data = compound_file(512 * scale)
        path = tmp_path / f'synthetic-{scale}.bin'
        path.write_bytes(data)
        workloads.append(partial(operation, path))
        sizes.append(len(data))
    check_bounds(workloads, sizes, repeats, bytes_per_unit)


@pytest.mark.parametrize('entry', ['side_files', 'wait_quiet'])
def test_directory_scaling(entry, tmp_path):
    workloads, sizes = [], []
    for scale in SCALES:
        directory = tmp_path / str(scale)
        directory.mkdir()
        target = directory / 'synthetic.bin'
        target.touch()
        os.utime(target, (100, 100))
        count = 128 * scale
        for index in range(count):
            neighbor = directory / f'unrelated-{index:04d}.tmp'
            neighbor.touch()
        if entry == 'side_files':
            operation = partial(stable.side_files, target)
        else:
            operation = partial(stable.wait_quiet, target, quiet=5, clock=lambda: 110)
        workloads.append(operation)
        sizes.append(count + 1)
    check_bounds(workloads, sizes, repeats=10, bytes_per_unit=220)


def test_run_scaling(tmp_path):
    source = tmp_path / 'synthetic.rvt'
    source.write_bytes(compound_file(8))
    sizes = [16 * scale for scale in SCALES]
    workloads = [
        partial(stable.run, ['--quiet-secs=0', *([str(source)] * count)], lambda args, say: 0)
        for count in sizes
    ]
    check_bounds(workloads, sizes, repeats=5, bytes_per_unit=3600)


@pytest.mark.xfail(
    strict=True, raises=SuperlinearRuntime,
    reason='run scans the shared directory once per guarded argument',
)
def test_run_shared_directory_scaling(tmp_path, monkeypatch):
    source = tmp_path / 'synthetic.rvt'
    source.write_bytes(compound_file(8))
    os.utime(source, (100, 100))
    workloads, sizes = [], []
    for scale in SCALES:
        count = 16 * scale
        names = [source.name] + [f'unrelated-{i:05d}.tmp' for i in range(128 * count)]
        args = ['--quiet-secs=5', *([str(source)] * count)]

        def operation(names=names, args=args):
            with monkeypatch.context() as patch:
                patch.setattr(stable.os, 'listdir', lambda path: names.copy())
                assert stable.run(args, lambda argv, say: 0) == 0

        workloads.append(operation)
        sizes.append(len(names) + count)
    check_bounds(workloads, sizes, repeats=1, bytes_per_unit=45)


@pytest.mark.xfail(
    strict=True, raises=pytest.fail.Exception,
    reason='cfb_check accepts an out-of-file FAT successor',
)
def test_cfb_rejects_link_past_end(tmp_path):
    path = tmp_path / 'broken.bin'
    path.write_bytes(compound_file(8, broken_link=True))
    with pytest.raises(stable.Damaged):
        stable.cfb_check(path)
