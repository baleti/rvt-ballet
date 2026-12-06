"""Seeded round-trip properties for the fastinfo compatibility API."""

from collections import Counter
from copy import deepcopy
import io
import random
import string
import struct
import sys
from types import SimpleNamespace
import zipfile

import pytest

from rvtballet import fastinfo, fastquery


CASES = 300
SEED = 222
TEXT_SIZES = (0, 1, 2, 63, 64, 65, 511, 512, 513, 4095, 4096, 4097)
LETTERS = string.ascii_letters


class Streams:
    def __init__(self, **streams):
        self.streams = streams

    def openstream(self, name):
        return io.BytesIO(self.streams[name])


def word(rng, size, alphabet=LETTERS):
    return ''.join(rng.choices(alphabet, k=size))


def size_for(rng, case, boundaries, stop):
    if case < len(boundaries):
        return boundaries[case]
    return rng.randrange(stop)


def basic_stream(items, separator='\n', pad=''):
    raw = separator.join(f'{pad}{key}{pad}:{pad}{value}{pad}' for key, value in items)
    return Streams(BasicFileInfo=raw.encode('utf-16le'))


def test_basic_info_parse_format():
    rng = random.Random(SEED)
    for case in range(CASES):
        count = size_for(rng, case, (0, 1, 2, 30, 31), 16)
        size = size_for(rng, case, TEXT_SIZES, 96)
        expected = [
            (f'{word(rng, 6)}{index}', word(rng, size, LETTERS + ': &\u03bb'))
            for index in range(count)
        ]
        expected = [(key, value.strip()) for key, value in expected]
        separator = rng.choice(('\r', '\n', '\r\n', '\r\n\n'))
        first = fastinfo.basic_info(basic_stream(expected, separator, ' \t'))
        assert list(first.items()) == expected, case
        canonical = basic_stream(first.items())
        second = fastinfo.basic_info(canonical)
        assert list(second.items()) == expected, case
        assert basic_stream(second.items()).streams == canonical.streams, case


PROJECT_TAGS = (
    'title', 'BuildingName', 'OrganizationName', 'OrganizationDescription',
    'Author', 'ProjectNumber', 'ProjectName', 'ProjectIssueDate',
    'ProjectStatus', 'ClientName', 'Address',
)


def project_stream(items, rng=None):
    parts = []
    for key, value in items:
        tag = key.swapcase() if rng and rng.randrange(2) else key
        body = f' \t{value}\r\n' if rng else value
        parts.append(f'<{tag}>{body}</{tag}>')
    xml = ('<info>' + ''.join(parts) + '</info>').encode('utf-8')
    buffer = io.BytesIO()
    compression = zipfile.ZIP_DEFLATED if rng and rng.randrange(2) else zipfile.ZIP_STORED
    with zipfile.ZipFile(buffer, 'w') as archive:
        archive.writestr(zipfile.ZipInfo('info.xml'), xml, compress_type=compression)
    return Streams(ProjectInformation=buffer.getvalue())


def test_project_info_parse_format():
    rng = random.Random(SEED + 1)
    names = ('ProjectInformation',)
    for case in range(CASES):
        size = size_for(rng, case, TEXT_SIZES, 96)
        count = size_for(rng, case, (0, 1, len(PROJECT_TAGS)), len(PROJECT_TAGS) + 1)
        items = [(tag, word(rng, size, LETTERS + ' \u03bb').strip())
                 for tag in rng.sample(PROJECT_TAGS, count)]
        expected = {key: value for key, value in items if value}
        first = fastinfo.project_information(project_stream(items, rng), names)
        assert first == expected, case
        second = fastinfo.project_information(project_stream(sorted(first.items())), names)
        assert second == first, case


def test_signed_id_encode_decode_and_plausibility():
    rng = random.Random(SEED + 2)
    for width in (1, 2, 4, 8):
        sign = 1 << (8 * width - 1)
        edges = [-sign, -sign + 1, -1, 0, 1, sign - 2, sign - 1]
        if width == 8:
            edges += [-(2**31) - 1, -(2**31), -(2**31) + 1, 2**31 - 2, 2**31 - 1, 2**31]
        for case in range(CASES):
            signed = edges[case] if case < len(edges) else rng.randrange(-sign, sign)
            packed = signed.to_bytes(width, 'little', signed=True)
            unsigned = int.from_bytes(packed, 'little')
            decoded = fastinfo._sc(unsigned, width)
            assert decoded == signed, (width, case)
            assert decoded.to_bytes(width, 'little', signed=True) == packed, (width, case)
            assert fastinfo._sc(decoded, width) == decoded, (width, case)
            assert fastinfo._plausible(unsigned, width) == fastinfo._plausible(decoded, width)
            assert fastinfo._plausible(decoded, width) == (-(2**31) <= signed < 2**31)


