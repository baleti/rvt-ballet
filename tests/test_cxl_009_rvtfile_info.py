"""In-memory header parsing and CLI formatting contracts."""
import importlib.util
import io
import json
from pathlib import Path
import random
import struct
import sys
import time
from types import SimpleNamespace
import zipfile

import pytest

import rvtballet
from rvtballet import fastinfo, rvtfile


TABLE = 'Global/DocumentIncrementTable'


class MemoryOle:
    def __init__(self, streams, extra_entries=()):
        self.streams = streams
        self.extra_entries = extra_entries
        self.opened = []

    def listdir(self, *, streams):
        assert streams is True
        return [name.split('/') for name in self.streams] + list(self.extra_entries)

    def openstream(self, name):
        self.opened.append(name)
        return io.BytesIO(self.streams[name])


@pytest.fixture
def rng():
    return random.Random(9009)


def token(rng):
    return ''.join(rng.choices('abcdefghijklmnopqrstuvwxyz', k=12))


def record(rng, name, timestamp):
    return name.encode('utf-16le') + struct.pack(
        '<IIIiI', 0, rng.randrange(1, 255), rng.randrange(1, 255), 0, timestamp
    )


@pytest.fixture
def decoder(monkeypatch, rng):
    prefix = bytes(rng.randrange(256) for _ in range(9))

    def inflate(raw):
        assert raw.startswith(prefix)
        return prefix, raw[len(prefix):], raw[:0]

    monkeypatch.setitem(sys.modules, 'rvtfmt', SimpleNamespace(inflate_stream=inflate))
    return prefix


def test_basic_info_duplicate_keys_keep_first_position(rng):
    old, new = token(rng), token(rng)
    header = ('\ufeffWorksharing: Enabled\r\nUsername: %s\nFormat: -2\r'
              'Username: %s\x00suffix' % (old, new))
    odd_byte = bytes([rng.randrange(256)])
    ole = MemoryOle({'BasicFileInfo': header.encode('utf-16le') + odd_byte})
    assert list(rvtfile.basic_info(ole).items()) == [
        ('Worksharing', 'Enabled'), ('Username', new + '\x00suffix'), ('Format', '-2'),
    ]


def project_zip(rng, *entries):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, 'w') as archive:
        for entry in entries:
            archive.writestr(zipfile.ZipInfo(token(rng) + '.xml'), entry.encode('ascii'))
    return buffer.getvalue()


def test_project_information_tag_order_and_empty_archive(rng):
    address, author, title = (token(rng) for _ in range(3))
    for payload, expected in [
        (project_zip(rng), []),
        (project_zip(rng, '<Address>%s</Address><Author> %s </Author><title>%s</title>'
                     % (address, author, title)),
         [('title', title), ('Author', author), ('Address', address)]),
    ]:
        ole = MemoryOle({'ProjectInformation': payload})
        assert list(rvtfile.project_information(ole, ['ProjectInformation']).items()) == expected


def test_empty_increment_table(decoder):
    ole = MemoryOle({TABLE: decoder})
    assert rvtfile.saves(ole) == []
    assert rvtfile.editors(ole) == []
    assert ole.opened == [TABLE, TABLE]


@pytest.mark.parametrize('helper', [
    pytest.param(rvtfile.saves, id='saves'),
    pytest.param(rvtfile.editors, id='editors'),
])
@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='ASCII-only name scan drops the leading non-ASCII character')
def test_history_preserves_utf16_username(rng, decoder, helper):
    name = '\u00e9' + token(rng)
    timestamp = 1700000000 + rng.randrange(60)
    ole = MemoryOle({TABLE: decoder + record(rng, name, timestamp)})
    expected = [(name, timestamp)] if helper is rvtfile.saves else [name]
    assert helper(ole) == expected


