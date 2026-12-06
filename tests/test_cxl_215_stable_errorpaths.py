"""Synthetic error paths through the stable-read entry points."""

import errno
import os
from pathlib import Path
import random
import struct

import pytest

from rvtballet import stable


FREE = 0xFFFFFFFF
END = 0xFFFFFFFE


@pytest.fixture(autouse=True)
def stable_environment(monkeypatch):
    for name in (stable.ENV_OFF, stable.ENV_FULL, 'RVTBALLET_ALLOW_ZERO_BLOCKS'):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(stable, '_ACTIVE', [])


@pytest.fixture
def input_file(tmp_path):
    """Check input bytes and metadata and reject any leftover directory entry."""
    inputs = {}

    def create(data, name='synthetic.rvt', mtime=1000):
        path = tmp_path / name
        path.write_bytes(data)
        os.utime(path, (mtime, mtime))
        inputs[path] = (bytes(data), stable.path_stamp(path), path.stat().st_mode)
        return path

    yield create

    assert set(tmp_path.iterdir()) == set(inputs)
    for path, (data, stamp, mode) in inputs.items():
        assert path.read_bytes() == data
        assert stable.path_stamp(path) == stamp
        assert path.stat().st_mode == mode


def container():
    # Seed all opaque bytes. Overlay CFB fields and reserved bytes required by
    # the format so mutations start from a consistent header and FAT.
    rng = random.Random(215)
    data = bytearray(rng.randbytes(1536))
    data[:24] = bytes.fromhex('D0CF11E0A1B11AE1') + bytes(16)
    struct.pack_into('<HHHHH', data, 24, 0x3E, 3, 0xFFFE, 9, 6)
    data[34:44] = bytes(10)
    struct.pack_into('<IIIIIIII', data, 44, 1, 1, 0, 4096, END, 0, END, 0)
    struct.pack_into('<109I', data, 76, 0, *([FREE] * 108))
    struct.pack_into('<128I', data, 512, 0xFFFFFFFD, END, *([FREE] * 126))
    data[1024:] = bytes(512)
    name = 'Root Entry\0'.encode('utf-16le')
    data[1024:1024 + len(name)] = name
    struct.pack_into('<HBBIII', data, 1088, len(name), 5, 1, FREE, FREE, FREE)
    struct.pack_into('<I', data, 1140, END)
    return data


def error_from(error):
    def fail(*args, **kwargs):
        raise error

    return fail


@pytest.fixture
def fast(monkeypatch):
    original = stable.wait_quiet

    def wait(path, **kwargs):
        return original(path, sleep=lambda seconds: None, clock=lambda: 1100, **kwargs)

    monkeypatch.setattr(stable, 'wait_quiet', wait)
    monkeypatch.setattr(stable, '_free', lambda path: 1 << 30)


@pytest.mark.parametrize('probe', [1, 2])
def test_wait_translates_stat_error(input_file, monkeypatch, probe):
    path = input_file(random.Random(1).randbytes(20))
    error = PermissionError('injected stamp denial')
    original = stable.path_stamp
    calls = []

    def stamp(candidate):
        calls.append(candidate)
        if len(calls) == probe:
            raise error
        return original(candidate)

    with monkeypatch.context() as patch:
        patch.setattr(stable, 'path_stamp', stamp)
        with pytest.raises(stable.InUse, match='cannot stat it: injected stamp denial') as exc:
            stable.wait_quiet(path, quiet=0, retries=0, settle=0)
    assert exc.value.__context__ is error
    assert calls == [path] * probe


def test_wait_reports_fresh_side_file(input_file):
    path = input_file(random.Random(2).randbytes(20))
    input_file(random.Random(3).randbytes(15), 'synthetic.rvt.lock')
    with pytest.raises(stable.InUse, match=r'fresh side file\(s\): synthetic\.rvt\.lock'):
        stable.wait_quiet(path, quiet=5, retries=0, clock=lambda: 1010)


@pytest.mark.parametrize(('offset', 'value', 'message'), [
    (68, 2, 'truncated DIFAT'),
    (76, 2, 'FAT sector 2 beyond end of file'),
    (48, 2, 'directory start sector 2 is marked free in the FAT'),
])
def test_cfb_uncovered_structural_failures(input_file, offset, value, message):
    data = container()
    struct.pack_into('<I', data, offset, value)
    if offset == 68:
        struct.pack_into('<I', data, 72, 1)
        struct.pack_into('<I', data, 76, FREE)
    path = input_file(data)
    with pytest.raises(stable.Damaged, match=message):
        stable.cfb_check(path)


def test_cfb_directory_lookup_short_read(input_file, monkeypatch):
    path = input_file(container())
    pread = os.pread

    def short(fd, length, offset):
        return pread(fd, 3 if (length, offset) == (4, 516) else length, offset)

    monkeypatch.setattr(stable.os, 'pread', short)
    with pytest.raises(stable.Damaged, match='directory start sector 1 is marked free'):
        stable.cfb_check(path)


