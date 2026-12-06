"""Seeded state transitions using only generated compound files."""
import errno
import hashlib
import os
from pathlib import Path
import random
import struct
import sys
import time
from threading import Event, Thread

import pytest

from rvtballet import stable


FREE = 0xFFFFFFFF
END = 0xFFFFFFFE
NOW = 1_700_000_000
ZERO_ENV = 'RVTBALLET_ALLOW_ZERO_BLOCKS'
ENV_KEYS = (stable.ENV_OFF, stable.ENV_QUIET, stable.ENV_FULL, ZERO_ENV)
HAS_PROC_FD = sys.platform.startswith('linux') and os.path.isdir('/proc/self/fd')


def compound(rng, sectors=2):
    """An empty v3 container, optionally with free sectors at the end."""
    fat_count = (sectors + 127) // 128
    header = bytearray(512)
    header[:8] = bytes.fromhex('D0CF11E0A1B11AE1')
    struct.pack_into('<HHHHH', header, 24, 0x3E, 3, 0xFFFE, 9, 6)
    struct.pack_into('<9I', header, 40, 0, fat_count, fat_count, 0,
                     4096, END, 0, END, 0)
    difat = list(range(fat_count)) + [FREE] * (109 - fat_count)
    struct.pack_into('<109I', header, 76, *difat)
    entries = [0xFFFFFFFD] * fat_count + [END]
    entries += [FREE] * (128 * fat_count - len(entries))
    fat = struct.pack('<%dI' % len(entries), *entries)
    directory = bytearray(512)
    name = 'Root Entry\0'.encode('utf-16le')
    directory[:len(name)] = name
    struct.pack_into('<HBBIII', directory, 64, len(name), 5, 1, FREE, FREE, FREE)
    directory[80:96] = rng.randbytes(16)
    struct.pack_into('<I', directory, 116, END)
    return bytes(header) + fat + bytes(directory) + bytes(512 * (sectors - fat_count - 1))


def shuffled_steps(rng, choices):
    # Include every action, then add seeded repeats and shuffle the 24 steps.
    steps = list(choices) + rng.choices(choices, k=24 - len(choices))
    rng.shuffle(steps)
    return steps


def container_sizes():
    return {name: len(value) for name, value in vars(stable).items()
            if isinstance(value, (list, dict, set, tuple, frozenset))}


def fd_count():
    return len(os.listdir('/proc/self/fd'))


@pytest.fixture(autouse=True)
def clean_environment(monkeypatch):
    for key in ENV_KEYS:
        monkeypatch.delenv(key, raising=False)
    assert stable._ACTIVE == []


@pytest.fixture
def resources():
    before = fd_count() if HAS_PROC_FD else None
    containers = container_sizes()

    def check():
        assert stable._ACTIVE == []
        assert container_sizes() == containers
        if before is not None:
            assert fd_count() == before

    yield check
    check()


@pytest.fixture
def fast_wait(monkeypatch, tmp_path):
    wait_quiet = stable.wait_quiet

    def wait(path, **kwargs):
        return wait_quiet(path, **kwargs, clock=lambda: NOW, sleep=lambda _: None)

    monkeypatch.setattr(stable, 'wait_quiet', wait)
    monkeypatch.setattr(stable, '_free', lambda _: 1 << 30)
    monkeypatch.setattr(stable.tempfile, 'tempdir', str(tmp_path))


def age(path, seconds):
    os.utime(path, (NOW - seconds, NOW - seconds))


