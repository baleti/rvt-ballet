"""Characterize stable reads with seeded payloads and deterministic clocks."""

import contextlib
import errno
import hashlib
import math
import os
from pathlib import Path
import random
import struct

import pytest

from rvtballet import stable


@pytest.fixture(autouse=True)
def clean_environment(monkeypatch):
    for name in (stable.ENV_OFF, stable.ENV_QUIET, stable.ENV_FULL,
                 'RVTBALLET_ALLOW_ZERO_BLOCKS'):
        monkeypatch.delenv(name, raising=False)


def payload(size, seed=40):
    return random.Random(seed).randbytes(size)


def cfb(sector_shift=9):
    """Build a minimal CFB header, FAT and root directory in memory."""
    sector_size = 1 << sector_shift
    data = bytearray(sector_size * 3)
    data[:8] = bytes.fromhex('D0CF11E0A1B11AE1')
    struct.pack_into('<HHHHH', data, 24, 0x3E, 3 if sector_shift == 9 else 4,
                     0xFFFE, sector_shift, 6)
    struct.pack_into('<9I', data, 40, int(sector_shift == 12), 1, 1, 0,
                     4096, 0xFFFFFFFE, 0, 0xFFFFFFFE, 0)
    struct.pack_into('<109I', data, 76, 0, *([0xFFFFFFFF] * 108))
    entries = sector_size // 4
    struct.pack_into(f'<{entries}I', data, sector_size, 0xFFFFFFFD, 0xFFFFFFFE,
                     *([0xFFFFFFFF] * (entries - 2)))
    root = 2 * sector_size
    name = 'Root Entry\0'.encode('utf-16le')
    data[root:root + len(name)] = name
    struct.pack_into('<HBBIII', data, root + 64, len(name), 5, 1,
                     0xFFFFFFFF, 0xFFFFFFFF, 0xFFFFFFFF)
    struct.pack_into('<I', data, root + 116, 0xFFFFFFFE)
    return data


@pytest.mark.parametrize('setting,expected', [
    (' 1e-3 ', 0.001), ('0x10', 5.0), ('-0.0', -0.0), ('nan', math.nan),
])
def test_quiet_default_float_syntax(monkeypatch, setting, expected):
    monkeypatch.setenv(stable.ENV_QUIET, setting)
    value = stable.quiet_default()
    assert type(value) is float
    if math.isnan(expected):
        # NOTE: Non-finite quiet periods are accepted without validation.
        assert math.isnan(value)
    else:
        assert value == expected
        assert math.copysign(1, value) == math.copysign(1, expected)


@pytest.mark.parametrize('setting', ['false', '01', '1\n'])
def test_enabled_requires_literal_one(monkeypatch, setting):
    monkeypatch.setenv(stable.ENV_OFF, setting)
    assert stable.enabled() is True


@pytest.mark.parametrize('size,limit,full', [
    (0, 0, '1'), (31, 12, '1'), (31, 40, '1'), (31, 40, 'true'),
])
def test_sample_hash_read_limit_and_eof(tmp_path, monkeypatch, size, limit, full):
    monkeypatch.setenv(stable.ENV_FULL, full)
    path = tmp_path / 'data.bin'
    data = payload(size)
    path.write_bytes(data)
    if full == '1':
        # NOTE: A full-mode read can extend past a positive size limit.
        expected = data if limit else b''
    else:
        prefix = data[:limit]
        expected = struct.pack('<QQ', 0, len(prefix)) + prefix
    with path.open('rb') as stream:
        digest = stable.sample_hash(stream.fileno(), limit)
        assert stream.tell() == 0
    assert type(digest) is str
    assert digest == hashlib.blake2b(expected, digest_size=16).hexdigest()


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='full hashing includes bytes past the supplied size')
def test_sample_hash_full_mode_excludes_bytes_beyond_size(tmp_path, monkeypatch):
    monkeypatch.setenv(stable.ENV_FULL, '1')
    # NOTE: A read of a growing file can include bytes beyond its stamped size.
    stamped_size = 23
    original = payload(stamped_size)
    path = tmp_path / 'grown.bin'
    path.write_bytes(original + payload(2, seed=41))
    with path.open('rb') as stream:
        digest = stable.sample_hash(stream.fileno(), stamped_size)
    assert digest == hashlib.blake2b(original, digest_size=16).hexdigest()


