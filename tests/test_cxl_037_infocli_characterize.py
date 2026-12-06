"""Characterize the public info CLI and cache naming without model files."""

import hashlib
import importlib.util
import io
import json
import os
import random
import sys
from pathlib import Path
from types import ModuleType, SimpleNamespace

import pytest

import rvtballet
from rvtballet import categories, fastquery, rvtfile, stable


@pytest.fixture
def infocli(monkeypatch):
    # The source-only checkout omits the launcher and reader modules.
    for name in ('plat', 'reader'):
        stub = ModuleType('rvtballet.' + name)
        monkeypatch.setitem(sys.modules, stub.__name__, stub)
        monkeypatch.setattr(rvtballet, name, stub, raising=False)
    rvtballet.reader.CACHE_DIR = 'synthetic-cache'
    monkeypatch.setenv('RVT_ALLREC_MB', '120')
    monkeypatch.setenv('RVT_INFO_MEM_GB', '0.9')
    monkeypatch.setenv('RVT_CAPPED', '1')
    monkeypatch.setenv(stable.ENV_OFF, '1')
    monkeypatch.delenv('RVT_INFO_TRACE', raising=False)

    source = Path(rvtballet.__file__).with_name('infocli.py')
    spec = importlib.util.spec_from_file_location('rvtballet.infocli', source)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def cache_inputs(infocli, monkeypatch, tmp_path):
    rng = random.Random(3701)
    source_bytes = {
        mod.__file__: rng.randbytes(16) for mod in (fastquery, rvtfile, categories)
    }
    path = tmp_path / 'model.rvt'
    model = SimpleNamespace(data=rng.randbytes(32), mtime=1000.25)

    def stat(candidate):
        if Path(candidate).absolute() != path:
            raise FileNotFoundError('synthetic model missing: ' + str(candidate))
        return SimpleNamespace(st_size=len(model.data), st_mtime=model.mtime)

    def read(candidate, mode):
        assert mode == 'rb'
        return io.BytesIO(source_bytes[candidate])

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(infocli, 'os', SimpleNamespace(stat=stat, path=os.path))
    monkeypatch.setattr(infocli, 'open', read, raising=False)
    return path, model, source_bytes


@pytest.mark.parametrize('size', [32, 0], ids=['normal', 'empty-model'])
def test_cache_file_name_and_absolute_path_alias(infocli, cache_inputs, size):
    path, model, source_bytes = cache_inputs
    model.data = model.data[:size]
    stamp = hashlib.md5(b''.join(source_bytes.values())).hexdigest()[:8]
    key = hashlib.md5(f'{path}|{size}|1000.25|fq1|{stamp}'.encode()).hexdigest()[:16]
    expected = os.path.join('synthetic-cache', 'info-' + key + '.json')
    result = infocli.cache_file(path)
    assert type(result) is str
    assert result == expected
    assert infocli.cache_file(path.name) == result


@pytest.mark.parametrize('change', ['size', 'mtime', 'reader-source'])
def test_cache_file_invalidates_one_input_at_a_time(infocli, cache_inputs, change):
    path, model, source_bytes = cache_inputs
    before = infocli.cache_file(path)
    if change == 'size':
        model.data = model.data[:-1]
    elif change == 'mtime':
        model.mtime += 0.25
    else:
        source_bytes[rvtfile.__file__] = random.Random(3702).randbytes(16)

    after = infocli.cache_file(path)
    assert type(after) is str
    assert after != before
    assert infocli.cache_file(path) == after


def test_cache_file_missing_model_raises(infocli, cache_inputs):
    path, _, _ = cache_inputs
    with pytest.raises(FileNotFoundError) as exc:
        infocli.cache_file(path.with_name('missing.rvt'))
    assert 'synthetic model missing' in str(exc.value)
    assert 'missing.rvt' in str(exc.value)


@pytest.fixture
def valid_input(infocli, monkeypatch):
    from rvtballet import cli

    monkeypatch.setattr(cli, 'check_input', lambda path: None)
    return infocli


def test_main_formats_header_only_info(valid_input, monkeypatch, capsys):
    path = 'model.rvt'
    data = {
        'info': {'Format': '2026', 'Build': '123', 'Username': 'Synthetic'},
        'file_size': 1_250_000,
        'partitions': 2,
        'mtime': 'synthetic timestamp',
        'project': {'ProjectName': 'Sample'},
        'editors': ['Synthetic', 'Other'],
    }

    def file_info(candidate):
        assert candidate == os.path.abspath(path)
        return data

    def unexpected_scan(*args, **kwargs):
        pytest.fail('plain info should use the header-only reader')

    monkeypatch.setattr(rvtfile, 'file_info', file_info)
    monkeypatch.setattr(fastquery, 'scan', unexpected_scan)
    lines = []
    status = valid_input.main(['info', path], say=lines.append)

    assert type(status) is int and status == 0
    assert lines[:-1] == [
        'model.rvt: 1.2 MB, 2 partitions',
        '  Revit            2026 (build 123)',
        '  Worksharing      ?',
        '  Username         Synthetic',
        '  File modified    synthetic timestamp',
        '  ProjectName      Sample',
        '  Editors (increment table): Synthetic, Other',
    ]
    assert 'rvt-ballet query --help' in lines[-1]
    assert capsys.readouterr() == ('', '')


