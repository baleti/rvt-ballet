"""Numeric boundary checks using bounded, deterministic synthetic I/O."""

import contextlib
import errno
import hashlib
import io
import random
import stat
import struct
import sys
from types import SimpleNamespace

import pytest

from rvtballet import stable


EXTREMES = (0, -1, 2**31 - 1, 2**31, 2**32 - 1, 2**32, 2**63)
FREE = 0xFFFFFFFF
END = 0xFFFFFFFE
RESERVED = 0xFFFFFFFA
HASH_CHUNK = 8 << 20
HEADROOM = 64 << 20
PATH = '/synthetic.bin'


def around(*centers):
    return sorted({center + delta for center in centers for delta in (-1, 0, 1)})


def numbers(*centers):
    return sorted(set(around(*centers)) | set(EXTREMES))


def seeded(size, seed=281):
    return random.Random(seed).randbytes(size)


def bug(reason):
    return pytest.mark.xfail(strict=True, reason=reason)


def uint_cases(bits, *centers):
    # Out-of-range integers have no corresponding on-disk representation.
    return [value for value in numbers(*centers) if 0 <= value < 2**bits]


@pytest.mark.parametrize('size', [n for n in numbers(196608, 65536 + 17 * 8000) if n >= 0])
def test_sample_schedule_and_hash_encoding(monkeypatch, size):
    if size <= 196608:
        spans = [(0, size)]
    else:
        quotient, _ = divmod(size - 65536, 17)
        jitter = (997, 1994, 2991, 3988, 889, 1886, 2883, 3880,
                  781, 1778, 2775, 3772, 673, 1670, 2667, 3664)
        spans = [(0, 65536), (size - 65536, 65536)]
        spans.extend((i * quotient + j, 4096) for i, j in enumerate(jitter, 1))
    reads = []

    def pread(fd, count, offset):
        reads.append((offset, count))
        return seeded(min(count, 23), offset)

    monkeypatch.delenv(stable.ENV_FULL, raising=False)
    monkeypatch.setattr(stable.os, 'pread', pread)
    expected = hashlib.blake2b(digest_size=16)
    for offset, count in spans:
        data = seeded(min(count, 23), offset)
        expected.update(offset.to_bytes(8, 'little'))
        expected.update(len(data).to_bytes(8, 'little'))
        expected.update(data)
    assert stable.sample_hash(7, size) == expected.hexdigest()
    assert reads == spans


@pytest.mark.parametrize('size', [n for n in numbers(HASH_CHUNK) if n >= 0])
@pytest.mark.parametrize('flag', ['0', '1', '2'])
def test_hash_chunk_requests_and_eof(monkeypatch, size, flag):
    data = seeded(19)
    reads = []

    def pread(fd, count, offset):
        reads.append((count, offset))
        assert len(reads) <= (3 if flag == '1' else 18)
        return data[:min(count, max(0, size - offset))] if offset == 0 else b''

    monkeypatch.setattr(stable.os, 'pread', pread)
    monkeypatch.setenv(stable.ENV_FULL, flag)
    digest = stable.sample_hash(7, size)
    if flag == '1':
        assert reads == ([(HASH_CHUNK, 0), (HASH_CHUNK, len(data))] if size else [])
        assert digest == hashlib.blake2b(data if size else b'', digest_size=16).hexdigest()
    else:
        assert reads[0] == (min(size, 65536) if size > 196608 else size, 0)


@pytest.mark.parametrize('size', [HASH_CHUNK - 1, HASH_CHUNK, HASH_CHUNK + 1])
def test_full_hash_chunk_transition(monkeypatch, size):
    data = seeded(size)
    offsets = []

    def pread(fd, count, offset):
        assert count == HASH_CHUNK
        offsets.append(offset)
        return data[offset:offset + count]

    monkeypatch.setenv(stable.ENV_FULL, '1')
    monkeypatch.setattr(stable.os, 'pread', pread)
    assert stable.sample_hash(7, size) == hashlib.blake2b(data, digest_size=16).hexdigest()
    assert offsets == ([0, HASH_CHUNK] if size > HASH_CHUNK else [0])


