"""Numeric boundaries for the header helpers, using in-memory streams."""
import io
import random
import string
import struct
import sys
import types
import zipfile

import pytest

from rvtballet import rvtfile as rv


WIDE = (-1, 0, 2**31 - 1, 2**31, 2**32 - 1, 2**32, 2**63)
HISTORY = 'Global/DocumentIncrementTable'


def around(*centers):
    return sorted({center + delta for center in centers for delta in (-1, 0, 1)})


def letters(rng, length):
    return ''.join(rng.choice(string.ascii_letters) for _ in range(length))


class Streams:
    def __init__(self, streams):
        self.streams = streams

    def openstream(self, name):
        return io.BytesIO(self.streams[name])


@pytest.fixture
def history(monkeypatch):
    decoder = types.SimpleNamespace(inflate_stream=lambda raw: (None, raw, None))
    monkeypatch.setitem(sys.modules, 'rvtfmt', decoder)
    return lambda raw: Streams({HISTORY: raw})


def save_record(name, stamp, leading_zero=0, trailing_zero=0):
    rng = random.Random(283)
    ids = [rng.getrandbits(32) for _ in range(2)]
    return name.encode('utf-16le') + struct.pack(
        '<5I', leading_zero, *ids, trailing_zero, stamp
    )


@pytest.mark.parametrize('stamp', [999_999_999, 2_200_000_001, 2**31 - 1,
                                   2**31, 2**31 + 1, 2**32 - 2])
def test_save_timestamp_additional_edges(history, stamp):
    name = letters(random.Random(1), 5)
    expected = [(name, stamp)] if 10**9 < stamp < 2_200_000_000 else []
    assert rv.saves(history(save_record(name, stamp))) == expected


@pytest.mark.parametrize('stamp', [-1, 2**32, 2**63])
def test_save_timestamp_outside_unsigned_field(history, stamp):
    # An out-of-field integer needs more bytes or a signed representation.
    # Supply an extended field for wide values, and all ones for signed -1.
    name = letters(random.Random(2), 5)
    field = stamp.to_bytes(8, 'little', signed=True) if stamp == -1 else stamp.to_bytes(8, 'little')
    raw = save_record(name, 0)[:-4] + field
    assert rv.saves(history(raw)) == []


@pytest.mark.parametrize('remaining', [20, 21])
def test_save_at_exact_record_end_or_one_byte_past(history, remaining):
    rng = random.Random(3)
    name = letters(rng, 5)
    raw = save_record(name, 1_700_000_000) + rng.randbytes(remaining - 20)
    assert rv.saves(history(raw)) == [(name, 1_700_000_000)]


@pytest.mark.parametrize('character', around(0x20, 0x7e))
def test_save_ascii_character_range(history, character):
    rng = random.Random(4)
    suffix = letters(rng, 3)
    name = chr(character) + suffix
    expected = name if 0x20 <= character <= 0x7e else suffix
    assert rv.saves(history(save_record(name, 1_800_000_000))) == [(expected, 1_800_000_000)]


@pytest.mark.parametrize('name_length', [2, 3, 4])
def test_save_minimum_name_length(history, name_length):
    name = letters(random.Random(5), name_length)
    expected = [(name, 1_700_000_000)] if name_length >= 3 else []
    assert rv.saves(history(save_record(name, 1_700_000_000))) == expected


@pytest.mark.parametrize('count', [0, 29, 30, 31])
@pytest.mark.parametrize('run', [2, 3, 4])
def test_editor_limit_after_letter_run_filter(history, count, run):
    rng = random.Random(6)
    names = [letters(rng, run) + f'{i:02d}' for i in range(count)]
    digit_name = ''.join(rng.choices(string.digits, k=4))
    raw = '\0'.join([digit_name, digit_name, *names]).encode('utf-16le')
    assert rv.editors(history(raw)) == (names[:30] if run >= 3 else [])


@pytest.mark.xfail(strict=True, reason='saves accepts nonzero reserved words')
@pytest.mark.parametrize('word', [0, 3])
@pytest.mark.parametrize('value', [1, 2**31 - 1, 2**31, 2**32 - 1])
def test_save_rejects_either_nonzero_reserved_word(history, word, value):
    name = letters(random.Random(7), 5)
    raw = bytearray(save_record(name, 1_700_000_000))
    struct.pack_into('<I', raw, len(name) * 2 + word * 4, value)
    assert rv.saves(history(raw)) == []