def test_sample_hash_propagates_read_error(monkeypatch):
    def pread(fd, count, offset):
        raise OSError(errno.EIO, 'synthetic read failure')

    monkeypatch.setattr(stable.os, 'pread', pread)
    with pytest.raises(OSError, match='synthetic read failure') as error:
        stable.sample_hash(-1, 1)
    assert type(error.value) is OSError
    assert error.value.errno == errno.EIO


@pytest.mark.parametrize('size', [0, 29])
def test_fingerprint_full_hash_type(tmp_path, monkeypatch, size):
    monkeypatch.setenv(stable.ENV_FULL, '1')
    path = tmp_path / 'full.bin'
    data = payload(size)
    path.write_bytes(data)
    value = stable.fingerprint(path)
    assert type(value) is stable.Fingerprint
    assert all(type(field) is int for field in value[:4])
    assert type(value[4]) is str
    assert value == (*stable.path_stamp(path),
                     hashlib.blake2b(data, digest_size=16).hexdigest())


def test_fingerprint_reports_fstat_error(tmp_path, monkeypatch):
    def fstat(fd):
        raise OSError(errno.EBADF, 'synthetic bad descriptor')

    with monkeypatch.context() as patch:
        patch.setattr(stable.os, 'fstat', fstat)
        # NOTE: fingerprint propagates the raw error without FileChanged context.
        with pytest.raises(OSError, match='synthetic bad descriptor') as error:
            stable.fingerprint(tmp_path / 'unused.bin', fd=-1)
    assert type(error.value) is OSError


@pytest.mark.parametrize('size', [0, 23])
def test_path_stamp_follows_symlinks(tmp_path, size):
    target = tmp_path / 'data.bin'
    target.write_bytes(payload(size))
    link = tmp_path / 'link.bin'
    link.symlink_to(target.name)
    st = target.stat()
    result = stable.path_stamp(link)
    assert type(result) is tuple
    assert all(type(field) is int for field in result)
    assert result == (size, st.st_mtime_ns, st.st_ino, st.st_dev)


def test_path_stamp_dangling_symlink(tmp_path):
    link = tmp_path / 'dangling.bin'
    link.symlink_to('absent.bin')
    with pytest.raises(FileNotFoundError, match='dangling.bin') as error:
        stable.path_stamp(link)
    assert type(error.value) is FileNotFoundError
    assert error.value.errno == errno.ENOENT


@pytest.mark.parametrize('name,expected', [
    ('.model.rvt.token.sgtmp', ['.model.rvt.token.sgtmp']),
    ('model_backup', ['model_backup']),
    ('Model_backup', []),
    ('model.1234extra.txt', ['model.1234extra.txt']),
])
def test_side_files_backup_and_hidden_patterns(tmp_path, name, expected):
    neighbor = tmp_path / name
    neighbor.mkdir()
    os.utime(neighbor, (1000, 1000))
    # NOTE: Matching directories count, and the digit rule checks a prefix.
    result = stable.side_files(tmp_path / 'model.rvt', now=1000)
    assert type(result) is list
    assert all(type(item) is str for item in result)
    assert result == expected


@pytest.mark.parametrize('age,sleeps', [(-301, [0.2]), (5, [])])
def test_wait_quiet_age_boundaries(tmp_path, age, sleeps):
    path = tmp_path / 'empty.bin'
    path.write_bytes(payload(0))
    os.utime(path, (1000 - age, 1000 - age))
    recorded = []
    result = stable.wait_quiet(path, quiet=5, retries=0, clock=lambda: 1000,
                               sleep=recorded.append)
    assert type(result) is tuple
    assert result == stable.path_stamp(path)
    assert recorded == sleeps


@pytest.mark.parametrize('quiet', [0, 5])
def test_wait_quiet_fresh_side_files(tmp_path, quiet):
    path = tmp_path / 'data.bin'
    path.write_bytes(payload(7))
    os.utime(path, (900, 900))
    for suffix in ('d', 'b', 'c', 'a'):
        neighbor = tmp_path / f'data.bin.{suffix}'
        neighbor.write_bytes(payload(0))
        os.utime(neighbor, (1000, 1000))

    def wait():
        return stable.wait_quiet(path, quiet=quiet, retries=0, settle=0,
                                 clock=lambda: 1000)

    if quiet:
        with pytest.raises(stable.InUse, match=r'fresh side file\(s\)') as error:
            wait()
        assert type(error.value) is stable.InUse
        assert 'data.bin.a, data.bin.b, data.bin.c' in error.value.why
        assert 'data.bin.d' not in error.value.why
    else:
        assert wait() == stable.path_stamp(path)