@pytest.mark.parametrize('cls,keep', [
    ('ProjectRevision', ['m_description', 'm_sequenceNumber', 'm_issued']),
    ('ViewSheetSet', ['m_name', 'm_orderedViewSheetList']),
    ('FamilySurrogate', ['m_categoryId', 'm_elemId']),
])
def test_reduce_admin_records(rng, cls, keep):
    fields = {
        'm_issued': False, 'm_sequenceNumber': -7, 'm_description': token(rng),
        'm_orderedViewSheetList': [30, 2, 14], 'm_name': token(rng),
        'm_elemId': 2**62, 'm_categoryId': -2000011, 'extra': token(rng),
    }
    result = rvtfile._reduce(cls, {'id': -3, 'fields': fields, 'extra': None})
    assert result == {'id': -3, 'fields': {key: fields[key] for key in keep}}
    assert list(result['fields']) == keep


@pytest.mark.parametrize('width', [3, 5, 8])
def test_signed_and_plausible_match_signed_byte_decoding(rng, width):
    for _ in range(32):
        raw = bytes(rng.randrange(256) for _ in range(width))
        signed = int.from_bytes(raw, 'little', signed=True)
        unsigned = int.from_bytes(raw, 'little')
        assert rvtfile._sc(unsigned, width) == signed
        assert rvtfile._sc(signed, width) == signed
        assert rvtfile._plausible(unsigned, width) is (-(2**31) <= signed < 2**31)