@pytest.mark.parametrize('width', [1, 2, 3, 4, 5, 7, 8, 9])
def test_signed_width_new_neighbors(width):
    sign = 2**(8 * width - 1)
    encoded = [sign + 1, 2 * sign - 2]
    if width in (3, 5, 7, 9):
        encoded.extend(around(sign))
        encoded.extend(around(2 * sign - 1)[:-1])
    for value in sorted(set(encoded)):
        expected = int.from_bytes(value.to_bytes(width, 'little'), 'little', signed=True)
        assert rv._sc(value, width) == expected
        assert rv._plausible(value, width) is (-2**31 <= expected <= 2**31 - 1)


@pytest.mark.parametrize('value', sorted(set(WIDE + (2**31 + 1, 2**32 - 2, 2**63 - 1, 2**63 + 1))))
def test_wide_values_in_nine_byte_ids(value):
    assert rv._sc(value, 9) == value
    assert rv._plausible(value, 9) is (-2**31 <= value < 2**31)


@pytest.mark.parametrize('width', [-2, -1, 0])
def test_nonpositive_width_refused(width):
    # NOTE: invalid widths raise ValueError from the shift.
    for helper in (rv._sc, rv._plausible):
        with pytest.raises(ValueError, match='negative shift'):
            helper(0, width)


@pytest.mark.parametrize('value', [-(2**31) + 1, 2**31 + 1])
def test_signed32_verdict_inside_or_outside(value):
    assert rv._plausible(value, 8) is (value < 2**31)


@pytest.mark.xfail(strict=True, reason='one subtraction aliases an out-of-width ID to a plausible ID')
@pytest.mark.parametrize('value,width', [(257, 1), (2**32 + 1, 4)])
def test_out_of_width_id_is_not_plausible(value, width):
    assert rv._plausible(value, width) is False


@pytest.mark.parametrize('pages', sorted(set(WIDE + tuple(around(1, 256)))))
@pytest.mark.parametrize('page_size', [4095, 4096, 4097])
def test_rss_mib_floor(monkeypatch, pages, page_size):
    def open_statm(path):
        assert path == '/proc/self/statm'
        return io.StringIO(f'0 {pages} 0')

    monkeypatch.setattr(rv, 'open', open_statm, raising=False)
    monkeypatch.setattr(rv.os, 'sysconf', lambda key: {'SC_PAGE_SIZE': page_size}[key])
    assert rv._rss_mb() == pages * page_size // (1024 * 1024)


@pytest.mark.parametrize('fields', [0, 1, 2, 3])
def test_rss_second_field_or_missing(monkeypatch, fields):
    rng = random.Random(8)
    parts = [rng.randrange(257, 768) for _ in range(fields)]
    monkeypatch.setattr(rv, 'open', lambda _: io.StringIO(' '.join(map(str, parts))), raising=False)
    monkeypatch.setattr(rv.os, 'sysconf', lambda _: 2**20)
    assert rv._rss_mb() == (parts[1] if fields >= 2 else -1)


@pytest.mark.parametrize('environ_value', [None, *(str(n) for n in sorted(set(WIDE + (1, 2))))])
def test_memory_tuning_defaults_and_numeric_libc_arguments(monkeypatch, environ_value):
    calls = []
    libc = types.SimpleNamespace(mallopt=lambda *args: calls.append(args),
                                 malloc_trim=lambda *args: calls.append(args))
    monkeypatch.setitem(sys.modules, 'ctypes', types.SimpleNamespace(CDLL=lambda _: libc))
    if environ_value is None:
        monkeypatch.delenv('RVT_THREADS', raising=False)
    else:
        monkeypatch.setenv('RVT_THREADS', environ_value)
    rv._tune()
    rv._trim()
    assert rv.os.environ['RVT_THREADS'] == ('1' if environ_value is None else environ_value)
    assert calls == [(-8, 1), (0,)]