def test_main_forwards_plain_counts(infocli, monkeypatch, capsys):
    want = ['counts', 'model.rvt', '--json']
    lines = []

    def query(argv, say):
        assert argv == want
        assert say == lines.append
        say('{"Walls": 3}')
        return 7

    monkeypatch.setattr(fastquery, 'main', query)
    status = infocli.main(want, say=lines.append)

    assert type(status) is int and status == 7
    assert lines == ['{"Walls": 3}']
    assert capsys.readouterr() == ('', '')


def test_main_empty_argv_propagates_parser_exit(infocli, capsys):
    lines = []
    with pytest.raises(SystemExit) as exc:
        infocli.main([], say=lines.append)
    assert type(exc.value.code) is int and exc.value.code == 2
    assert 'required' in capsys.readouterr().err
    assert lines == []


@pytest.mark.parametrize(('error', 'diagnostic'), [
    (MemoryError('synthetic allocation failed'), 'out of memory while reading this file'),
    (ValueError('synthetic truncated stream'), 'looks truncated or corrupted'),
], ids=['memory', 'reader-error'])
def test_main_reports_reader_failures(valid_input, monkeypatch, capsys, error, diagnostic):
    def fail(path):
        raise error

    monkeypatch.setattr(rvtfile, 'file_info', fail)
    lines = []
    status = valid_input.main(['info', 'model.rvt'], say=lines.append)

    assert type(status) is int and status == 1
    captured = capsys.readouterr()
    assert lines == [] and captured.out == ''
    assert len(captured.err.splitlines()) == 1
    assert diagnostic in captured.err
    if isinstance(error, ValueError):
        assert 'cannot read model.rvt' in captured.err
        assert 'ValueError: synthetic truncated stream' in captured.err


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='--ops ignores full records present only in one file')
def test_main_diff_ops_rejects_unrequested_record_addition(valid_input, monkeypatch):
    np = pytest.importorskip('numpy')
    header = {
        'id': [10], 'cat': [-200], 'owner_view': [-1], 'family': [-1],
        'bbox': [np.zeros(6)],
    }
    summary = {'counts': {'Walls': 1}, 'levels': [], 'sheets': [], 'views': []}
    before = {(10, 'Wall'): {'fields': {'width': 1}}}
    after = {(10, 'Wall'): {'fields': {'width': 2}},
             (20, 'AuxiliaryRecord'): {'fields': {}}}
    ops = [{'id': 10, 'path': '.width', 'old': 1, 'new': 2}]

    def extract(path, *, want_all, only_ids=None):
        assert want_all is True
        records = before if os.path.basename(path) == 'before.rvt' else after
        return {'recs': {k: v for k, v in records.items()
                         if only_ids is None or k[0] in only_ids}}

    decoder = ModuleType('rvt_fast')
    decoder.extract = extract
    monkeypatch.setitem(sys.modules, 'rvt_fast', decoder)
    monkeypatch.setattr(rvtfile, '_tune', lambda: None)
    monkeypatch.setattr(rvtfile, '_paths', lambda: None)
    monkeypatch.setattr(valid_input, '_scan_cached', lambda *args: summary)
    monkeypatch.setattr(valid_input, '_elements', lambda path: header)
    fake_path = SimpleNamespace(abspath=os.path.abspath,
                                getsize=lambda path: 4096,
                                exists=lambda path: path == 'ops.json')
    monkeypatch.setattr(valid_input, 'os', SimpleNamespace(path=fake_path, environ=os.environ))
    monkeypatch.setattr(valid_input, 'open', lambda path: io.StringIO(json.dumps(ops)),
                        raising=False)

    lines = []
    status = valid_input.main(
        ['diff', 'before.rvt', 'after.rvt', '--all-records', '--ops', 'ops.json', '--json'],
        say=lines.append,
    )
    report = json.loads(lines[0])
    # NOTE: The report sees the extra record (only_b == 1), but currently
    # reports unexpected == 0 and returns success for this input.
    assert (type(status), status, report['all_records']['only_b']) == (int, 1, 1)