@pytest.mark.parametrize(('regions', 'message'), [
    ('tail', 'the last 64 KB are all zero'),
    ('last_block', 'the last 4 KB are all zero'),
    ('spread', 'several sampled regions are all zero'),
])
def test_cfb_rejects_zero_regions(input_file, regions, message):
    data = container() + random.Random(4).randbytes((1 << 20) - 1536)
    if regions == 'tail':
        data[-65536:] = bytes(65536)
    elif regions == 'last_block':
        data[-4096:] = bytes(4096)
    else:
        # First two spread samples of a 1 MiB file, away from the CFB metadata.
        for start in (58822, 117644):
            data[start:start + 4096] = bytes(4096)
    path = input_file(data)
    with pytest.raises(stable.Damaged, match=message):
        stable.cfb_check(path)


@pytest.mark.parametrize('full_hash', ['0', '1'])
def test_hash_propagates_pread_failure(input_file, monkeypatch, full_hash):
    path = input_file(random.Random(5).randbytes(20))
    monkeypatch.setenv(stable.ENV_FULL, full_hash)
    monkeypatch.setattr(stable.os, 'pread', error_from(OSError('injected pread failure')))
    with path.open('rb') as stream:
        with pytest.raises(OSError, match='injected pread failure'):
            stable.sample_hash(stream.fileno(), 20)
        assert os.fstat(stream.fileno()).st_size == 20


@pytest.mark.parametrize('body_fails', [False, True])
def test_guard_reports_failed_closing_fingerprint(input_file, monkeypatch, fast, body_fails):
    path = input_file(container())
    error = OSError('injected closing read failure')
    body_error = ValueError('injected body failure')

    with pytest.raises(stable.FileChanged, match='cannot read it any more: injected closing read') as exc:
        with stable.guard(path, quiet=5):
            monkeypatch.setattr(stable, 'fingerprint', error_from(error))
            if body_fails:
                raise body_error
    assert exc.value.__cause__ is (body_error if body_fails else None)
    assert exc.value.__context__ is error