@pytest.mark.parametrize('offset', [-1, 0, 1, 2])
def test_basic_info_marker_offset_and_first_colon(offset):
    rng = random.Random(9)
    value = ':'.join(letters(rng, 3) for _ in range(3))
    if offset < 0:
        raw = ('Build: ' + value).encode('utf-16le')
        expected = {'Build': value}
    else:
        prefix = rng.randbytes(offset)
        raw = prefix + ('Worksharing: ' + value).encode('utf-16le')
        expected = {'Worksharing': value}
    assert rv.basic_info(Streams({'BasicFileInfo': raw})) == expected


@pytest.mark.parametrize('members', [0, 1, 2])
def test_project_zip_member_zero(members):
    rng = random.Random(10)
    titles = [letters(rng, 8) for _ in range(members)]
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, 'w') as archive:
        for i, title in enumerate(titles):
            archive.writestr(zipfile.ZipInfo(f'{i}.xml'), f'<title>{title}</title>')
    result = rv.project_information(
        Streams({'ProjectInformation': buffer.getvalue()}), ['ProjectInformation']
    )
    assert result == ({'title': titles[0]} if titles else {})


@pytest.fixture
def file_header(monkeypatch):
    def inspect(size, partitions, stamps=(), mtime=0):
        rng = random.Random(11)
        names = [letters(rng, 5) for _ in stamps]
        raw = b''.join(save_record(name, stamp) for name, stamp in zip(names, stamps))
        ole = Streams({'BasicFileInfo': b'', HISTORY: raw})
        ole.listdir = lambda streams: [['Partitions', str(i)] for i in range(partitions)]
        monkeypatch.setitem(sys.modules, 'olefile', types.SimpleNamespace(OleFileIO=lambda _: ole))
        monkeypatch.setitem(sys.modules, 'rvtfmt', types.SimpleNamespace(
            inflate_stream=lambda data: (None, data, None)
        ))
        monkeypatch.setattr(rv, '_paths', lambda: None)
        monkeypatch.setattr(rv.os.path, 'getsize', lambda _: size)
        monkeypatch.setattr(rv.os.path, 'getmtime', lambda _: mtime)
        return rv.file_info('synthetic'), names

    return inspect


@pytest.mark.parametrize('size', sorted(set(WIDE[1:] + tuple(around(2**31, 2**32, 2**63)))))
@pytest.mark.parametrize('count', [0, 1, 2])
def test_file_info_sizes_and_counts(file_header, size, count):
    stamps = (2**31, 2**31 - 1)[:count]
    result, names = file_header(size, count, stamps)
    assert result['file_size'] == size
    assert result['partitions'] == count
    if count:
        assert result['save_records'] == count
        assert result['last_saved_by'] == names[0]
        assert result['last_saved'] == '2038-01-19 03:14:08 UTC'
        assert result['first_saved'] == '2038-01-19'
    else:
        assert 'save_records' not in result


@pytest.mark.parametrize('mtime', [-1, 0, 1, 2**31 - 1, 2**31, 2**32 - 1, 2**32])
def test_file_info_formats_reported_mtime(file_header, mtime):
    try:
        expected = rv.time.strftime('%Y-%m-%d %H:%M:%S', rv.time.localtime(mtime))
    except (OverflowError, OSError):
        pytest.skip('platform localtime cannot represent this timestamp')
    result, _ = file_header(0, 0, mtime=mtime)
    assert result['mtime'] == expected


@pytest.mark.parametrize('value', sorted(set(WIDE + tuple(around(-(2**62))))))
def test_index_numeric_values_pass_through(monkeypatch, value):
    index = dict.fromkeys(('id', 'cat', 'cat_resolved', 'ownerview', 'family', 'tag'), [value])
    index['has_header'] = [True]
    monkeypatch.setitem(sys.modules, 'rvtballet.elemindex', types.SimpleNamespace(load=lambda _: index))
    assert rv.elements_from_index('synthetic') == {
        'id': [value], 'cat': [value], 'cat_resolved': [value], 'owner_view': [value],
        'family': [value], 'class_tag': [value], 'has_header': [True],
    }


@pytest.mark.xfail(strict=True, raises=(OverflowError, MemoryError),
                   reason='extreme width reaches the Python integer shift before validation')
@pytest.mark.parametrize('helper', [rv._sc, rv._plausible])
def test_unrepresentable_width_cleanly_refused(helper):
    # This shift count exceeds even an unsigned 64-bit integer.
    with pytest.raises(ValueError):
        helper(0, 2**63)