@pytest.fixture
def info_cli(monkeypatch):
    def install(name, module):
        monkeypatch.setitem(sys.modules, 'rvtballet.' + name, module)
        monkeypatch.setattr(rvtballet, name, module, raising=False)

    install('plat', SimpleNamespace())
    install('reader', SimpleNamespace())
    install('cli', SimpleNamespace(check_input=lambda path: None))
    install('fastquery', SimpleNamespace(SUMMARY=(), READY=()))
    monkeypatch.setenv('RVT_ALLREC_MB', '120')
    monkeypatch.setenv('RVT_NO_CAP', '1')
    monkeypatch.setenv('RVTBALLET_NO_STABLE', '1')
    monkeypatch.delenv('RVT_INFO_TRACE', raising=False)

    spec = importlib.util.spec_from_file_location(
        'rvtballet.infocli', Path(rvtfile.__file__).with_name('infocli.py')
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_file_info_cli_text_and_json(info_cli, monkeypatch, rng, decoder, capsys):
    early, late, title = 'Z' + token(rng), 'A' + token(rng), token(rng)
    header = '\ufeffWorksharing: Enabled\r\nFormat: 2026\nBuild: test\nUsername: %s' % early
    count = struct.pack('<I', 0xffffffff)
    old, new = 1700000000, 1700086400
    ole = MemoryOle({
        'BasicFileInfo': header.encode('utf-16le'),
        'ProjectInformation': project_zip(rng, '<title>%s</title>' % title),
        TABLE: decoder + count + record(rng, late, new) + record(rng, early, old)
        + record(rng, early, old),
    }, [['Partitions', '9'], ['Other', 'stream'], ['Partitions', '2']])
    monkeypatch.setitem(sys.modules, 'olefile', SimpleNamespace(OleFileIO=lambda path: ole))
    monkeypatch.setattr(rvtfile, '_paths', lambda: None)
    monkeypatch.setattr(rvtfile, 'os', SimpleNamespace(
        path=SimpleNamespace(getsize=lambda path: 10**15, getmtime=lambda path: 0)
    ))
    monkeypatch.setattr(rvtfile, 'time', SimpleNamespace(
        localtime=time.gmtime, gmtime=time.gmtime, strftime=time.strftime
    ))

    assert fastinfo.file_info is rvtfile.file_info
    output = []
    assert info_cli.main(['info', 'memory.rvt'], output.append) == 0
    assert output[:-1] == [
        'memory.rvt: 1000000000.0 MB, 2 partitions',
        '  Revit            2026 (build test)',
        '  Worksharing      Enabled',
        '  Username         ' + early,
        '  Last saved       2023-11-15 22:13:20 UTC by %s '
        '(3 save records in the increment table, first 2023-11-14)' % late,
        '  File modified    1970-01-01 00:00:00',
        '  %-16s %s' % ('title', title),
        '  Editors (increment table): %s, %s' % (early, late),
    ]
    assert output[-1].startswith('  rvt-ballet query --help')

    rendered = []
    for _ in range(2):
        assert info_cli.main(['info', 'memory.rvt', '--json'], rendered.append) == 0
    assert rendered[0] == rendered[1]
    assert json.loads(rendered[0]) == {
        'file_size': 10**15, 'partitions': 2, 'mtime': '1970-01-01 00:00:00',
        'info': {'Worksharing': 'Enabled', 'Format': '2026', 'Build': 'test',
                 'Username': early},
        'project': {'title': title}, 'editors': [early, late],
        'last_saved_by': late, 'last_saved': '2023-11-15 22:13:20 UTC',
        'first_saved': '2023-11-14', 'save_records': 3,
    }
    assert ole.opened == ['BasicFileInfo', 'ProjectInformation', TABLE, TABLE] * 3
    assert capsys.readouterr() == ('', '')


def test_counts_formats_sorted_labels_and_frequencies(info_cli, monkeypatch):
    recs = {
        (1, 'Wall'): {'fields': {'m_assocLevelId': 9}},
        (2, 'Wall'): {'fields': {'m_assocLevelId': 2**64 - 1}},
        (3, 'Wall'): {'fields': {'m_assocLevelId': 9}},
        (3, 'WallCopy'): {'fields': {'m_assocLevelId': 8}},
        (4, 'Wall'): {'fields': {}},
        (5, 'Wall'): {'fields': {'m_assocLevelId': 9}},
        (6, 'Wall'): {'fields': {'m_assocLevelId': 2**62}},
        (7, 'Wall'): {'fields': {'m_assocLevelId': -2}},
        (8, 'Wall'): {'fields': {'m_assocLevelId': 2**62}},
    }
    scan = {'levels': [{'id': 9, 'name': 'Zeta'}, {'id': -2, 'name': 'Alpha'}]}
    monkeypatch.setattr(rvtfile, '_tune', lambda: None)
    monkeypatch.setattr(rvtfile, '_paths', lambda: None)
    monkeypatch.setitem(sys.modules, 'rvt_fast', SimpleNamespace(
        extract=lambda path, *, want_all: {'recs': recs}
    ))
    output = []
    assert info_cli._by('memory.rvt', scan, SimpleNamespace(by='level', json=True),
                        output.append) == 0
    assert list(json.loads(output.pop()).items()) == [
        ('Alpha', 1), ('Zeta', 3), ('implausible', 2), ('none', 2),
    ]
    assert info_cli._by('memory.rvt', scan, SimpleNamespace(by='level', json=False),
                        output.append) == 0
    assert output == [
        'elements per level (8 records):', '         3  Zeta', '         2  none',
        '         2  implausible', '         1  Alpha',
    ]


def test_info_level_format_handles_negative_and_missing_elevations(
    info_cli, monkeypatch, rng,
):
    lower, unknown = 'A' + token(rng), 'Z' + token(rng)

    def scan(path, *, log, counts):
        assert Path(path).name == 'memory.rvt'
        assert counts is False
        return {'levels': [
            {'name': lower, 'elevation_ft': -10},
            {'name': unknown, 'elevation_ft': None},
        ]}

    monkeypatch.setattr(rvtballet.fastquery, 'scan', scan, raising=False)
    output = []
    assert info_cli.main(['info', 'memory.rvt', '--levels'], output.append) == 0
    assert output == [
        '',
        '  Level %-30s -10.000 ft (-3.048 m)' % lower,
        '  Level %-30s ' % unknown,
    ]
