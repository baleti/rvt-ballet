"""Exercise query serialization with synthetic rows and no model files."""

import functools
import importlib.util
import json
import math
import random
import sys
import types

import pytest

import rvtballet
from rvtballet import fastquery as fq


SOURCE = 'synthetic.xrt'
HEADER = ['id', 'class', 'name', 'type_name', 'level', 'category',
          'text', 'integer', 'decimal']


@pytest.fixture
def cli(monkeypatch):
    # These viewer dependencies are absent in the source-only checkout.
    # The query branch does not use either module.
    for name in ('reader', 'plat'):
        qualified = 'rvtballet.' + name
        stub = types.ModuleType(qualified)
        monkeypatch.setitem(sys.modules, qualified, stub)
        monkeypatch.setattr(rvtballet, name, stub, raising=False)
    spec = importlib.util.find_spec('rvtballet.cli')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def query(monkeypatch):
    monkeypatch.setenv('RVT_Q_RETRIES', '0')
    monkeypatch.setattr(fq, '_G', {})
    original_isfile = fq.os.path.isfile
    monkeypatch.setattr(fq.os.path, 'isfile',
                        lambda path: path == SOURCE or original_isfile(path))

    def install(rows):
        def collect(path, cls, category, fields, where, **kwargs):
            assert (path, cls, category, fields, where) == (
                SOURCE, ['Wall'], None, ['text', 'integer', 'decimal'], None
            )
            return rows

        monkeypatch.setattr(fq, 'collect', collect)

    return install


def rows_with_text(values, decimals):
    rng = random.Random(3003)
    ids = list(range(1, len(values) + 1))
    rng.shuffle(ids)
    return [
        {'decimal': number, 'text': value, 'integer': rng.randrange(-(1 << 62), 1 << 62),
         'category': 'Walls', 'level': '', 'type_name': None, 'name': 'Sample',
         'class': 'Wall', 'id': ident}
        for ident, value, number in zip(ids, values, decimals)
    ]


def long_text():
    rng = random.Random(303)
    return ''.join(rng.choices('aZ9"\u03bb\U0001f600', k=150_000))


def cli_output(cli, capsys, args):
    with pytest.raises(SystemExit) as exc:
        cli.main(args)
    assert exc.value.code == 0
    out, err = capsys.readouterr()
    assert err == ''
    return out


def collect_args(mode):
    return ['collect', SOURCE, '--class', 'Wall', '--fields',
            'text,integer,decimal', mode]


def test_json_round_trip_and_file_sink(cli, query, capsys, tmp_path):
    values = ['tab\there', 'line\nnext\r\nlast', '"quoted"\\', '\u96ea\U0001f600',
              '', None, long_text()]
    rows = rows_with_text(values, [-0.0, 4.125, 0.0, -3.5, 1.0, None, 1e100])
    query(rows)
    args = collect_args('--json')

    stdout = cli_output(cli, capsys, ['query', *args])
    assert cli_output(cli, capsys, args) == stdout
    decoded = json.loads(stdout)
    assert decoded == rows
    assert all(list(row) == list(rows[0]) for row in decoded)
    assert all(type(row['integer']) is int for row in decoded)
    assert type(decoded[0]['decimal']) is float
    assert math.copysign(1, decoded[0]['decimal']) == -1

    # Query output can go to a file through the supported say callback.
    dest = tmp_path / 'result.json'
    with dest.open('w', encoding='utf-8', newline='') as stream:
        assert fq.main(args, say=functools.partial(print, file=stream)) == 0
    assert capsys.readouterr() == ('', '')
    assert dest.read_bytes() == stdout.encode('utf-8')


