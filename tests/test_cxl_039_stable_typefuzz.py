"""Seeded malformed inputs at the stable-read API boundary."""
import hashlib
import math
import os
from pathlib import Path
import random
import signal
import struct
import sys

import pytest

from rvtballet import stable


SEED = 39039
rng = random.Random(SEED)
VALUES = {
    'none': None,
    'empty': '',
    'list': [],
    'huge': 1 << 100,
    'negative': -rng.randrange(2, 30),
    'nan': float('nan'),
    'text': 'synthetic-' + str(rng.randrange(1000)),
    'bytes': rng.randbytes(6).hex().encode('ascii'),
    'long': 'x' * 8192,
    'unicode': '\u96ea-\U0001f680',
}
TEXT = {'empty', 'text', 'bytes', 'long', 'unicode'}
NUMBER = {'huge', 'negative', 'nan'}


class OutOfScopeMutation(BaseException):
    """Report filesystem side effects even in expected failures."""


class CallTimeout(BaseException):
    """Keep timeout failures outside the API's ordinary exception boundary."""


@pytest.fixture(scope='module')
def mutation_scope():
    # Audit hooks cannot be removed. The hook is inert outside a timed call.
    roots = []

    def audit(event, args):
        if not roots:
            return
        if event == 'open':
            if not args[2] & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC):
                return
        elif event not in {'os.mkdir', 'os.chmod', 'os.remove', 'os.rmdir',
                           'os.rename', 'os.utime', 'shutil.rmtree'}:
            return
        paths = args[:2] if event == 'os.rename' else args[:1]
        for path in paths:
            if not Path(os.fsdecode(path)).resolve().is_relative_to(roots[-1]):
                raise OutOfScopeMutation((event, path))

    sys.addaudithook(audit)
    return roots


@pytest.fixture
def bounded(tmp_path, monkeypatch, mutation_scope):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(stable.tempfile, 'tempdir', str(tmp_path))
    for name in (stable.ENV_OFF, stable.ENV_QUIET, stable.ENV_FULL,
                 'RVTBALLET_ALLOW_ZERO_BLOCKS'):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(stable, '_ACTIVE', [])
    original = stable.wait_quiet

    def wait(path, **kwargs):
        kwargs.setdefault('sleep', lambda seconds: None)
        kwargs.setdefault('clock', lambda: 1000)
        return original(path, **kwargs)

    monkeypatch.setattr(stable, 'wait_quiet', wait)

    def expired(signum, frame):
        raise CallTimeout('stable call exceeded 2 seconds')

    def call(func, *args, allowed=(), **kwargs):
        previous = signal.signal(signal.SIGALRM, expired)
        mutation_scope.append(tmp_path.resolve())
        try:
            signal.setitimer(signal.ITIMER_REAL, 2)
            try:
                return func(*args, **kwargs)
            except allowed:
                return None
        finally:
            signal.setitimer(signal.ITIMER_REAL, 0)
            mutation_scope.pop()
            signal.signal(signal.SIGALRM, previous)

    return call


@pytest.fixture
def source(tmp_path):
    path = tmp_path / '\u96ea.rvt'
    path.write_bytes(random.Random(SEED + 1).randbytes(751))
    os.utime(path, (900, 900))
    return path


def enter(manager, inspect=lambda value: value):
    with manager as value:
        return inspect(value)


def known_bug(reason):
    return pytest.mark.xfail(strict=True, reason=reason,
                             raises=(AssertionError, TypeError, AttributeError,
                                     OverflowError))


def matrix(operations, bugs):
    cases = []
    for operation in operations:
        for case in VALUES:
            reason = bugs.get((operation, case))
            cases.append(pytest.param(
                operation, case, id=f'{operation}-{case}',
                marks=known_bug(reason) if reason else (),
            ))
    return cases


PATH_OPERATIONS = ('fingerprint', 'path_stamp', 'side_files', 'wait_quiet',
                   'cfb_check', 'guard', 'snapshot', '_free')