def cfb_header(shift=9, nfat=1, directory=1, difat=END, count=0, fats=(0,)):
    # Seed the payload, then encode the fixed CFB signature and metadata.
    header = bytearray(seeded(512))
    header[:8] = bytes.fromhex('D0CF11E0A1B11AE1')
    struct.pack_into('<HHHHH', header, 24, 0x3E, 3 if shift == 9 else 4,
                     0xFFFE, shift, 6)
    struct.pack_into('<IIIIIIIII', header, 40, int(shift == 12), nfat,
                     directory, 0, 4096, END, 0, difat, count)
    struct.pack_into('<109I', header, 76, *fats, *([FREE] * (109 - len(fats))))
    return bytes(header)


def sector(ss, entries=(), link=FREE):
    words = [FREE] * (ss // 4)
    words[-1] = link
    for index, value in entries:
        words[index] = value
    return struct.pack('<%dI' % len(words), *words)


def check_cfb(monkeypatch, size, regions, *, allow='1', reads=None):
    """Expose only supplied byte regions at their logical file offsets."""
    def pread(fd, count, offset):
        assert 0 <= count <= 65536 and offset >= 0
        if reads is not None:
            reads.append((offset, count))
        length = min(count, max(0, size - offset))
        for start, data in regions.items():
            if start <= offset < start + len(data):
                return data[offset - start:offset - start + length]
        return b''

    monkeypatch.setattr(stable.os, 'fstat', lambda fd: SimpleNamespace(st_size=size))
    monkeypatch.setattr(stable.os, 'pread', pread)
    monkeypatch.setenv('RVTBALLET_ALLOW_ZERO_BLOCKS', allow)
    return stable.cfb_check(PATH, 7)


@pytest.mark.parametrize('length', [0, 1, 7, 8, 9, 511, 512, 513])
def test_header_length_gate(monkeypatch, length):
    reason = 'zero length' if length == 0 else (
        'signature' if length < 512 else 'truncated: FAT sector')
    with pytest.raises(stable.Damaged, match=reason):
        check_cfb(monkeypatch, length, {0: cfb_header()[:length]})


@pytest.mark.parametrize('shift', uint_cases(16, 9, 12, 2**16 - 1))
def test_sector_shift_values(monkeypatch, shift):
    if shift in (9, 12):
        ss = 2**shift
        assert check_cfb(monkeypatch, 3 * ss, {
            0: cfb_header(shift), ss: sector(ss, [(0, 0xFFFFFFFD), (1, END)]),
        }) is None
    else:
        with pytest.raises(stable.Damaged, match='bad sector size'):
            check_cfb(monkeypatch, 512, {0: cfb_header(shift)})


@pytest.mark.parametrize('shift', [9, 12])
@pytest.mark.parametrize('delta', [-1, 0, 1])
@pytest.mark.parametrize('part', ['FAT', 'DIFAT', 'last used sector'])
def test_sector_end_thresholds(monkeypatch, shift, delta, part):
    ss = 2**shift
    fat = sector(ss, [(0, 0xFFFFFFFD), (1, END)])
    if part == 'DIFAT':
        regions = {0: cfb_header(shift, difat=2, count=1, fats=()),
                   ss: fat, 3 * ss: sector(ss, [(0, 0)], END)}
        limit, reason = 4 * ss, 'truncated DIFAT'
    else:
        regions = {0: cfb_header(shift), ss: fat}
        if part == 'FAT':
            # Use an all-free FAT to distinguish a complete sector from a short read.
            regions[ss] = sector(ss)
            limit, reason = 2 * ss, 'truncated: FAT'
        else:
            limit, reason = 3 * ss, 'truncated: sector 1'
    size = limit + delta
    if delta < 0 or part == 'FAT':
        if part == 'FAT' and delta >= 0:
            reason = 'FAT marks no sector in use'
        with pytest.raises(stable.Damaged, match=reason):
            check_cfb(monkeypatch, size, regions)
    else:
        assert check_cfb(monkeypatch, size, regions) is None


@pytest.mark.parametrize('count', uint_cases(32, 1, 109, 2**31, 2**32 - 1))
def test_header_fat_count_capacity(monkeypatch, count):
    fats = tuple(range(109))
    fat = sector(512, [(0, 0xFFFFFFFD), (1, END)])
    # Distinct FAT IDs, with only the first FAT sector containing live entries.
    regions = {0: cfb_header(nfat=count, fats=fats), 512: fat}
    regions.update({offset: sector(512) for offset in range(1024, 110 * 512, 512)})
    if count == 0 or count > 109:
        reason = 'no sector in use' if count == 0 else 'FAT sector list incomplete'
        with pytest.raises(stable.Damaged, match=reason):
            check_cfb(monkeypatch, 110 * 512, regions)
    else:
        assert check_cfb(monkeypatch, 110 * 512, regions) is None


@pytest.mark.parametrize('location', ['header FAT ID', 'DIFAT start', 'DIFAT FAT ID'])
@pytest.mark.parametrize('value', uint_cases(32, RESERVED, FREE, 2**31, 2**32 - 1))
def test_sector_id_cutoff(monkeypatch, location, value):
    if location == 'header FAT ID':
        header = cfb_header(fats=(value,))
        regions = {0: header}
        reason = 'truncated: FAT'
    elif location == 'DIFAT start':
        regions = {0: cfb_header(difat=value, count=1, fats=())}
        reason = 'truncated DIFAT'
    else:
        regions = {0: cfb_header(difat=2, count=1, fats=()),
                   1536: sector(512, [(0, value)], END)}
        reason = 'truncated: FAT'
    if value >= RESERVED:
        reason = 'FAT sector list incomplete'
    reads = []
    with pytest.raises(stable.Damaged, match=reason):
        check_cfb(monkeypatch, 2048, regions, reads=reads)
    if value < RESERVED:
        assert reads[-1] == ((value + 1) * 512, 512)


@pytest.mark.parametrize('count', [
    pytest.param(1, marks=bug('DIFAT traversal accepts one sector past its declared count')),
    *[v for v in uint_cases(32, 2, 2**31, FREE) if v != 1],
])
def test_difat_declared_count(monkeypatch, count):
    regions = {0: cfb_header(difat=2, count=count, fats=()),
               512: sector(512, [(0, 0xFFFFFFFD), (1, END)]),
               1536: sector(512, link=3),
               2048: sector(512, [(0, 0)], END)}
    if count < 2:
        with pytest.raises(stable.Damaged, match='DIFAT|FAT'):
            check_cfb(monkeypatch, 2560, regions)
    else:
        # This check can locate the FAT as soon as it has the required IDs.
        assert check_cfb(monkeypatch, 2560, regions) is None


@pytest.mark.parametrize('shift', [9, 12])
@pytest.mark.parametrize('factor,delta,reason', [
    (1, -1, ''), (1, 0, ''), (1, 1, 'marked free'),
    (2, -1, 'marked free'), (2, 0, 'outside the FAT'),
    (2, 1, 'outside the FAT'),
])
def test_directory_slot_and_fat_quotient(monkeypatch, shift, factor, delta, reason):
    ss = 2**shift
    slots = ss // 4
    fat0 = sector(ss, [(0, 0xFFFFFFFD), (slots - 1, END)])
    fat1 = sector(ss, [(0, END), (2, END)])
    directory = factor * slots + delta
    regions = {0: cfb_header(shift, nfat=2, directory=directory, fats=(0, 1)),
               ss: fat0, 2 * ss: fat1}
    if reason:
        with pytest.raises(stable.Damaged, match=reason):
            check_cfb(monkeypatch, (slots + 4) * ss, regions)
    else:
        assert check_cfb(monkeypatch, (slots + 4) * ss, regions) is None


@pytest.mark.parametrize('directory', [
    *[pytest.param(v, marks=bug('reserved directory start silently bypasses validation'))
      for v in (RESERVED, RESERVED + 1, END, FREE)],
    RESERVED - 1, 2**31 - 1, 2**31,
])
def test_directory_start_reserved_or_outside_fat(monkeypatch, directory):
    regions = {0: cfb_header(directory=directory),
               512: sector(512, [(0, 0xFFFFFFFD), (1, END)])}
    with pytest.raises(stable.Damaged):
        check_cfb(monkeypatch, 1536, regions)


@pytest.mark.parametrize('value', [
    *[pytest.param(v, marks=bug('FAT next-sector pointer beyond EOF is accepted'))
      for v in (2, 3, 2**31 - 1, 2**31, RESERVED - 1)],
    END,
])
def test_directory_fat_link_boundary(monkeypatch, value):
    regions = {0: cfb_header(), 512: sector(512, [(0, 0xFFFFFFFD), (1, value)])}
    if value == END:
        assert check_cfb(monkeypatch, 1536, regions) is None
    else:
        with pytest.raises(stable.Damaged):
            check_cfb(monkeypatch, 1536, regions)


@pytest.mark.parametrize('length', around(4))
def test_directory_entry_short_read(monkeypatch, length):
    header = cfb_header()
    fat = sector(512, [(0, 0xFFFFFFFD), (1, END)])

    def pread(fd, count, offset):
        if offset == 0:
            return header
        if offset == 512:
            return fat
        assert (offset, count) == (516, 4)
        return fat[4:4 + min(count, length)]

    monkeypatch.setattr(stable.os, 'fstat', lambda fd: SimpleNamespace(st_size=1536))
    monkeypatch.setattr(stable.os, 'pread', pread)
    if length < 4:
        with pytest.raises(stable.Damaged, match='marked free'):
            stable.cfb_check(PATH, 7)
    else:
        assert stable.cfb_check(PATH, 7) is None


@pytest.mark.parametrize('length', around(4096))
@pytest.mark.parametrize('zero_count', around(2))
def test_zero_spread_threshold(monkeypatch, length, zero_count):
    offsets = [(0, 65536), (150000, 65536), (70000, length),
               (80000, length), (90000, length)]
    zero_offsets = {off for off, _ in offsets[2:2 + zero_count]}
    monkeypatch.setattr(stable, '_offsets', lambda size: offsets)
    monkeypatch.setattr(stable.os, 'pread', lambda fd, count, offset:
                        bytes(length) if offset in zero_offsets else seeded(count))
    if length >= 4096 and zero_count >= 2:
        with pytest.raises(stable.Damaged, match='several sampled regions'):
            stable._zero_blocks(PATH, 7, 220000)
    else:
        stable._zero_blocks(PATH, 7, 220000)


@pytest.mark.parametrize('size', [n for n in numbers(65536) if n >= 0])
@pytest.mark.parametrize('span_count', around(3))
def test_zero_scan_minimum_spans_and_tail_gate(monkeypatch, size, span_count):
    spans = [(0, 16), (20, 16), (40, 16), (60, 16)][:span_count]
    reads = []

    def pread(fd, count, offset):
        reads.append((offset, count))
        return bytes(count) if offset == size - 4096 and count == 4096 else seeded(count)

    monkeypatch.setattr(stable, '_offsets', lambda size: spans)
    monkeypatch.setattr(stable.os, 'pread', pread)
    if span_count >= 3 and size > 65536:
        with pytest.raises(stable.Damaged, match='last 4 KB'):
            stable._zero_blocks(PATH, 7, size)
        assert reads == [spans[1], (size - 4096, 4096)]
    else:
        stable._zero_blocks(PATH, 7, size)
        assert reads == (spans[1:] if span_count >= 3 else [])


@pytest.mark.parametrize('flag', ['0', '1', '2'])
@pytest.mark.parametrize('tail', around(65536))
def test_zero_tail_message_and_override(monkeypatch, flag, tail):
    size = 196609
    regions = {0: cfb_header(), 512: sector(512, [(0, 0xFFFFFFFD), (1, END)]),
               size - 65536: bytes(tail)}
    if flag == '1':
        assert check_cfb(monkeypatch, size, regions, allow=flag) is None
    else:
        with pytest.raises(stable.Damaged, match='last 64 KB'):
            check_cfb(monkeypatch, size, regions, allow=flag)


@pytest.mark.parametrize('digits', [0, 1, 3, 4, 5])
def test_side_backup_digit_slice(monkeypatch, digits):
    name = 'synthetic.' + '7' * digits + '.other'
    monkeypatch.setattr(stable.os, 'listdir', lambda path: [name])
    monkeypatch.setattr(stable.os, 'stat', lambda path: SimpleNamespace(st_mtime=0))
    # NOTE: The scan checks the first four digits and allows a fifth digit.
    assert stable.side_files(PATH, now=0) == ([name] if digits >= 4 else [])


@pytest.mark.parametrize('age', numbers(-60, 30))
def test_side_age_with_custom_window(monkeypatch, age):
    name = 'synthetic.bin.lock'
    monkeypatch.setattr(stable.os, 'listdir', lambda path: [name])
    monkeypatch.setattr(stable.os, 'stat', lambda path: SimpleNamespace(st_mtime=0))
    assert stable.side_files(PATH, now=age, within=age) == ([name] if age >= -60 else [])
    assert stable.side_files(PATH, now=age, within=age - 1) == []


@pytest.mark.parametrize('value', numbers(5))
def test_quiet_numeric_config_and_argument(monkeypatch, value):
    monkeypatch.setenv(stable.ENV_QUIET, str(value))
    monkeypatch.setattr(stable, '_ACTIVE', [])
    monkeypatch.delenv(stable.ENV_OFF, raising=False)
    monkeypatch.setattr(stable.os.path, 'isfile', lambda path: path == '/synthetic.rvt')
    seen = []

    @contextlib.contextmanager
    def guard(path, quiet):
        seen.append(quiet)
        yield

    monkeypatch.setattr(stable, 'guard', guard)
    assert stable.quiet_default() == float(value)
    for options in (['--quiet-secs', str(value)], [f'--quiet-secs={value}']):
        assert stable.run([*options, '/synthetic.rvt'], lambda args, say: len(args)) == 1
    assert seen == [float(value)] * 2


@pytest.mark.parametrize('age', numbers(-300, 5))
def test_wait_age_and_skew(monkeypatch, age):
    stamp = (18, 10**9, 11, 12)
    monkeypatch.setattr(stable, 'path_stamp', lambda path: stamp)
    monkeypatch.setattr(stable, 'side_files', lambda *args, **kwargs: [])
    sleeps = []

    def wait():
        return stable.wait_quiet(PATH, quiet=5, retries=0, sleep=sleeps.append,
                                 clock=lambda: age + 1)

    if -300 <= age < 5:
        with pytest.raises(stable.InUse, match='modified'):
            wait()
        assert sleeps == []
    else:
        assert wait() == stamp
        assert sleeps == ([0.2] if age < -300 else [])


@pytest.mark.parametrize('settle', numbers(0.2))
@pytest.mark.parametrize('changed_index', [0, 1, 2, 3])
def test_wait_settle_fields(monkeypatch, settle, changed_index):
    before = (12, 10**9, 15, 16)
    after = list(before)
    after[changed_index] += 1
    stamps = iter([before, tuple(after)])
    monkeypatch.setattr(stable, 'path_stamp', lambda path: next(stamps))
    sleeps = []
    options = dict(quiet=0, retries=0, settle=settle, sleep=sleeps.append, clock=lambda: 0)
    if changed_index < 2:
        with pytest.raises(stable.InUse, match='still changing'):
            stable.wait_quiet(PATH, **options)
    else:
        # NOTE: The settle check compares the size and mtime fields.
        assert stable.wait_quiet(PATH, **options) == tuple(after)
    assert sleeps == ([settle] if settle else [])


@pytest.mark.parametrize('quiet', numbers(0, 30))
@pytest.mark.parametrize('name_count', around(3))
def test_wait_side_window_and_diagnostic_limit(monkeypatch, quiet, name_count):
    stamp = (12, 0, 15, 16)
    calls = []
    names = [f'neighbor{i}' for i in range(name_count)]

    def neighbors(path, within, now):
        calls.append((within, now))
        return names

    monkeypatch.setattr(stable, 'path_stamp', lambda path: stamp)
    monkeypatch.setattr(stable, 'side_files', neighbors)
    options = dict(quiet=quiet, retries=0, settle=0, clock=lambda: quiet + 1)
    if quiet:
        with pytest.raises(stable.InUse) as caught:
            stable.wait_quiet(PATH, **options)
        assert caught.value.why == 'fresh side file(s): ' + ', '.join(names[:3])
        assert calls == [(max(quiet, 30), quiet + 1)] * 2
    else:
        assert stable.wait_quiet(PATH, **options) == stamp
        assert calls == []


@pytest.mark.parametrize('backoff', numbers(1, 15, 30))
def test_wait_backoff_cap(monkeypatch, backoff):
    monkeypatch.setattr(stable, 'path_stamp', lambda path: (12, 0, 15, 16))
    sleeps = []
    with pytest.raises(stable.InUse, match='modified'):
        stable.wait_quiet(PATH, quiet=5, retries=2, backoff=backoff,
                          sleep=sleeps.append, clock=lambda: 0)
    assert sleeps == [min(backoff, 30), min(2 * backoff, 30)]


@pytest.mark.parametrize('retries', numbers(6))
def test_wait_retry_range(monkeypatch, retries):
    if retries > 7:
        # Early success exercises integer range construction without a long retry loop.
        stamps = iter([(12, 0, 15, 16)] * 2)
        monkeypatch.setattr(stable, 'path_stamp', lambda path: next(stamps))
        assert stable.wait_quiet(PATH, quiet=0, retries=retries, settle=0)[0] == 12
        return
    calls = []

    def stamp(path):
        calls.append(path)
        return (12, 0, 15, 16)

    monkeypatch.setattr(stable, 'path_stamp', stamp)
    with pytest.raises(stable.InUse):
        stable.wait_quiet(PATH, quiet=5, retries=retries, sleep=lambda _: None, clock=lambda: 0)
    # NOTE: The initial probe is in addition to the retry budget.
    assert calls == [PATH] * (retries + 1)


@pytest.mark.parametrize('retries', [
    1023, 1024, pytest.param(1025, marks=bug('float backoff overflows before applying cap')),
])
def test_wait_exponential_backoff_overflow(monkeypatch, retries):
    monkeypatch.setattr(stable, 'path_stamp', lambda path: (12, 0, 15, 16))
    sleeps = []
    with pytest.raises(stable.InUse):
        stable.wait_quiet(PATH, quiet=5, retries=retries, sleep=sleeps.append, clock=lambda: 0)
    assert len(sleeps) == retries
    assert sleeps[-1] == 30


@pytest.mark.parametrize('age', numbers(6 * 3600))
def test_sweep_stale_age(monkeypatch, age):
    monkeypatch.setattr(stable.os, 'listdir', lambda path: ['rvtsnap-synthetic'])
    monkeypatch.setattr(stable.os, 'lstat', lambda path:
                        SimpleNamespace(st_mode=stat.S_IFDIR | 0o700, st_uid=7, st_mtime=0))
    monkeypatch.setattr(stable.os, 'getuid', lambda: 7)
    monkeypatch.setattr(stable.time, 'time', lambda: age)
    removed = []
    monkeypatch.setattr(stable.shutil, 'rmtree', lambda path, **kw: removed.append(path))
    stable.sweep_stale_snapshots('/scratch')
    assert removed == (['/scratch/rvtsnap-synthetic'] if age > 21600 else [])


@pytest.mark.parametrize('blocks', [v for v in numbers(1) if v >= 0])
@pytest.mark.parametrize('fragment_size', around(4096))
def test_free_space_product(monkeypatch, blocks, fragment_size):
    monkeypatch.setattr(stable.os, 'statvfs', lambda path:
                        SimpleNamespace(f_bavail=blocks, f_frsize=fragment_size))
    assert stable._free(PATH) == blocks * fragment_size


@pytest.fixture
def virtual_snapshot(monkeypatch):
    """Exercise snapshot control flow without creating a source or a copy on disk."""
    source = seeded(47)
    destination = io.BytesIO()
    copied = []
    removed = []
    sizes = []
    permissions = []

    @contextlib.contextmanager
    def open_stream(path, mode):
        if mode == 'rb':
            destination.seek(0)
            destination.truncate()
            copied.append(path)
            stream = io.BytesIO(source)

            class Reader:
                def read(self, count):
                    if count > sys.maxsize:
                        with io.BufferedReader(stream) as buffered:
                            return buffered.read(count)
                    return stream.read(count)

            yield Reader()
        else:
            assert mode == 'xb'
            yield destination

    def fingerprint(path):
        data = source if path == PATH else destination.getvalue()
        return stable.Fingerprint((len(data), 0, 0, 0, hashlib.sha256(data).hexdigest()))

    fake_os = SimpleNamespace(
        path=stable.os.path,
        stat=lambda path: SimpleNamespace(st_size=sizes[-1] if sizes else len(source)),
        chmod=lambda path, mode: permissions.append(mode),
    )
    monkeypatch.setattr(stable, 'os', fake_os)
    monkeypatch.setattr(stable, 'open', open_stream, raising=False)
    monkeypatch.setattr(stable, 'fingerprint', fingerprint)
    monkeypatch.setattr(stable, 'wait_quiet', lambda *args, **kwargs: None)
    monkeypatch.setattr(stable, 'cfb_check', lambda path: None)
    monkeypatch.setattr(stable, 'sweep_stale_snapshots', lambda path: None)
    monkeypatch.setattr(stable.tempfile, 'mkdtemp', lambda **kw: '/scratch/rvtsnap-test')
    monkeypatch.setattr(stable.shutil, 'rmtree', lambda path, **kw: removed.append(path))
    monkeypatch.setattr(stable, '_free', lambda path: 2**65)
    return SimpleNamespace(source=source, destination=destination, copied=copied,
                           removed=removed, sizes=sizes, permissions=permissions)


@pytest.mark.parametrize('size', [v for v in numbers(1 << 20) if v >= 0])
@pytest.mark.parametrize('delta', [-1, 0, 1])
def test_snapshot_space_threshold(monkeypatch, virtual_snapshot, size, delta):
    virtual_snapshot.sizes.append(size)
    monkeypatch.setattr(stable, '_free', lambda path: size + HEADROOM + delta)
    log = []
    snapshot = stable.snapshot(PATH, tmpdir='/scratch', log=log.append)
    if delta < 0:
        with pytest.raises(OSError) as caught:
            with snapshot:
                pytest.fail('accepted insufficient free space')
        assert caught.value.errno == errno.ENOSPC
        assert f'{size // (1 << 20)} MB' in str(caught.value)
        assert virtual_snapshot.copied == virtual_snapshot.removed == []
    else:
        # NOTE: Actual free-space requirement includes 64 MiB of headroom.
        with snapshot:
            assert virtual_snapshot.destination.getvalue() == virtual_snapshot.source
            assert virtual_snapshot.permissions == [0o700]
            assert log[0].startswith(f'snapshot 1: {size // (1 << 20)} MB')
        assert virtual_snapshot.removed == ['/scratch/rvtsnap-test']


@pytest.mark.parametrize('attempts', numbers(3))
def test_snapshot_attempt_budget(virtual_snapshot, attempts):
    snapshot = stable.snapshot(PATH, tmpdir='/scratch', attempts=attempts)
    if attempts <= 0:
        with pytest.raises(stable.InUse, match=f'every one of {attempts} snapshot attempts'):
            with snapshot:
                pytest.fail('accepted an exhausted attempt budget')
        assert virtual_snapshot.copied == virtual_snapshot.removed == []
    else:
        with snapshot:
            assert virtual_snapshot.copied == [PATH]
        assert virtual_snapshot.removed == ['/scratch/rvtsnap-test']


@pytest.mark.parametrize('chunk', [
    n if n <= sys.maxsize else pytest.param(
        n, marks=bug('snapshot read leaks an OverflowError for oversized chunks'))
    for n in numbers(1, HASH_CHUNK, sys.maxsize)
])
def test_snapshot_chunk_boundaries(virtual_snapshot, chunk):
    snapshot = stable.snapshot(PATH, tmpdir='/scratch', chunk=chunk)
    if chunk == 0:
        # The empty copy fails fingerprint comparison on each attempt.
        with pytest.raises(stable.InUse, match='every one of 3 snapshot attempts'):
            with snapshot:
                pytest.fail('accepted an empty copy')
        assert len(virtual_snapshot.removed) == 3
    elif chunk > sys.maxsize:
        with pytest.raises((ValueError, stable.InUse)):
            with snapshot:
                pytest.fail('accepted an unrepresentable read size')
    else:
        with snapshot:
            assert virtual_snapshot.destination.getvalue() == virtual_snapshot.source
        assert len(virtual_snapshot.removed) == 1


@pytest.mark.parametrize('size', around(196608))
def test_zero_scan_sampling_cutoff(monkeypatch, size):
    reads = []

    def pread(fd, length, offset):
        reads.append((length, offset))
        return bytes(length)

    monkeypatch.setattr(stable.os, 'pread', pread)
    if size <= 196608:
        # NOTE: Single-span files bypass this heuristic, even with a zero tail.
        assert stable._zero_blocks(PATH, 7, size) is None
        assert reads == []
    else:
        with pytest.raises(stable.Damaged, match='last 64 KB'):
            stable._zero_blocks(PATH, 7, size)
        assert reads == [(65536, size - 65536)]


@pytest.mark.parametrize('field', ['inode', 'device'])
@pytest.mark.parametrize('value', numbers(0))
def test_fingerprint_identity_zero_wildcard(field, value):
    data = [47, 10**9, 8, 9, seeded(16).hex()]
    before = stable.Fingerprint(data)
    data[before.FIELDS.index(field)] = value
    after = stable.Fingerprint(data)
    assert before.diff(after) == after.diff(before) == ([field] if value else [])


@pytest.mark.parametrize('ns', around(10**9))
def test_wait_nanoseconds_per_second(monkeypatch, ns):
    stamp = (47, ns, 8, 9)
    monkeypatch.setattr(stable, 'path_stamp', lambda path: stamp)
    monkeypatch.setattr(stable, 'side_files', lambda *a, **k: [])
    options = dict(quiet=5, retries=0, clock=lambda: 6,
                   sleep=lambda duration: pytest.fail(f'unexpected sleep {duration}'))
    if ns > 10**9:
        with pytest.raises(stable.InUse, match='modified'):
            stable.wait_quiet(PATH, **options)
    else:
        assert stable.wait_quiet(PATH, **options) == stamp


@pytest.mark.parametrize('attempts', around(3))
@pytest.mark.parametrize('difference', ['source stamp', 'copy size', 'copy digest'])
def test_snapshot_rejects_mismatched_fingerprints(monkeypatch, virtual_snapshot, attempts,
                                                  difference):
    def fingerprint(path):
        data = [47, 0, 8, 9, seeded(16).hex()]
        if path == PATH and difference == 'source stamp':
            data[1] = next(source_stamps)
        elif path != PATH and difference == 'copy size':
            data[0] -= 1
        elif path != PATH and difference == 'copy digest':
            data[4] = seeded(16, seed=282).hex()
        return stable.Fingerprint(data)

    source_stamps = iter(range(2 * attempts))
    monkeypatch.setattr(stable, 'fingerprint', fingerprint)
    log = []
    with pytest.raises(stable.InUse, match=f'every one of {attempts} snapshot attempts'):
        with stable.snapshot(PATH, tmpdir='/scratch', attempts=attempts, log=log.append):
            pytest.fail('yielded a copy with incompatible fingerprints')
    assert len(virtual_snapshot.copied) == len(virtual_snapshot.removed) == attempts
    assert [message.split(':')[0] for message in log] == [
        f'snapshot {attempt}' for attempt in range(1, attempts + 1)
    ]


@pytest.mark.parametrize('options,status,args', [
    (['--quiet-secs'], 0, ['--quiet-secs']),
    (['--quiet-secs', 'bad'], 2, None),
    (['--quiet-secs='], 2, None),
    (['--quiet-secs=3=4'], 2, None),
])
def test_run_quiet_operand_boundary(monkeypatch, capsys, options, status, args):
    monkeypatch.setattr(stable.os.path, 'isfile', lambda path: False)
    seen = []
    # NOTE: A bare final --quiet-secs is forwarded to the command callback.
    assert stable.run(options, lambda argv, say: seen.append(argv) or 0) == status
    assert seen == ([args] if args is not None else [])
    assert capsys.readouterr().err == (
        'rvt-ballet: --quiet-secs needs a number\n' if status == 2 else '')


@pytest.mark.parametrize('count', around(109))
def test_header_to_difat_spill(monkeypatch, count):
    ss = 512
    first_fat = sector(ss, [(0, 0xFFFFFFFD), (1, END)])
    free_fat = sector(ss)
    regions = {
        0: cfb_header(nfat=count, fats=tuple(range(109)), difat=110, count=1),
        ss: first_fat,
        **{(i + 1) * ss: free_fat for i in range(1, 110)},
        111 * ss: sector(ss, [(0, 109)], END),
    }
    reads = []
    assert check_cfb(monkeypatch, 112 * ss, regions, reads=reads) is None
    assert ((111 * ss, ss) in reads) is (count == 110)
    assert ((110 * ss, ss) in reads) is (count == 110)