@pytest.mark.parametrize('operation', ['listdir', 'lstat'])
def test_sweep_ignores_inaccessible_entries(input_file, tmp_path, monkeypatch, operation):
    path = input_file(random.Random(6).randbytes(20), 'rvtsnap-synthetic')
    real = getattr(os, operation)
    denied = tmp_path if operation == 'listdir' else path
    seen = []

    def fail_one(candidate, *args, **kwargs):
        if candidate == denied or candidate == str(denied):
            seen.append(candidate)
            raise PermissionError('injected sweep denial')
        return real(candidate, *args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(stable.os, operation, fail_one)
        assert stable.sweep_stale_snapshots(tmp_path) is None
    assert len(seen) == 1


def test_snapshot_rejects_inconsistent_destination_hash(input_file, tmp_path, monkeypatch, fast):
    path = input_file(container())
    original = stable.fingerprint
    copies = []

    def fingerprint(candidate):
        result = original(candidate)
        if Path(candidate) != path:
            copies.append(Path(candidate))
            return stable.Fingerprint((*result[:4], 'injected mismatched hash'))
        return result

    monkeypatch.setattr(stable, 'fingerprint', fingerprint)
    # NOTE: retry exhaustion raises InUse, including a destination-only mismatch.
    with pytest.raises(stable.InUse, match='changed during every one of 2 snapshot attempts'):
        with stable.snapshot(path, tmpdir=tmp_path, quiet=5, attempts=2):
            pytest.fail('mismatched destination was yielded')
    assert len(copies) == 2
    assert all(not copy.exists() for copy in copies)


def test_snapshot_requires_space_for_reserve(input_file, tmp_path, monkeypatch, fast):
    data = container()
    path = input_file(data)
    monkeypatch.setattr(stable, '_free', lambda base: len(data) + (64 << 20) - 1)
    # NOTE: the capacity check adds a 64 MiB reserve to the source size.
    with pytest.raises(OSError, match='not enough free space') as exc:
        with stable.snapshot(path, tmpdir=tmp_path, quiet=5):
            pytest.fail('snapshot entered without reserve')
    assert exc.value.errno == errno.ENOSPC


def test_snapshot_interrupted_after_destination_created(input_file, tmp_path, monkeypatch, fast):
    path = input_file(container())
    original = stable.fingerprint

    def fingerprint(candidate):
        if Path(candidate) != path:
            assert Path(candidate).stat().st_size == path.stat().st_size
            raise KeyboardInterrupt('injected copy verification interrupt')
        return original(candidate)

    monkeypatch.setattr(stable, 'fingerprint', fingerprint)
    with pytest.raises(KeyboardInterrupt, match='copy verification interrupt'):
        with stable.snapshot(path, tmpdir=tmp_path, quiet=5):
            pytest.fail('interrupted snapshot was yielded')


@pytest.mark.parametrize('option', [['--quiet-secs', 'bad'], ['--quiet-secs=bad']])
def test_run_diagnoses_invalid_quiet_option(input_file, capsys, option):
    path = input_file(container())
    argv = [*option, str(path)]
    assert stable.run(argv, lambda *args: pytest.fail('callback ran')) == 2
    assert capsys.readouterr() == ('', 'rvt-ballet: --quiet-secs needs a number\n')
    assert argv == [*option, str(path)]
    assert stable._ACTIVE == []


@pytest.mark.parametrize('kind', [FileNotFoundError, PermissionError])
def test_run_maps_open_race_on_detected_model(input_file, monkeypatch, fast, capsys, kind):
    path = input_file(container())
    monkeypatch.setattr(stable, 'fingerprint', error_from(kind('injected entry race')))
    assert stable.run([str(path)], lambda *args: pytest.fail('callback ran')) == 75
    assert capsys.readouterr() == (
        '', f'rvt-ballet: file changed during read ({kind.__name__}), retry\n',
    )
    assert stable._ACTIVE == []


@pytest.mark.parametrize('failure', ['side_file', 'closing_read'])
def test_run_maps_real_guard_failures(input_file, monkeypatch, fast, capsys, failure):
    path = input_file(container())
    calls = []
    if failure == 'side_file':
        input_file(random.Random(7).randbytes(15), 'synthetic.rvt.lock', mtime=1090)

    def query(argv, say):
        calls.append(argv)
        monkeypatch.setattr(stable, 'fingerprint',
                            error_from(OSError('injected closing read failure')))
        return 0

    assert stable.run(['--quiet-secs=5', str(path)], query) == 75
    captured = capsys.readouterr()
    assert captured.out == ''
    assert stable._ACTIVE == []
    if failure == 'side_file':
        assert calls == []
        assert 'fresh side file(s): synthetic.rvt.lock' in captured.err
    else:
        assert calls == [[str(path)]]
        assert 'cannot read it any more: injected closing read failure' in captured.err


def test_run_snapshot_rejects_bad_directory_and_cleans_copy(
    input_file, tmp_path, monkeypatch, fast, capsys,
):
    data = container()
    struct.pack_into('<I', data, 48, 2)
    path = input_file(data)
    original = stable.snapshot

    def snapshot(candidate, **kwargs):
        return original(candidate, tmpdir=tmp_path, **kwargs)

    monkeypatch.setattr(stable, 'snapshot', snapshot)
    assert stable.run(['--snapshot', str(path)], lambda *args: pytest.fail('callback ran')) == 1
    captured = capsys.readouterr()
    assert captured.out == ''
    assert 'directory start sector 2 is marked free in the FAT' in captured.err
    assert stable._ACTIVE == []


@pytest.mark.xfail(strict=True, reason='cfb_check accepts a reserved directory start sector')
@pytest.mark.parametrize('directory_start', [END, FREE])
def test_cfb_rejects_reserved_directory_start(input_file, directory_start):
    data = container()
    struct.pack_into('<I', data, 48, directory_start)
    path = input_file(data)
    with pytest.raises(stable.Damaged, match='directory'):
        stable.cfb_check(path)


@pytest.mark.xfail(strict=True, reason='snapshot suppresses removal failure and leaves a truncated copy')
def test_snapshot_reports_failed_partial_copy_cleanup(input_file, tmp_path, monkeypatch, fast):
    path = input_file(container())
    original_open = open
    unlink = os.unlink
    residue = []

    def deny_copy_removal(name, *args, **kwargs):
        if os.path.basename(name) == path.name:
            raise PermissionError('injected removal denial')
        return unlink(name, *args, **kwargs)

    def interrupted_open(name, mode):
        if mode == 'xb':
            with original_open(name, mode) as stream:
                stream.write(path.read_bytes()[:17])
            residue.append(Path(name))
            raise OSError('injected partial copy failure')
        return original_open(name, mode)

    try:
        with monkeypatch.context() as patch:
            patch.setattr(stable, 'open', interrupted_open, raising=False)
            patch.setattr(stable.os, 'unlink', deny_copy_removal)
            with pytest.raises(OSError, match='injected partial copy failure'):
                with stable.snapshot(path, tmpdir=tmp_path, quiet=5):
                    pytest.fail('partial copy was yielded')
        assert residue
        assert not residue[0].exists(), 'snapshot left a truncated file after cleanup'
    finally:
        for copy in residue:
            copy.unlink(missing_ok=True)
            if copy.parent.exists():
                copy.parent.rmdir()