@pytest.mark.parametrize('operation,case', matrix(PATH_OPERATIONS, {
    ('side_files', 'bytes'): 'F1: side_files mixes bytes and str',
    ('wait_quiet', 'bytes'): 'F1: wait_quiet forwards bytes to side_files',
    ('guard', 'bytes'): 'F1: guard forwards bytes to side_files',
    ('snapshot', 'bytes'): 'F1: snapshot reaches side_files with a bytes path',
    **{('snapshot', case): 'F2: snapshot leaks TypeError from abspath'
       for case in NUMBER | {'none', 'list'}},
    ('wait_quiet', 'negative'): 'F3: InUse formatting rejects an integer path',
    ('guard', 'negative'): 'F3: InUse formatting rejects an integer path',
    ('guard', 'none'): 'F3: guard forwards malformed paths into stat',
    ('guard', 'list'): 'F3: guard forwards malformed paths into stat',
    ('guard', 'nan'): 'F3: guard forwards malformed paths into stat',
    ('wait_quiet', 'none'): 'F3: wait_quiet forwards malformed paths into stat',
    ('wait_quiet', 'list'): 'F3: wait_quiet forwards malformed paths into stat',
    ('wait_quiet', 'nan'): 'F3: wait_quiet forwards malformed paths into stat',
}))
def test_path_inputs(bounded, source, operation, case):
    value = VALUES[case]
    if case == 'bytes':
        value = os.fsencode(source)
    # An fd accepted by os.stat must never refer to a real project file.
    if case == 'negative':
        value = -1
    func = getattr(stable, operation)
    allowed = {
        'fingerprint': (OSError, TypeError, OverflowError),
        'path_stamp': (OSError, TypeError, OverflowError),
        'side_files': (TypeError,),
        'wait_quiet': (stable.InUse, OverflowError),
        'cfb_check': (stable.Damaged, OSError, TypeError, OverflowError),
        'guard': (stable.InUse, stable.Damaged, stable.FileChanged, OverflowError),
        'snapshot': (stable.InUse, stable.Damaged, OSError),
        '_free': (OSError, TypeError, OverflowError),
    }[operation]
    if operation == 'side_files' and case == 'bytes':
        allowed = ()
    if operation in ('guard', 'snapshot'):
        bounded(lambda: enter(func(value)), allowed=allowed)
    else:
        bounded(func, value, allowed=allowed)


@pytest.mark.parametrize('case', VALUES)
def test_environment_inputs(bounded, monkeypatch, case):
    value = VALUES[case]
    # Test production-compatible environment values through a local mapping so
    # bytes and wrong types can also reach the no-argument accessors.
    monkeypatch.setattr(stable, 'os', type('Environment', (), {
        'environ': {} if value is None else {
            stable.ENV_QUIET: value, stable.ENV_OFF: value,
        },
    }))
    assert bounded(stable.enabled) is (value != '1')
    try:
        expected = float(stable.DEFAULT_QUIET if value is None else value)
    except ValueError:
        expected = stable.DEFAULT_QUIET
    except TypeError:
        # Real os.environ cannot contain lists. float rejects this test double.
        with pytest.raises(TypeError, match='float'):
            bounded(stable.quiet_default)
        return
    actual = bounded(stable.quiet_default)
    assert math.isnan(actual) if math.isnan(expected) else actual == expected


@pytest.mark.parametrize('case', [case for case in VALUES if case not in {'negative', 'nan'}])
def test_offset_inputs(bounded, case):
    value = VALUES[case]
    # _offsets is an integer arithmetic helper. Its initial comparison raises
    # TypeError directly on unlike types.
    if case not in NUMBER:
        with pytest.raises(TypeError):
            bounded(stable._offsets, value)
        return
    spans = bounded(stable._offsets, value)
    assert spans and len(spans) <= stable.NSAMPLES + 2
    assert all(isinstance(n, int) for span in spans for n in span)


@known_bug('F4: offset helper emits invalid spans')
@pytest.mark.parametrize('case', ['negative', 'nan'])
def test_offsets_reject_invalid_size(bounded, case):
    assert bounded(stable._offsets, VALUES[case], allowed=(ValueError,)) is None


NUMERIC_OPERATIONS = ('sample_hash', '_zero_blocks', 'within', 'now',
                      'retries', 'quiet', 'max_age')
NUMERIC_BUGS = {
    (operation, case): reason
    for operation, reason, cases in [
        ('sample_hash', 'F4: invalid sample size reaches pread or arithmetic',
         set(VALUES) - {'negative'}),
        ('_zero_blocks', 'F4: invalid size reaches offset arithmetic or pread',
         {'none', 'list', 'nan', 'huge'} | TEXT),
        ('within', 'F5: side_files leaks comparison TypeError',
         set(VALUES) - NUMBER),
        ('now', 'F5: side_files leaks subtraction TypeError',
         {'list'} | TEXT),
        ('retries', 'F6: invalid retry count reaches range',
         {'none', 'list', 'nan'} | TEXT),
        ('quiet', 'F6: invalid quiet period reaches age comparison',
         {'text', 'bytes', 'long', 'unicode'}),
        ('max_age', 'F7: stale sweep leaks comparison TypeError',
         set(VALUES) - NUMBER),
    ]
    for case in cases
}