@pytest.mark.parametrize('seed', [282, 9301])
def test_run_sequence(tmp_path, monkeypatch, capsys, resources, fast_wait, seed):
    rng = random.Random(seed)
    source, other = [tmp_path / name for name in ('first.rvt', 'second.rvt')]
    valid = {source: compound(rng), other: compound(rng)}
    bad = rng.randbytes(37)
    stale = tmp_path / 'rvtsnap-stale'
    recent = tmp_path / 'rvtsnap-recent'
    side = tmp_path / 'second.rvt.lock'
    inactive = False
    quiet = 5
    fresh = False
    damaged = False
    actions = ('toggle', 'quiet', 'side', 'damage', 'reset', 'guard', 'snapshot',
               'change', 'callback-error', 'nested', 'bad-option')

    for action in shuffled_steps(rng, actions):
        if action == 'toggle':
            inactive = not inactive
            monkeypatch.setenv(stable.ENV_OFF, '1' if inactive else '0')
        elif action == 'quiet':
            raw, quiet = rng.choice([('0', 0), ('2.5', 2.5), ('bad', 5)])
            monkeypatch.setenv(stable.ENV_QUIET, raw)
        elif action == 'side':
            fresh = not fresh
        elif action == 'damage':
            damaged = not damaged
        elif action == 'reset':
            inactive = fresh = damaged = False
            quiet = 5
            for key in ENV_KEYS:
                monkeypatch.delenv(key, raising=False)

        contents = {source: valid[source], other: bad if damaged else valid[other]}
        snapshot = action == 'snapshot'
        argv = [str(source), str(other)]
        if snapshot:
            argv.append('--snapshot')
        if action == 'bad-option':
            argv.append('--quiet-secs=bad')

        # NOTE: An already old file skips the settle delay described in
        # wait_quiet's docstring. With quiet=0, side files are ignored.
        if action == 'bad-option':
            expected = (2, (), ('needs a number',))
        elif not inactive and fresh and quiet:
            expected = (75, (), ('fresh side file',))
        elif not inactive and damaged:
            expected = (1, (), ('signature',))
        else:
            status = 'callback-error' if action == 'callback-error' else 19
            diagnostics = ()
            if action == 'change' and not inactive:
                status, diagnostics = 75, ('changed during read',)
            expected = (status, ((not inactive, snapshot and not inactive,
                                  tuple(contents.values())),), diagnostics)

        def invoke():
            for path, data in contents.items():
                path.write_bytes(data)
                age(path, 120)
            if fresh:
                side.touch()
                age(side, 0)
            else:
                side.unlink(missing_ok=True)

            if snapshot:
                now = time.time()
                for directory, elapsed in ((stale, 7 * 3600), (recent, 0)):
                    directory.mkdir(exist_ok=True)
                    (directory / 'copy.rvt').write_bytes(valid[source])
                    os.utime(directory, (now - elapsed, now - elapsed))

            seen = []
            copies = []

            def callback(args, say):
                paths = tuple(map(Path, args))
                copied = paths != (source, other)
                if copied:
                    copies.extend(paths)
                    assert all(path.parent.name.startswith('rvtsnap-') for path in paths)
                    assert len({path.parent for path in paths}) == 2
                seen.append((bool(stable._ACTIVE), copied,
                             tuple(path.read_bytes() for path in paths)))
                if action == 'nested':
                    assert stable.run(args, lambda inner, _: tuple(inner)) == tuple(args)
                if action == 'change':
                    source.write_bytes(valid[source] + bad)
                if action == 'callback-error':
                    raise OSError(errno.EIO, 'injected callback failure')
                return 19

            try:
                status = stable.run(argv, callback)
            except OSError as error:
                assert (error.errno, error.strerror) == (errno.EIO, 'injected callback failure')
                status = 'callback-error'
            captured = capsys.readouterr()
            assert captured.out == ''
            diagnostics = tuple(line for line in captured.err.splitlines()
                                if not line.startswith('rvt-ballet: snapshot '))
            assert all(not path.parent.exists() for path in copies)
            remaining = {source, other, side} if fresh else {source, other}
            if snapshot:
                remaining.add(recent)
                if inactive:
                    remaining.add(stale)
            assert set(tmp_path.iterdir()) == remaining
            if snapshot:
                assert (recent / 'copy.rvt').read_bytes() == valid[source]
                if inactive:
                    (stale / 'copy.rvt').unlink()
                    stale.rmdir()
                (recent / 'copy.rvt').unlink()
                recent.rmdir()
            resources()
            return status, tuple(seen), diagnostics

        first, second = invoke(), invoke()
        assert first == second, (seed, action)
        status, seen, diagnostics = expected
        assert first[:2] == (status, seen), (seed, action)
        assert len(first[2]) == len(diagnostics)
        assert all(fragment in line for line, fragment in zip(first[2], diagnostics))


def expected_digest(data, full):
    framed = data if full else struct.pack('<QQ', 0, len(data)) + data
    return hashlib.blake2b(framed, digest_size=16).hexdigest()


