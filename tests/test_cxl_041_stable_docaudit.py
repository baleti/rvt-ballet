"""Synthetic probes for stable.py claims not pinned by the existing suite."""

import builtins
import errno
import hashlib
import os
from pathlib import Path
import random
import stat
import struct
from types import SimpleNamespace

import pytest

from rvtballet import stable


FREE = 0xFFFFFFFF
END = 0xFFFFFFFE
FAT = 0xFFFFFFFD
DIFAT = 0xFFFFFFFC
NOW = 1_000_000_000


def payload(size, seed=41):
    return random.Random(seed).randbytes(size)


def cfb(shift=9, sectors=2, *, external_fat=False):
    """Generate an empty compound container with optional external FAT lookup."""
    ss = 1 << shift
    data = bytearray(payload((sectors + 1) * ss))
    data[:ss] = bytes(ss)
    data[:8] = bytes.fromhex('D0CF11E0A1B11AE1')
    struct.pack_into('<5H', data, 24, 62, 3 if shift == 9 else 4,
                     0xFFFE, shift, 6)
    struct.pack_into('<9I', data, 40, int(shift == 12), 1, 1, 0, 4096,
                     END, 0, 2 if external_fat else END, int(external_fat))
    struct.pack_into('<109I', data, 76, *([FREE if external_fat else 0] + [FREE] * 108))
    struct.pack_into('<%dI' % (ss // 4), data, ss, FAT, END,
                     *([DIFAT] if external_fat else []),
                     *([FREE] * (ss // 4 - 2 - int(external_fat))))
    data[2 * ss:3 * ss] = bytes(ss)
    name = 'Root Entry\0'.encode('utf-16le')
    data[2 * ss:2 * ss + len(name)] = name
    struct.pack_into('<HBBIII', data, 2 * ss + 64, len(name), 5, 1, FREE, FREE, FREE)
    struct.pack_into('<I', data, 2 * ss + 116, END)
    if external_fat:
        struct.pack_into('<%dI' % (ss // 4), data, 3 * ss, 0,
                         *([FREE] * (ss // 4 - 2)), END)
    return data


@pytest.fixture(autouse=True)
def stable_environment(monkeypatch):
    for name in (stable.ENV_OFF, stable.ENV_QUIET, stable.ENV_FULL,
                 'RVTBALLET_ALLOW_ZERO_BLOCKS'):
        monkeypatch.delenv(name, raising=False)


def memory_fd(monkeypatch, data):
    fd = 41

    def pread(handle, length, offset):
        assert handle == fd
        return bytes(data[offset:offset + length])

    def fstat(handle):
        assert handle == fd
        return SimpleNamespace(st_size=len(data))

    monkeypatch.setattr(stable, 'os', SimpleNamespace(pread=pread, fstat=fstat,
                                                      environ=os.environ, path=os.path))
    return fd


def test_sample_layout_and_byte_budget():
    for size in (1 << 20, 1 << 40):
        head, tail, *interior = stable._offsets(size)
        assert head == (0, 65536)
        assert tail == (size - 65536, 65536)
        assert len(interior) == 16
        assert all(length == 4096 for _, length in interior)
        assert sum(length for _, length in [head, tail, *interior]) == 192 * 1024
        step = (size - 65536) // 17
        assert all(0 <= offset - i * step < 4096
                   for i, (offset, _) in enumerate(interior, 1))
        # NOTE: Spacing is jittered, rather than exactly uniform.
        gaps = {b[0] - a[0] for a, b in zip(interior, interior[1:])}
        assert len(gaps) > 1
    # NOTE: At the cutoff a single read covers the whole file.
    assert stable._offsets(192 * 1024) == [(0, 192 * 1024)]


def test_fingerprint_read_budget_and_full_hash_switch(tmp_path, monkeypatch):
    path = tmp_path / 'generated.bin'
    data = payload((8 << 20) + 17)
    path.write_bytes(data)
    reads = []
    real_pread = os.pread

    def pread(fd, length, offset):
        block = real_pread(fd, length, offset)
        reads.append((offset, len(block)))
        return block

    monkeypatch.setattr(stable.os, 'pread', pread)
    monkeypatch.setenv(stable.ENV_FULL, 'true')
    before = stable.fingerprint(path)
    # NOTE: Sampled mode reads 192 KiB, and the actual stat is handle-based.
    assert sum(length for _, length in reads) == 192 * 1024
    assert len(reads) == 18
    assert before[:4] == stable.path_stamp(path)

    monkeypatch.setenv(stable.ENV_FULL, '1')
    reads.clear()
    full = stable.fingerprint(path)
    assert reads == [(0, 8 << 20), (8 << 20, 17)]
    assert full[4] == hashlib.blake2b(data, digest_size=16).hexdigest()
    offset = 65536
    assert all(not start <= offset < start + length
               for start, length in stable._offsets(len(data)))
    with path.open('r+b') as stream:
        stream.seek(offset)
        stream.write(bytes([data[offset] ^ 1]))
    os.utime(path, ns=(before[1], before[1]))
    assert full.diff(stable.fingerprint(path)) == ['sampled content']
    monkeypatch.delenv(stable.ENV_FULL)
    assert stable.fingerprint(path) == before


@pytest.mark.parametrize('error_type', [stable.FileChanged, stable.InUse, stable.Damaged])
def test_exception_fields(error_type):
    path = Path('nested/generated.rvt')
    error = error_type(path, 'synthetic reason')
    assert isinstance(error, RuntimeError)
    assert error.path is path
    assert error.why == 'synthetic reason'
    assert 'generated.rvt' in str(error) and 'nested' not in str(error)
    assert '(synthetic reason)' in str(error)


def test_fingerprint_read_error_is_raw_and_owned_handle_is_closed(tmp_path, monkeypatch):
    path = tmp_path / 'generated.bin'
    path.write_bytes(payload(16))
    error = OSError(errno.EIO, 'synthetic read error')
    handles = []

    def fail(fd, length, offset):
        handles.append(fd)
        raise error

    monkeypatch.setattr(stable.os, 'pread', fail)
    # NOTE: A failed read propagates the original OSError.
    with pytest.raises(OSError) as caught:
        stable.fingerprint(path)
    assert caught.value is error
    with pytest.raises(OSError) as closed:
        os.fstat(handles[0])
    assert closed.value.errno == errno.EBADF


def test_side_file_savegate_and_loose_matching(tmp_path):
    names = ['.generated.rvt.hash.rand.sgtmp', 'generated.rvt.rand',
             'generated.1234.rvt', 'generated_backup', 'generated.12345.txt',
             'generated-other.sgtmp', 'unrelated.tmp', '.other.rvt.hash.rand.sgtmp']
    for name in names:
        path = tmp_path / name
        path.touch()
        os.utime(path, (NOW, NOW))
    # NOTE: Four initial digits suffice, and an unrelated *.tmp is skipped.
    assert stable.side_files(tmp_path / 'generated.rvt', now=NOW) == sorted(names[:6])


@pytest.mark.parametrize('age,should_settle', [(-301, True), (-300, False), (5, False)])
def test_quiet_skew_and_exact_age(monkeypatch, age, should_settle):
    stamp = (10, (NOW - age) * 10**9, 1, 1)
    monkeypatch.setattr(stable, 'path_stamp', lambda path: stamp)
    sleeps = []
    if age == -300:
        with pytest.raises(stable.InUse, match='modified -300.0 s ago'):
            stable.wait_quiet('generated.rvt', retries=0, sleep=sleeps.append, clock=lambda: NOW)
    else:
        monkeypatch.setattr(stable, 'side_files', lambda *a, **kw: [])
        assert stable.wait_quiet('generated.rvt', retries=0, sleep=sleeps.append,
                                 clock=lambda: NOW) == stamp
    assert sleeps == ([0.2] if should_settle else [])


@pytest.mark.parametrize('quiet,window', [(0, None), (5, 30), (45, 45)])
def test_quiet_side_file_window(tmp_path, quiet, window):
    path = tmp_path / 'generated.rvt'
    path.write_bytes(payload(16))
    os.utime(path, (NOW - 100, NOW - 100))
    neighbor = path.with_suffix('.rvt.tmp')
    neighbor.touch()
    os.utime(neighbor, (NOW - (window or 0), NOW - (window or 0)))
    sleeps = []
    options = dict(quiet=quiet, retries=0, sleep=sleeps.append, clock=lambda: NOW)
    if window is None:
        assert stable.wait_quiet(path, **options) == stable.path_stamp(path)
        assert sleeps == [0.2]
    else:
        with pytest.raises(stable.InUse, match='fresh side file'):
            stable.wait_quiet(path, **options)
        assert sleeps == []
        os.utime(neighbor, (NOW - window - 1, NOW - window - 1))
        assert stable.wait_quiet(path, **options) == stable.path_stamp(path)


@pytest.mark.parametrize('reject', [
    False,
    pytest.param(True, marks=pytest.mark.xfail(strict=True, raises=AssertionError,
                 reason='settle ignores inode and device changes')),
])
def test_settle_replacement_stamp(monkeypatch, reject):
    stamps = iter([(16, NOW * 10**9, 1, 1), (16, NOW * 10**9, 2, 2)])
    monkeypatch.setattr(stable, 'path_stamp', lambda path: next(stamps))
    try:
        result = stable.wait_quiet('generated.rvt', quiet=0, retries=0, sleep=lambda n: None)
    except stable.InUse:
        assert reject
    else:
        # NOTE: The settle test compares only size and mtime_ns.
        assert result == (16, NOW * 10**9, 2, 2)
        assert not reject


@pytest.mark.parametrize('change', ['tail', 'final-block', 'two-spread', 'one-spread',
                                    'head', 'short', 'small'])
def test_zero_regions(monkeypatch, change):
    size = 192 * 1024 if change == 'small' else 1 << 20
    data = bytearray(payload(size))
    spans = stable._offsets(size)
    regions = {
        'tail': [(size - 65536, 65536)],
        'final-block': [(size - 4096, 4096)],
        'two-spread': spans[2:4],
        'one-spread': spans[2:3],
        'head': [(0, 65536)],
        'short': [(spans[2][0], 4095)] if len(spans) > 2 else [],
        'small': [(size - 4096, 4096)],
    }
    for offset, length in regions[change]:
        data[offset:offset + length] = bytes(length)
        if change == 'short':
            data[offset + length] = 1
    fd = memory_fd(monkeypatch, data)
    messages = {'tail': 'last 64 KB', 'final-block': 'last 4 KB',
                'two-spread': 'several sampled regions'}
    if change in messages:
        with pytest.raises(stable.Damaged, match=messages[change]):
            stable._zero_blocks('generated.rvt', fd, size)
    else:
        # NOTE: Small files have no zero-region check and the head is ignored.
        assert stable._zero_blocks('generated.rvt', fd, size) is None


def test_zero_region_override(monkeypatch):
    data = cfb(12, 255)
    data[-4096:] = bytes(4096)
    fd = memory_fd(monkeypatch, data)
    for value in ('0', 'true'):
        monkeypatch.setenv('RVTBALLET_ALLOW_ZERO_BLOCKS', value)
        with pytest.raises(stable.Damaged, match='last 4 KB'):
            stable.cfb_check('generated.rvt', fd)
    monkeypatch.setenv('RVTBALLET_ALLOW_ZERO_BLOCKS', '1')
    assert stable.cfb_check('generated.rvt', fd) is None


@pytest.mark.parametrize('case,message', [
    ('valid-v4', None), ('external-fat', None), ('short-difat', 'truncated DIFAT'),
    ('short-fat', 'FAT sector 7 beyond end'),
    ('last-used', 'sector 4 needs 3072 bytes'),
    ('free-directory', 'marked free'), ('no-used', 'no sector in use'),
])
def test_cfb_fat_scan_and_difat(monkeypatch, case, message):
    external = case in ('external-fat', 'short-difat')
    data = cfb(12 if case == 'valid-v4' else 9, 3 if external else 2,
               external_fat=external)
    if case == 'short-difat':
        del data[-1]
    elif case == 'short-fat':
        struct.pack_into('<I', data, 76, 7)
    elif case == 'last-used':
        struct.pack_into('<I', data, 512 + 4 * 4, END)
    elif case == 'free-directory':
        struct.pack_into('<I', data, 516, FREE)
    elif case == 'no-used':
        struct.pack_into('<2I', data, 512, FREE, FREE)
    fd = memory_fd(monkeypatch, data)
    if message:
        with pytest.raises(stable.Damaged, match=message):
            stable.cfb_check('generated.rvt', fd)
    else:
        assert stable.cfb_check('generated.rvt', fd) is None


CFB_BUGS = [
    pytest.param(case, reject, id=case + ('-reject' if reject else '-current'),
                 marks=(pytest.mark.xfail(strict=True, raises=AssertionError, reason=reason)
                        if reject else []))
    for case, reason in (
        ('fat-link', 'FAT entry can point beyond EOF'),
        ('missing-directory', 'reserved directory start bypasses validation'),
        ('difat-count', 'DIFAT traversal permits one extra sector'),
    )
    for reject in (False, True)
]


@pytest.mark.parametrize('case,reject', CFB_BUGS)
def test_cfb_accepts_damaged_container(monkeypatch, case, reject):
    if case == 'difat-count':
        data = cfb(sectors=4, external_fat=True)
        struct.pack_into('<128I', data, 1536, *([FREE] * 127), 3)
        struct.pack_into('<128I', data, 2048, 0, *([FREE] * 126), END)
        struct.pack_into('<I', data, 512 + 3 * 4, DIFAT)
    else:
        data = cfb()
        struct.pack_into('<I', data, 516 if case == 'fat-link' else 48,
                         200 if case == 'fat-link' else END)
    fd = memory_fd(monkeypatch, data)
    rejected = False
    try:
        stable.cfb_check('generated.rvt', fd)
    except stable.Damaged:
        rejected = True
    # NOTE: Each malformed container currently passes the structural check.
    assert rejected is reject


def test_guard_verify_reports_disappearing_source(tmp_path):
    path = tmp_path / 'generated.bin'
    path.write_bytes(payload(16))
    verifier = stable._Guard(path)
    assert verifier.path == path and verifier.fingerprint is None
    verifier.fingerprint = stable.fingerprint(path)
    assert verifier.verify() is None
    path.unlink()
    with pytest.raises(stable.FileChanged, match='cannot read it any more') as caught:
        verifier.verify()
    assert isinstance(caught.value.__context__, FileNotFoundError)


def test_sweep_respects_age_owner_and_entry_type(tmp_path, monkeypatch):
    monkeypatch.setattr(stable.time, 'time', lambda: NOW)
    monkeypatch.setattr(stable.tempfile, 'gettempdir', lambda: str(tmp_path))
    real_lstat = os.lstat
    cutoff = NOW - 6 * 3600

    for name, mtime in [('rvtsnap-old', cutoff - 1), ('rvtsnap-edge', cutoff),
                        ('rvtsnap-new', cutoff + 1), ('rvtsnap-foreign', cutoff - 1),
                        ('other', cutoff - 1)]:
        directory = tmp_path / name
        directory.mkdir()
        (directory / 'payload.bin').write_bytes(payload(16))
        os.utime(directory, (mtime, mtime))
    (tmp_path / 'rvtsnap-file').write_bytes(payload(16))
    (tmp_path / 'rvtsnap-link').symlink_to(tmp_path / 'other')
    for name in ('rvtsnap-link', 'rvtsnap-file'):
        os.utime(tmp_path / name, (cutoff - 1, cutoff - 1), follow_symlinks=False)
    (tmp_path / 'rvtsnap-vanished').mkdir()

    def lstat(path, *args, **kwargs):
        name = Path(path).name if isinstance(path, (str, os.PathLike)) else None
        if name == 'rvtsnap-vanished':
            raise FileNotFoundError(path)
        entry = real_lstat(path, *args, **kwargs)
        if name == 'rvtsnap-foreign':
            return SimpleNamespace(st_mode=entry.st_mode, st_mtime=entry.st_mtime,
                                   st_uid=os.getuid() + 1)
        return entry

    monkeypatch.setattr(stable.os, 'lstat', lstat)
    # NOTE: Age, name, type and owner suffice, even with a tiny payload.
    stable.sweep_stale_snapshots()
    assert {entry.name for entry in tmp_path.iterdir()} == {
        'rvtsnap-edge', 'rvtsnap-new', 'rvtsnap-foreign', 'other',
        'rvtsnap-file', 'rvtsnap-link', 'rvtsnap-vanished',
    }
    assert stable.sweep_stale_snapshots(tmp_path / 'missing') is None


def write_model(tmp_path, *, large=False):
    path = tmp_path / 'generated.rvt'
    path.write_bytes(cfb(sectors=2047 if large else 2))
    os.utime(path, (NOW, NOW))
    return path


def test_snapshot_space_boundary_and_privacy(tmp_path, monkeypatch):
    source = write_model(tmp_path)
    size = source.stat().st_size
    threshold = size + (64 << 20)
    monkeypatch.setattr(stable, 'wait_quiet', lambda *a, **kw: None)
    free = threshold - 1
    calls = []

    def available(base):
        calls.append(base)
        return free

    monkeypatch.setattr(stable, '_free', available)
    # NOTE: Even one byte below file size plus 64 MiB is refused.
    with pytest.raises(OSError) as error:
        with stable.snapshot(source, tmpdir=tmp_path):
            pytest.fail('snapshot exceeded available space')
    assert error.value.errno == errno.ENOSPC
    assert list(tmp_path.iterdir()) == [source]
    free = threshold
    with stable.snapshot(source, tmpdir=tmp_path) as destination:
        copied = Path(destination)
        assert stat.S_IMODE(copied.parent.stat().st_mode) == 0o700
        assert copied.read_bytes() == source.read_bytes()
    assert calls == [tmp_path, tmp_path]
    assert list(tmp_path.iterdir()) == [source]


@pytest.mark.parametrize('mode', [
    'sampled', 'full',
    pytest.param('reject', marks=pytest.mark.xfail(strict=True, raises=AssertionError,
                 reason='snapshot accepts changed bytes outside the sampled spans')),
])
def test_snapshot_unsampled_rewrite(tmp_path, monkeypatch, mode):
    source = write_model(tmp_path, large=True)
    original = source.read_bytes()
    stamp = source.stat()
    offset = 65536
    assert all(not start <= offset < start + length
               for start, length in stable._offsets(len(original)))
    modified = bytearray(original)
    modified[offset] ^= 1
    if mode == 'full':
        monkeypatch.setenv(stable.ENV_FULL, '1')

    monkeypatch.setattr(stable, '_free', lambda base: 1 << 30)
    events = []
    monkeypatch.setattr(stable, 'wait_quiet', lambda path, quiet: events.append(('wait', quiet)))
    real_open = builtins.open

    def open_with_transient_rewrite(path, mode, *args, **kwargs):
        if Path(path) == source and mode == 'rb':
            events.append(('copy', None))
            source.write_bytes(modified)
            os.utime(source, ns=(stamp.st_atime_ns, stamp.st_mtime_ns))
        return real_open(path, mode, *args, **kwargs)

    monkeypatch.setattr(stable, 'open', open_with_transient_rewrite, raising=False)
    fingerprint = stable.fingerprint

    def restore_before_source_recheck(path):
        if Path(path) == source and events[-1][0] == 'copy':
            source.write_bytes(original)
            os.utime(source, ns=(stamp.st_atime_ns, stamp.st_mtime_ns))
            events.append(('restore', None))
        return fingerprint(path)

    monkeypatch.setattr(stable, 'fingerprint', restore_before_source_recheck)
    copied = None
    messages = []
    try:
        with stable.snapshot(source, tmpdir=tmp_path, attempts=2, quiet=3,
                             log=messages.append) as destination:
            copied = Path(destination).read_bytes()
    except stable.InUse as error:
        assert 'every one of 2' in error.why
    assert source.read_bytes() == original
    assert list(tmp_path.iterdir()) == [source]
    if mode == 'full':
        assert copied is None
        assert events == [('wait', 3), ('copy', None), ('restore', None)] * 2
        assert all('source changed' in message for message in messages)
    elif mode == 'sampled':
        # NOTE: Default snapshot hashes the same sampled spans as fingerprint.
        assert copied == modified
        assert events == [('wait', 3), ('copy', None), ('restore', None)]
        assert len(messages) == 1 and 'stable' in messages[0]
    else:
        assert copied is None


@pytest.mark.parametrize('suppress', [
    False,
    pytest.param(True, marks=pytest.mark.xfail(strict=True, raises=AssertionError,
                 reason='run delivers query output before closing fingerprint')),
])
def test_run_output_precedes_closing_fingerprint(tmp_path, monkeypatch, capsys, suppress):
    source = write_model(tmp_path)
    monkeypatch.setattr(stable, 'wait_quiet', lambda *a, **kw: None)
    answers = []

    def query(argv, say):
        assert argv == [str(source)]
        say(Path(argv[0]).read_bytes())
        source.write_bytes(payload(source.stat().st_size, seed=42))

    expected = source.read_bytes()
    assert stable.run([str(source)], query, answers.append) == 75
    result = capsys.readouterr()
    assert 'changed during read' in result.err
    assert len(result.err.splitlines()) == 1
    # NOTE: The diagnostic cannot retract an answer already sent to say.
    assert answers == ([] if suppress else [expected])


def test_run_private_snapshot_and_suffixes(tmp_path, monkeypatch, capsys):
    source = write_model(tmp_path)
    sources = [source, *(source.with_suffix(ext) for ext in ('.RTE', '.rfa', '.rft'))]
    for path in sources[1:]:
        path.write_bytes(source.read_bytes())
    monkeypatch.setattr(stable.tempfile, 'gettempdir', lambda: str(tmp_path))
    monkeypatch.setattr(stable, '_free', lambda base: 1 << 30)
    waits = []
    monkeypatch.setattr(stable, 'wait_quiet', lambda path, quiet: waits.append((path, quiet)))
    seen = []
    missing = str(tmp_path / 'missing.rvt')

    def query(argv, say):
        # NOTE: .rft is included and a nonexistent .rvt argument stays literal.
        assert argv[-1] == missing
        for original, argument in zip(sources, argv[:-1]):
            copied = Path(argument)
            assert copied != original
            assert copied.name == original.name
            assert copied.read_bytes() == original.read_bytes()
            seen.append(copied)
        return 19

    args = ['--snapshot', str(source), '--quiet-secs=2.5', *map(str, sources[1:]), missing]
    assert stable.run(args, query) == 19
    assert waits == [(str(path), 2.5) for path in sources]
    assert len(seen) == len(sources)
    assert all(not copy.parent.exists() for copy in seen)
    assert capsys.readouterr().err.count('stable') == len(sources)


@pytest.mark.parametrize('error', [FileNotFoundError, PermissionError])
def test_run_maps_read_error_with_guarded_path(tmp_path, monkeypatch, capsys, error):
    path = write_model(tmp_path)
    monkeypatch.setattr(stable, 'wait_quiet', lambda *a, **kw: None)

    def query(argv, say):
        raise error('synthetic read failure')

    assert stable.run([str(path)], query) == 75
    assert capsys.readouterr().err == (
        f'rvt-ballet: file changed during read ({error.__name__}), retry\n')


@pytest.mark.parametrize('reject', [
    False,
    pytest.param(True, marks=pytest.mark.xfail(strict=True, raises=AssertionError,
                 reason='full hashing silently fingerprints premature EOF')),
])
def test_full_fingerprint_premature_eof(tmp_path, monkeypatch, reject):
    source = write_model(tmp_path)
    first_bytes = source.read_bytes()[:512]
    monkeypatch.setenv(stable.ENV_FULL, '1')
    monkeypatch.setattr(stable.os, 'pread', lambda fd, size, off: first_bytes if off == 0 else b'')
    value = None
    try:
        value = stable.fingerprint(source)
    except (OSError, stable.FileChanged):
        pass
    if value is not None:
        # NOTE: A prefix digest is returned with the original full size.
        assert value[0] == 1536
        assert value[4] == hashlib.blake2b(first_bytes, digest_size=16).hexdigest()
    assert (value is None) is reject


@pytest.mark.parametrize('reject', [
    False,
    pytest.param(True, marks=pytest.mark.xfail(strict=True, raises=AssertionError,
                 reason='closing guard fingerprint misses an unsampled rewrite')),
])
def test_guard_returns_unsampled_rewrite(tmp_path, monkeypatch, reject):
    source = write_model(tmp_path, large=True)
    offset = 65536
    original = source.read_bytes()
    stamp = source.stat()
    assert all(not start <= offset < start + length
               for start, length in stable._offsets(len(original)))
    monkeypatch.setattr(stable, 'wait_quiet', lambda *a, **kw: None)

    def read_during_save():
        with stable.guard(source):
            modified = bytearray(original)
            modified[offset] ^= 1
            source.write_bytes(modified)
            os.utime(source, ns=(stamp.st_atime_ns, stamp.st_mtime_ns))
            return source.read_bytes()[offset]

    try:
        answer = read_during_save()
    except stable.FileChanged:
        assert reject
    else:
        # NOTE: The guard accepts an edit missed by its closing fingerprint.
        assert answer == original[offset] ^ 1
        assert not reject


def test_quiet_checks_stamp_even_with_clock_skew(monkeypatch):
    stamp = (16, (NOW + 301) * 10**9, 1, 1)
    stamps = iter([stamp, (17, *stamp[1:])])
    sleeps = []
    monkeypatch.setattr(stable, 'path_stamp', lambda path: next(stamps))
    with pytest.raises(stable.InUse, match='size or modification time still changing'):
        stable.wait_quiet('generated.rvt', retries=0, sleep=sleeps.append, clock=lambda: NOW)
    assert sleeps == [0.2]


@pytest.mark.parametrize('args', [['--quiet-secs', 'invalid'], ['--quiet-secs=invalid']])
def test_run_nonnumeric_quiet_flag(args, capsys):
    assert stable.run(args, lambda argv, say: pytest.fail('unexpected query')) == 2
    assert capsys.readouterr().err == 'rvt-ballet: --quiet-secs needs a number\n'


def test_run_lone_quiet_option_is_forwarded():
    seen = []
    # NOTE: The wrapper only consumes the two-token form when a value follows.
    stable.run(['--quiet-secs'], lambda argv, say: seen.extend(argv))
    assert seen == ['--quiet-secs']


@pytest.mark.parametrize('error_type', [KeyboardInterrupt, SystemExit, stable.FileChanged])
def test_guard_special_exceptions_bypass_changed_file_verification(tmp_path, monkeypatch,
                                                                 error_type):
    source = write_model(tmp_path)
    monkeypatch.setattr(stable, 'wait_quiet', lambda *a, **kw: None)
    error = (error_type(source, 'body failure') if error_type is stable.FileChanged
             else error_type('body failure'))
    # NOTE: These three exceptions are kept even if the source changes.
    with pytest.raises(error_type) as caught:
        with stable.guard(source):
            source.write_bytes(payload(512))
            raise error
    assert caught.value is error


def test_cfb_descriptor_read_error_is_raw(monkeypatch):
    error = OSError(errno.EIO, 'synthetic header read error')

    def pread(fd, size, offset):
        raise error

    monkeypatch.setattr(stable, 'os',
                        SimpleNamespace(pread=pread,
                                        fstat=lambda fd: SimpleNamespace(st_size=1536)))
    # NOTE: The documented Damaged result covers structural checks. I/O errors escape.
    with pytest.raises(OSError) as caught:
        stable.cfb_check('generated.rvt', fd=41)
    assert caught.value is error