@pytest.mark.parametrize('operation,case', matrix(NUMERIC_OPERATIONS, NUMERIC_BUGS))
def test_numeric_inputs(bounded, source, tmp_path, operation, case):
    value = VALUES[case]
    if operation in ('sample_hash', '_zero_blocks'):
        with source.open('rb') as stream:
            args = (stream.fileno(), value)
            if operation == '_zero_blocks':
                args = (source, *args)
            bounded(getattr(stable, operation), *args,
                    allowed=(OSError, stable.Damaged))
    elif operation in ('within', 'now'):
        neighbor = source.with_suffix('.rvt.lock')
        neighbor.touch()
        os.utime(neighbor, (900, 900))
        kwargs = {'now': 1000, operation: value}
        bounded(stable.side_files, source, **kwargs)
    elif operation in ('retries', 'quiet'):
        kwargs = {'quiet': 0, operation: value}
        bounded(stable.wait_quiet, source, allowed=(stable.InUse,), **kwargs)
    else:
        directory = tmp_path / 'rvtsnap-synthetic'
        directory.mkdir()
        os.utime(directory, (900, 900))
        bounded(stable.sweep_stale_snapshots, tmp_path, max_age=value)


@pytest.mark.parametrize('case', VALUES)
def test_sweep_base_inputs(bounded, case):
    value = VALUES[case]
    # listdir(None) and falsey bases are handled by the default base. Invalid
    # listdir arguments fail at the filesystem input boundary.
    bounded(stable.sweep_stale_snapshots, value, allowed=(TypeError, OverflowError))


@pytest.mark.parametrize('case', [case for case in VALUES if case != 'bytes'])
def test_run_arguments(bounded, case):
    value = VALUES[case]
    # list(argv) rejects scalar values directly. Text sequences retain their
    # current character-by-character dispatch.
    bounded(stable.run, value, lambda args, say: 0, allowed=(TypeError,))


@pytest.mark.parametrize('value', [
    pytest.param(value, id=case, marks=known_bug('F8: malformed argv item reaches option parser'))
    for case, value in VALUES.items() if case not in TEXT - {'bytes'}
])
def test_run_malformed_item(bounded, value):
    called = []
    assert bounded(stable.run, [value], lambda *args: called.append(args)) == 2
    assert called == []


@known_bug('F8: bytes argv becomes integers in the option parser')
def test_run_bytes_sequence(bounded):
    bounded(stable.run, VALUES['bytes'], lambda *args: 0)


@known_bug('F5: NaN suppresses detection of a fresh side file')
@pytest.mark.parametrize('argument', ['now', 'within'])
def test_nan_side_window_rejects_or_finds_marker(bounded, source, argument):
    neighbor = source.with_suffix('.rvt.lock')
    neighbor.touch()
    os.utime(neighbor, (990, 990))
    kwargs = {'now': 1000, 'within': 30}
    kwargs[argument] = float('nan')
    try:
        assert bounded(stable.side_files, source, **kwargs) == [neighbor.name]
    except ValueError:
        pass


@known_bug('F6: nonfinite quiet period accepts a recently modified file')
def test_nan_quiet_does_not_bypass_validation(bounded, source):
    os.utime(source, (999, 999))
    assert bounded(stable.wait_quiet, source, quiet=float('nan'), retries=0,
                   allowed=(stable.InUse, ValueError)) is None


@known_bug('F7: stale sweep mixes str prefixes with bytes directory entries')
def test_sweep_bytes_base_with_entries(bounded, tmp_path):
    (tmp_path / 'rvtsnap-synthetic').mkdir()
    bounded(stable.sweep_stale_snapshots, os.fsencode(tmp_path), max_age=-1)
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize('case', VALUES)
def test_diff_inputs(bounded, case):
    fingerprint = stable.Fingerprint((751, 900, 1, 2, 'synthetic'))
    value = VALUES[case]
    if case in NUMBER | {'none'}:
        with pytest.raises(TypeError):
            bounded(fingerprint.diff, value)
    else:
        assert isinstance(bounded(fingerprint.diff, value), list)


@known_bug('F9: truncated fingerprint silently compares equal')
def test_diff_rejects_incomplete_fingerprint(bounded):
    fingerprint = stable.Fingerprint((751, 900, 1, 2, 'synthetic'))
    try:
        assert bounded(fingerprint.diff, fingerprint[:2])
    except ValueError:
        pass