def test_tsv_literal_cells_and_file_sink(cli, query, capsys, tmp_path):
    values = ['"quoted"', '\u96ea\U0001f600', '', None, long_text()]
    rows = rows_with_text(values, [float('nan'), float('inf'), float('-inf'), -0.0, 4.125])
    query(rows)
    args = collect_args('--tsv')

    stdout = cli_output(cli, capsys, ['query', *args])
    assert cli_output(cli, capsys, args) == stdout
    header, *records = [line.split('\t') for line in stdout.rstrip('\n').split('\n')]
    assert header == HEADER
    assert records == [
        [str(row['id']), 'Wall', 'Sample', '', '', 'Walls', value,
         str(row['integer']), decimal]
        for row, value, decimal in zip(
            rows, ['"quoted"', '\u96ea\U0001f600', '', '', values[-1]],
            ['nan', 'inf', '-inf', '-0.0', '4.125']
        )
    ]
    assert math.isnan(float(records[0][-1]))
    assert float(records[1][-1]) == math.inf
    assert float(records[2][-1]) == -math.inf
    assert math.copysign(1, float(records[3][-1])) == -1

    dest = tmp_path / 'result.tsv'
    with dest.open('w', encoding='utf-8', newline='') as stream:
        assert fq.main(args, say=functools.partial(print, file=stream)) == 0
    assert capsys.readouterr() == ('', '')
    assert dest.read_bytes() == stdout.encode('utf-8')


@pytest.mark.parametrize('cell', ['before\tafter', 'before\nafter', 'before\rafter'],
                         ids=['tab', 'newline', 'carriage-return'])
@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='TSV writes embedded record and field separators literally')
def test_cli_tsv_control_cell_round_trips(cli, query, capsys, cell):
    import csv
    import io

    rows = rows_with_text([cell], [2.5])
    query(rows)
    stdout = cli_output(cli, capsys, collect_args('--tsv'))
    reader = csv.DictReader(io.StringIO(stdout, newline=''), delimiter='\t')
    expected = dict(zip(HEADER, [
        str(rows[0]['id']), 'Wall', 'Sample', '', '', 'Walls', cell,
        str(rows[0]['integer']), '2.5'
    ]))
    assert list(reader) == [expected]


@pytest.mark.parametrize('value,token', [
    (float('nan'), 'NaN'), (float('inf'), 'Infinity'), (float('-inf'), '-Infinity')
], ids=['nan', 'positive-infinity', 'negative-infinity'])
@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='--json emits non-standard bare NaN and Infinity tokens')
def test_cli_json_nonfinite_cells_use_valid_json(cli, query, capsys, value, token):
    query(rows_with_text(['reading'], [value]))
    stdout = cli_output(cli, capsys, collect_args('--json'))
    # The default decoder accepts the extension and can recover the float.
    actual = json.loads(stdout)[0]['decimal']
    if math.isnan(value):
        assert math.isnan(actual)
    else:
        assert actual == value

    def reject_constant(found):
        assert found != token, 'non-standard JSON constant: ' + found
        pytest.fail('unexpected JSON constant: ' + found)

    json.loads(stdout, parse_constant=reject_constant)


@pytest.mark.parametrize('json_mode', [False, True], ids=['tsv', 'json'])
def test_element_rows_10000_preserve_input_order_and_columns(monkeypatch, json_mode):
    rng = random.Random(30003)
    ids = list(range(1, 10_001))
    rng.shuffle(ids)
    category = '\u96ea'
    monkeypatch.setattr(fq, '_G', {'catnames': {-200: category}})
    arrays = {
        'id': ids, 'cat': [-200] * len(ids), 'cls': [0] * len(ids),
        'cls_names': ['Wall'], 'owner_view': [-1] * len(ids), 'family': ids,
        'bbox': [[-0.0, 0.0, 0.0, ident / 8, 1.0, 2.0] for ident in ids],
    }
    lines = list(fq.element_rows(arrays, json_=json_mode))
    assert list(fq.element_rows(arrays, json_=json_mode)) == lines
    if json_mode:
        records = json.loads('\n'.join(lines))
        assert len(records) == len(ids)
        for record, ident, bbox in zip(records, ids, arrays['bbox']):
            assert list(record) == [
                'id', 'class', 'category_id', 'category', 'owner_view', 'family', 'bbox_ft'
            ]
            assert list(record.values()) == [ident, 'Wall', -200, category, -1, ident, bbox]
            assert math.copysign(1, record['bbox_ft'][0]) == -1
    else:
        assert lines[0].split('\t') == [
            'id', 'class', 'category', 'owner_view', 'family', 'bbox_ft(min xyz, max xyz)'
        ]
        assert len(lines) == len(ids) + 1
        for line, ident in zip(lines[1:], ids):
            assert line.split('\t') == [
                str(ident), 'Wall', category, '', str(ident),
                '-0.000 0.000 0.000 %.3f 1.000 2.000' % (ident / 8)
            ]