def test_save_history_roundtrip_and_read_order(monkeypatch):
    # Run the actual record readers against uncompressed in-memory table bytes.
    monkeypatch.setitem(sys.modules, 'rvtfmt',
                        SimpleNamespace(inflate_stream=lambda data: (b'', data, b'')))
    rng = random.Random(SEED + 3)
    for case in range(CASES):
        pool_size = size_for(rng, case, (1, 29, 30, 31, 32), 35) or 1
        pool = [f'{word(rng, 3 + rng.randrange(8))}{index}' for index in range(pool_size)]
        count = size_for(rng, case, (0, 29, 30, 31, 32, 255, 256), 96)
        users = pool[:count] + rng.choices(pool, k=max(0, count - pool_size))
        rng.shuffle(users)
        records = [(user, rng.randrange(1_000_000_001, 2_200_000_000)) for user in users]
        raw = b''.join(
            user.encode('utf-16le') + struct.pack('<IIIII', 0, index, index + 1, 0, time)
            for index, (user, time) in enumerate(records)
        )
        source = Streams(**{'Global/DocumentIncrementTable': raw})
        frequencies = Counter(users)
        expected_editors = sorted(frequencies, key=frequencies.get, reverse=True)[:30]
        before = fastinfo.saves(source), fastinfo.editors(source)
        editors = fastinfo.editors(source)
        saves = fastinfo.saves(source)
        assert before == (saves, editors) == (records, expected_editors), case


@pytest.mark.parametrize('cls', [*fastinfo._KEEP, 'DBView', 'DBViewSchedule', 'Unknown'])
def test_reduce_is_idempotent(cls):
    rng = random.Random(SEED + 4)
    retained = fastinfo._KEEP_VIEW if cls.startswith('DBView') else fastinfo._KEEP.get(cls, ())
    for case in range(CASES):
        fields = {key: rng.randrange(2**64) for key in retained if rng.randrange(2)}
        expected = fields.copy()
        fields['unused'] = rng.randrange(2**64)
        if cls == 'Level' and case % 3:
            origin = tuple(rng.uniform(-1000, 1000) for _ in range(3))
            surface = {'m_origin': origin, 'unused': rng.randrange(2**64)}
            fields['m_pSurface'] = {'obj': surface} if case % 2 else surface
            expected['m_pSurface'] = {'m_origin': list(origin)}
        record = {'id': rng.randrange(2**64), 'fields': fields}
        original = deepcopy(record)
        once = fastinfo._reduce(cls, record)
        twice = fastinfo._reduce(cls, once)
        assert once == twice == {'id': record['id'], 'fields': expected}, case
        assert record == original, case


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='CategoryElem loses hoisted fields on a second reduction')
@pytest.mark.parametrize('wrapped', [False, True])
def test_reduce_category_with_parent_is_idempotent(wrapped):
    rng = random.Random(SEED + 5)
    mismatches = []
    for case in range(CASES):
        category = {'m_name': word(rng, rng.randrange(1, 65)),
                    'm_parentCategoryId': rng.randrange(-(2**31), 0)}
        owner = rng.randrange(2**64)
        record = {'id': rng.randrange(2**64), 'fields': {
            'm_ownerId': owner,
            'm_pCategory': {'obj': category} if wrapped else category,
        }}
        once = fastinfo._reduce('CategoryElem', record)
        if once != {'id': record['id'], 'fields': {'m_ownerId': owner, **category}}:
            pytest.fail(f'first reduction lost category data in case {case}')
        twice = fastinfo._reduce('CategoryElem', once)
        if twice != once:
            mismatches.append((case, once, twice))
    assert not mismatches, (len(mismatches), mismatches[:1])


def test_scan_matches_delegated_scan(monkeypatch):
    rng = random.Random(SEED + 6)
    calls = []

    def scan(path, log=None, want_elements=False):
        calls.append((path, log, want_elements))
        return result

    monkeypatch.setattr(fastquery, 'scan', scan)
    for case in range(CASES):
        path = word(rng, 12)
        log = None if rng.randrange(2) else calls.append
        want_elements = bool(rng.randrange(2))
        result = {'levels': [rng.randrange(2**64)]}
        expected = fastquery.scan(path, log=log, want_elements=want_elements)
        assert fastinfo.scan(path, log=log, want_elements=want_elements) is expected, case
        assert calls[-2:] == [(path, log, want_elements)] * 2, case