@pytest.mark.parametrize('seed', [17, 282])
def test_handle_and_environment_sequence(tmp_path, monkeypatch, resources, seed):
    rng = random.Random(seed)
    original = compound(rng)
    large = compound(rng, sectors=400)
    sparse = tmp_path / 'free-sectors.rvt'
    sparse.write_bytes(large)
    path = tmp_path / 'changing.rvt'
    path.write_bytes(original)
    current = original
    full = allow_zero = False
    actions = ('full', 'allow-zero', 'replace', 'damage', 'unlink', 'reset', 'probe')

    with path.open('rb') as stream:
        borrowed = stream.fileno()
        opened = os.fstat(borrowed)
        stream.seek(29)
        for action in shuffled_steps(rng, actions):
            if action == 'full':
                full = not full
                monkeypatch.setenv(stable.ENV_FULL, '1' if full else '0')
            elif action == 'allow-zero':
                allow_zero = not allow_zero
                monkeypatch.setenv(ZERO_ENV, '1' if allow_zero else '0')
            elif action in ('replace', 'damage', 'reset'):
                if action == 'reset':
                    current = original
                    full = allow_zero = False
                    for key in ENV_KEYS:
                        monkeypatch.delenv(key, raising=False)
                else:
                    current = compound(rng) if action == 'replace' else rng.randbytes(73)
                replacement = tmp_path / 'replacement'
                replacement.write_bytes(current)
                replacement.replace(path)
            elif action == 'unlink':
                path.unlink(missing_ok=True)
                current = None

            def observe():
                pinned = stable.fingerprint(path, fd=borrowed)
                assert stable.cfb_check(path, fd=borrowed) is None
                assert stream.tell() == 29
                if current is None:
                    with pytest.raises(FileNotFoundError) as error:
                        stable.fingerprint(path)
                    current_hash = type(error.value)
                else:
                    current_hash = stable.fingerprint(path)[4]

                try:
                    stable.cfb_check(sparse)
                except stable.Damaged as error:
                    zero_result = error.why
                else:
                    zero_result = None
                return pinned, current_hash, zero_result

            before = fd_count() if HAS_PROC_FD else None
            first, second = observe(), observe()
            assert first == second, (seed, action)
            pinned, current_hash, zero_result = first
            assert pinned == (len(original), opened.st_mtime_ns, opened.st_ino,
                              opened.st_dev, expected_digest(original, full))
            assert current_hash == (FileNotFoundError if current is None
                                    else expected_digest(current, full))
            if allow_zero:
                assert zero_result is None
            else:
                assert zero_result is not None and 'all zero' in zero_result
            if before is not None:
                assert fd_count() == before
    resources()


@pytest.mark.skipif(not HAS_PROC_FD, reason='requires Linux /proc/self/fd')
def test_fd_counts_include_failed_cfb_calls(tmp_path):
    rng = random.Random(742)
    good, bad = tmp_path / 'good.rvt', tmp_path / 'bad.rvt'
    good.write_bytes(compound(rng))
    bad.write_bytes(rng.randbytes(73))
    before = fd_count()
    for path in shuffled_steps(rng, [good, bad]):
        if path == bad:
            with pytest.raises(stable.Damaged, match='signature'):
                stable.cfb_check(path)
        else:
            assert stable.cfb_check(path) is None
        assert fd_count() == before


@pytest.mark.xfail(strict=True, reason='FAT link beyond EOF is accepted')
def test_cfb_rejects_out_of_range_fat_link(tmp_path):
    data = bytearray(compound(random.Random(282)))
    struct.pack_into('<I', data, 512 + 4, 7)
    path = tmp_path / 'bad-link.rvt'
    path.write_bytes(data)
    with pytest.raises(stable.Damaged):
        stable.cfb_check(path)


@pytest.mark.xfail(strict=True, reason='process-global _ACTIVE bypasses independent concurrent runs')
def test_run_checks_independent_call_while_another_is_active(tmp_path, fast_wait, resources):
    rng = random.Random(282)
    good, bad = tmp_path / 'good.rvt', tmp_path / 'bad.rvt'
    good.write_bytes(compound(rng))
    bad.write_bytes(rng.randbytes(73))
    age(good, 120)
    age(bad, 120)
    entered, release = Event(), Event()
    worker_status = []

    def hold(args, say):
        entered.set()
        assert release.wait(5)
        return 19

    worker = Thread(target=lambda: worker_status.append(stable.run([str(good)], hold)))
    worker.start()
    try:
        assert entered.wait(5)
        seen = []
        status = stable.run([str(bad)], lambda args, _: seen.append(args) or 19)
    finally:
        release.set()
        worker.join(timeout=5)
    assert not worker.is_alive()
    assert worker_status == [19]
    resources()
    assert (status, seen) == (1, [])