@pytest.mark.parametrize('operation,case', matrix(('attempts', 'chunk', 'log'), {
    **{('attempts', case): 'F10: snapshot passes invalid attempts to range'
       for case in set(VALUES) - {'huge', 'negative'}},
    **{('chunk', case): 'F10: malformed chunk reaches file.read'
       for case in set(VALUES) - {'none', 'negative'}},
    **{('log', case): 'F10: malformed logger reaches a call site'
       for case in set(VALUES) - {'none', 'empty', 'list'}},
}))
def test_snapshot_inputs(bounded, source, tmp_path, operation, case):
    kwargs = {'attempts': 1, 'quiet': 0, 'tmpdir': tmp_path, operation: VALUES[case]}
    # The synthetic invalid source should raise Damaged after a complete copy.
    # A bounded retry count also permits InUse after an incomplete copy.
    allowed = (stable.Damaged, stable.InUse)
    if operation == 'chunk' and case == 'negative':
        # Buffered file reads reject sizes below -1 with ValueError.
        allowed += (ValueError,)
    try:
        result = bounded(lambda: enter(stable.snapshot(source, **kwargs)),
                         allowed=allowed)
    finally:
        if list(tmp_path.iterdir()) != [source]:
            raise OutOfScopeMutation('snapshot left temporary files behind')
    assert result is None


@pytest.fixture
def compound_source(tmp_path):
    # Seed the entire payload, then populate the fixed CFB structural fields.
    data = bytearray(random.Random(SEED + 2).randbytes(2048))
    data[:512] = bytes(512)
    data[:8] = bytes.fromhex('D0CF11E0A1B11AE1')
    struct.pack_into('<HHHHH', data, 24, 0x3E, 3, 0xFFFE, 9, 6)
    struct.pack_into('<II', data, 44, 1, 1)
    struct.pack_into('<IIIII', data, 56, 4096, 0xFFFFFFFE, 0, 0xFFFFFFFE, 0)
    struct.pack_into('<109I', data, 76, 0, *([0xFFFFFFFF] * 108))
    struct.pack_into('<128I', data, 512, 0xFFFFFFFD, 0xFFFFFFFE,
                     *([0xFFFFFFFF] * 126))
    data[1024:1536] = bytes(512)
    name = 'Root Entry\0'.encode('utf-16le')
    data[1024:1024 + len(name)] = name
    struct.pack_into('<HBBIII', data, 1088, len(name), 5, 1,
                     *([0xFFFFFFFF] * 3))
    struct.pack_into('<I', data, 1140, 0xFFFFFFFE)
    path = tmp_path / 'compound.rvt'
    path.write_bytes(data)
    os.utime(path, (900, 900))
    return path


@known_bug('F11: CFB header with no directory is accepted')
@pytest.mark.parametrize('operation', ['cfb_check', 'snapshot'])
def test_cfb_invalid_directory_marker(bounded, compound_source, operation):
    path = compound_source
    bounded(stable.cfb_check, path)
    with path.open('r+b') as stream:
        stream.seek(48)
        stream.write(struct.pack('<I', 0xFFFFFFFE))
    try:
        if operation == 'snapshot':
            bounded(lambda: enter(stable.snapshot(path, quiet=0)))
        else:
            bounded(stable.cfb_check, path)
    except stable.Damaged:
        return
    raise AssertionError('accepted a compound file without a directory start')


@pytest.mark.parametrize('full', [False, True])
def test_hash_modes_on_seeded_payload(bounded, source, monkeypatch, full):
    data = source.read_bytes()
    if full:
        monkeypatch.setenv(stable.ENV_FULL, '1')
    expected = data if full else struct.pack('<QQ', 0, len(data)) + data
    with source.open('rb') as stream:
        assert bounded(stable.sample_hash, stream.fileno(), len(data)) == (
            hashlib.blake2b(expected, digest_size=16).hexdigest()
        )


@pytest.mark.parametrize('operation', ['fingerprint', 'cfb_check', 'sample_hash'])
@pytest.mark.parametrize('case', VALUES)
def test_descriptor_inputs(bounded, source, operation, case):
    func = getattr(stable, operation)
    # No fuzzed integer can select a real open descriptor.
    fd = VALUES[case]
    args = (fd, source.stat().st_size) if operation == 'sample_hash' else (source, fd)
    allowed = (OSError, OverflowError, TypeError)
    if operation == 'cfb_check':
        allowed += (stable.Damaged,)
    bounded(func, *args, allowed=allowed)


@pytest.mark.parametrize('case', ['negative', 'nan'])
@known_bug('F4: full hash reports the empty digest for an invalid size')
def test_full_hash_rejects_invalid_size(bounded, source, monkeypatch, case):
    monkeypatch.setenv(stable.ENV_FULL, '1')
    with source.open('rb') as stream:
        assert bounded(stable.sample_hash, stream.fileno(), VALUES[case],
                       allowed=(ValueError, OSError)) is None