@pytest.mark.parametrize('vanish_on_second_stamp', [False, True])
def test_wait_quiet_wraps_stat_failure(tmp_path, vanish_on_second_stamp):
    path = tmp_path / 'vanished.bin'
    if vanish_on_second_stamp:
        path.write_bytes(payload(7))
    with pytest.raises(stable.InUse, match='cannot stat it') as error:
        stable.wait_quiet(path, quiet=0, retries=0, sleep=lambda _: path.unlink())
    assert type(error.value) is stable.InUse
    assert 'vanished.bin' in str(error.value)
    assert isinstance(error.value.__context__, FileNotFoundError)


def test_cfb_check_version_four(tmp_path):
    path = tmp_path / 'v4.bin'
    path.write_bytes(cfb(12))
    assert stable.cfb_check(path) is None


@pytest.mark.parametrize('offset,value,message', [
    (76, 3, 'FAT sector 3 beyond end of file'),
    (512 + 4, 0xFFFFFFFF, 'directory start sector 1 is marked free'),
    (512 + 8, 0xFFFFFFFE, 'sector 2 needs 2048 bytes'),
])
def test_cfb_check_structural_diagnostics(tmp_path, offset, value, message):
    data = cfb()
    struct.pack_into('<I', data, offset, value)
    path = tmp_path / 'damaged.bin'
    path.write_bytes(data)
    with pytest.raises(stable.Damaged, match=message) as error:
        stable.cfb_check(path)
    assert type(error.value) is stable.Damaged
    assert path.name in str(error.value)


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='cfb_check accepts an end-of-chain directory start')
def test_cfb_check_rejects_missing_directory(tmp_path):
    data = cfb()
    # NOTE: The end-of-chain marker bypasses directory validation.
    struct.pack_into('<I', data, 48, 0xFFFFFFFE)
    path = tmp_path / 'missing-directory.bin'
    path.write_bytes(data)
    try:
        stable.cfb_check(path)
    except stable.Damaged as error:
        assert type(error) is stable.Damaged
        assert 'directory' in str(error)
    else:
        assert False, 'accepted a CFB with no directory start'


@pytest.fixture
def no_wait(monkeypatch):
    monkeypatch.setattr(stable, 'wait_quiet', lambda *args, **kwargs: None)


@pytest.mark.parametrize('contents', ['valid', 'empty', 'vanishes'])
def test_guard_checks_container_and_closing_path(tmp_path, no_wait, contents):
    path = tmp_path / 'guarded.bin'
    path.write_bytes(payload(0) if contents == 'empty' else cfb())
    if contents == 'empty':
        with pytest.raises(stable.Damaged, match='zero length') as error:
            with stable.guard(path):
                pytest.fail('entered guard for empty file')
        assert type(error.value) is stable.Damaged
    elif contents == 'vanishes':
        with pytest.raises(stable.FileChanged, match='cannot read it any more') as error:
            with stable.guard(path):
                path.unlink()
        assert type(error.value) is stable.FileChanged
    else:
        with stable.guard(path) as guard:
            assert type(guard) is stable._Guard
            assert guard.path == path
            assert type(guard.fingerprint) is stable.Fingerprint
            assert guard.verify() is None


@pytest.mark.parametrize('case', ['missing', 'empty', 'age and type'])
def test_sweep_stale_snapshots(tmp_path, monkeypatch, case):
    monkeypatch.setattr(stable.time, 'time', lambda: 1000)
    if case == 'missing':
        base = tmp_path / 'missing'
    else:
        base = tmp_path
    remaining = []
    if case == 'age and type':
        for name, mtime in [('rvtsnap-old', 989), ('rvtsnap-edge', 990),
                            ('rvtsnap-new', 991), ('other-old', 989)]:
            directory = base / name
            directory.mkdir()
            os.utime(directory, (mtime, mtime))
        (base / 'rvtsnap-link').symlink_to('other-old', target_is_directory=True)
        (base / 'rvtsnap-file').write_bytes(payload(8))
        os.utime(base / 'rvtsnap-file', (989, 989))
        remaining = ['other-old', 'rvtsnap-edge', 'rvtsnap-file',
                     'rvtsnap-link', 'rvtsnap-new']
    assert stable.sweep_stale_snapshots(base, max_age=10) is None
    if base.exists():
        assert sorted(path.name for path in base.iterdir()) == remaining


@pytest.mark.parametrize('chunk', [-1, 0, 512])
def test_snapshot_chunk_and_space_boundary(tmp_path, no_wait, monkeypatch, chunk):
    source = tmp_path / 'copy.bin'
    data = cfb()
    source.write_bytes(data)
    # NOTE: The capacity check adds a 64 MiB reserve to the file size.
    monkeypatch.setattr(stable, '_free', lambda path: len(data) + (64 << 20))
    messages = []
    if chunk == 0:
        with pytest.raises(stable.InUse, match='every one of 1 snapshot attempts') as error:
            with stable.snapshot(source, tmpdir=tmp_path, attempts=1, chunk=chunk,
                                 log=messages.append):
                pytest.fail('accepted an empty copy')
        assert type(error.value) is stable.InUse
        # NOTE: A zero chunk reads nothing but is reported as a changing source.
        assert 'source changed' in messages[0]
    else:
        with stable.snapshot(source, tmpdir=tmp_path, chunk=chunk,
                             log=messages.append) as copy:
            assert type(copy) is str
            assert Path(copy).read_bytes() == data
            assert Path(copy).parent.stat().st_mode & 0o777 == 0o700
        assert 'stable' in messages[0]
    assert len(messages) == 1
    assert list(tmp_path.iterdir()) == [source]


@pytest.mark.parametrize('args', [['--quiet-secs=nope'], ['--quiet-secs', '']])
def test_run_invalid_quiet_value(args, monkeypatch, capsys):
    monkeypatch.setenv(stable.ENV_OFF, '1')
    result = stable.run(args, lambda *_: pytest.fail('callback ran'))
    assert type(result) is int
    assert result == 2
    assert '--quiet-secs needs a number' in capsys.readouterr().err


def test_run_missing_quiet_value(capsys):
    # NOTE: A bare trailing --quiet-secs is forwarded to the callback.
    result = stable.run(iter(['--quiet-secs']), lambda args, say: tuple(args))
    assert type(result) is tuple
    assert result == ('--quiet-secs',)
    assert capsys.readouterr().err == ''


def test_run_snapshot_substitutes_and_cleans_up(tmp_path, monkeypatch, capsys):
    path = tmp_path / 'input.RFA'
    path.write_bytes(cfb())
    copy = str(tmp_path / 'private.bin')

    @contextlib.contextmanager
    def snapshot(source, quiet, log):
        assert source == str(path)
        assert quiet == 0.5
        log('synthetic snapshot')
        yield copy

    monkeypatch.setattr(stable, 'snapshot', snapshot)
    args = [str(path), '--snapshot', '--quiet-secs=.5']
    result = stable.run(args, lambda argv, say: argv)
    assert type(result) is list
    assert result == [copy]
    assert args == [str(path), '--snapshot', '--quiet-secs=.5']
    assert stable._ACTIVE == []
    assert 'rvt-ballet: synthetic snapshot' in capsys.readouterr().err


@pytest.mark.parametrize('kind,diagnostic', [
    (stable.FileChanged, 'changed during read'),
    (stable.InUse, 'retry later or use --snapshot'),
    (stable.Damaged, 'is not a complete .rvt'),
])
@pytest.mark.parametrize('why', ['', 'seeded read failure', 'sector (17)'])
def test_exception_constructor_preserves_path_and_reason(tmp_path, kind, diagnostic, why):
    path = tmp_path / 'nested' / 'model.bin'
    error = kind(path, why)
    assert type(error) is kind
    assert isinstance(error, RuntimeError)
    assert error.path is path
    assert error.why == why
    assert path.name in str(error)
    assert str(path.parent) not in str(error)
    assert diagnostic in str(error)
    assert f'({why})' in str(error)


@pytest.mark.parametrize('other,expected', [
    ((1, 3, 8, 9, 'b'), ['modification time', 'sampled content']),
    ((1, 2, 8, 9, 'a'), []),
    ((2, 2, 0, 0, 'a'), ['size']),
])
def test_fingerprint_diff_accepts_plain_tuples(other, expected):
    value = stable.Fingerprint((1, 2, 0, 0, 'a'))
    result = value.diff(other)
    assert type(result) is list
    assert result == expected
