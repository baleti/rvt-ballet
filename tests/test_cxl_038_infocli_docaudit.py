"""Audit infocli at its Python boundaries with synthetic models and records."""

import importlib.util
import io
import json
import random
import sys
from pathlib import Path
from types import ModuleType, SimpleNamespace

import pytest

import rvtballet
from rvtballet import categories, fastquery, rvtfile, stable


@pytest.fixture
def cli(monkeypatch, tmp_path):
    for key in ('RVT_CAPPED', 'RVT_NO_CAP', 'RVT_INFO_MEM_GB', 'RVT_Q_MEM_GB',
                'RVT_CHECK_MB', 'RVT_INFO_TRACE'):
        monkeypatch.delenv(key, raising=False)
    for name in ('reader', 'plat'):
        module = ModuleType('rvtballet.' + name)
        monkeypatch.setitem(sys.modules, module.__name__, module)
        monkeypatch.setattr(rvtballet, name, module, raising=False)
    rvtballet.reader.CACHE_DIR = str(tmp_path / 'cache')
    rvtballet.plat.proc = SimpleNamespace()
    source = Path(rvtballet.__file__).with_name('infocli.py')
    spec = importlib.util.spec_from_file_location('rvtballet.infocli', source)
    module = importlib.util.module_from_spec(spec)
    with monkeypatch.context() as env:
        env.delenv('RVT_ALLREC_MB', raising=False)
        spec.loader.exec_module(module)
    return module


@pytest.fixture
def validated(cli, monkeypatch):
    validation = ModuleType('rvtballet.cli')
    validation.check_input = lambda path: None
    validation.friendly_error = lambda error: str(error)
    monkeypatch.setitem(sys.modules, validation.__name__, validation)
    monkeypatch.setattr(rvtballet, 'cli', validation, raising=False)
    monkeypatch.setenv('RVT_CAPPED', '1')


@pytest.fixture
def entry(cli, validated, monkeypatch):
    monkeypatch.setattr(stable, 'run', lambda args, fn, say: fn(args, say))
    return cli.main


def options(**overrides):
    return SimpleNamespace(**dict(
        dict(refresh=False, allow='', ops=None, all_records=False, deep='', json=True),
        **overrides,
    ))


def forbidden(*args, **kwargs):
    pytest.fail('unexpected backend call')


@pytest.mark.parametrize('command', [
    *fastquery.SUMMARY, *fastquery.READY, 'collect', 'walls-red-material',
])
def test_query_forwarding(entry, monkeypatch, command):
    args = [command, 'synthetic.rvt', '--json']
    messages = []
    say = messages.append

    def query(received, callback):
        assert received is args and callback is say
        callback('query result')
        return 7

    monkeypatch.setattr(fastquery, 'main', query)
    assert entry(args, say) == 7
    assert messages == ['query result']


def test_plain_info_metadata_only(entry, monkeypatch):
    metadata = dict(
        info={'Format': '2026', 'Build': 'test', 'Worksharing': 'Enabled',
              'Central Model Path': 'central', 'Username': 'author', 'Last Save Path': 'last'},
        file_size=1_250_000, partitions=4, project={'Project Number': '42'},
        editors=['editor%d' % i for i in range(14)], mtime='modified',
        last_saved='latest', last_saved_by='author', first_saved='earliest',
        save_records=3,
    )

    def file_info(path):
        assert Path(path).is_absolute() and Path(path).name == 'synthetic.rvt'
        return metadata

    monkeypatch.setattr(rvtfile, 'file_info', file_info)
    monkeypatch.setattr(fastquery, 'scan', forbidden)
    monkeypatch.setattr(fastquery, 'main', forbidden)
    messages = []
    assert entry(['info', 'synthetic.rvt'], messages.append) == 0
    assert messages[0] == 'synthetic.rvt: 1.2 MB, 4 partitions'
    assert 'Revit            2026 (build test)' in messages[1]
    assert any('latest by author (3 save records in the increment table, first earliest)'
               in line for line in messages)
    assert any('Project Number' in line and '42' in line for line in messages)
    assert next(line for line in messages if 'Editors (' in line).endswith(
        ', '.join(metadata['editors'][:12]))


def test_info_model_flags(entry, monkeypatch):
    data = dict(levels=[{'name': 'Basement', 'elevation_ft': -10}],
                grids=['B', 'A'], views=[{'class': 'DBViewPlan', 'name': 'Plan'}])

    def scan(path, *, log, counts):
        assert Path(path).name == 'synthetic.rvt'
        assert counts is False
        return data

    monkeypatch.setattr(fastquery, 'scan', scan)
    monkeypatch.setattr(rvtfile, 'file_info', forbidden)
    output = []
    assert entry(['info', 'synthetic.rvt', '--views', '--levels', '--grids'],
                 output.append) == 0
    assert output[1].endswith('-10.000 ft (-3.048 m)')
    assert output[2:] == ['  Grids (2): B, A', '  Plan Plan']
    output.clear()
    assert entry(['info', 'synthetic.rvt', '--views', '--json'], output.append) == 0
    assert json.loads(output[0]) == {'views': data['views']}


@pytest.mark.parametrize('feet, expected', [
    (None, ''), (0, '0.000 ft (0.000 m)'), (-1.23456, '-1.235 ft (-0.376 m)'),
    (10, '10.000 ft (3.048 m)'),
])
def test_fmt_ft(cli, feet, expected):
    assert cli._fmt_ft(feet) == expected


@pytest.mark.parametrize('command, flags, env_limit, limit', [
    ('check', [], 'RVT_CHECK_MB', 150),
    ('diff', ['synthetic-b.rvt', '--all-records'], None, 120),
    ('counts', ['--by', 'phase'], None, 120),
])
def test_size_limits(cli, entry, monkeypatch, capsys, command, flags, env_limit, limit):
    if env_limit:
        limit = 2
        monkeypatch.setenv(env_limit, str(limit))
    size = limit * 1_000_000
    sizes = {'synthetic.rvt': size, 'synthetic-b.rvt': size}
    monkeypatch.setattr(cli, 'os', SimpleNamespace(
        environ=cli.os.environ,
        path=SimpleNamespace(abspath=cli.os.path.abspath, basename=cli.os.path.basename,
                             getsize=sizes.__getitem__),
    ))
    calls = []
    monkeypatch.setattr(cli, '_scan_cached', lambda *args: {'cached': True})
    for method in ('_check', '_diff', '_by'):
        monkeypatch.setattr(cli, method, lambda *args, method=method: calls.append(method) or 0)
    args = [command, 'synthetic.rvt', *flags]
    assert entry(args) == 0
    assert calls == [{'check': '_check', 'diff': '_diff', 'counts': '_by'}[command]]
    assert cli.os.environ['RVT_INFO_MEM_GB'] == '3.5'
    over = 'synthetic-b.rvt' if command == 'diff' else 'synthetic.rvt'
    sizes[over] += 1
    assert entry(args) == 2
    assert 'above %d MB' % limit in capsys.readouterr().err
    assert len(calls) == 1


@pytest.mark.parametrize('query_budget', [None, '1.5'])
def test_capped_child_command(cli, monkeypatch, query_budget):
    monkeypatch.setenv('RVT_INFO_MEM_GB', '2.25')
    if query_budget:
        monkeypatch.setenv('RVT_Q_MEM_GB', query_budget)
    waits = []

    def popen(command, *, mem_gb, env):
        assert command[:2] == [sys.executable, '-c']
        assert command[3:] == ['info', 'synthetic.rvt']
        assert mem_gb == 2.25 and env['RVT_CAPPED'] == '1'
        # NOTE: An explicit query budget can differ from the process cap.
        assert env['RVT_Q_MEM_GB'] == (query_budget or '2.25')
        namespace = {}
        child_sys = SimpleNamespace(path=[], argv=['-c', *command[3:]], exit=waits.append)
        child = ModuleType('rvtballet.infocli')
        child.main = lambda args: 13 if args == command[3:] else 99
        with monkeypatch.context() as child_imports:
            child_imports.setitem(sys.modules, 'sys', child_sys)
            child_imports.setitem(sys.modules, child.__name__, child)
            exec(command[2], namespace)
        assert child_sys.path == [str(Path(cli.__file__).parents[1])]
        return SimpleNamespace(wait=lambda: waits.pop())

    monkeypatch.setattr(cli.plat.proc, 'popen_capped', popen, raising=False)
    assert cli._capped(['info', 'synthetic.rvt']) == 13


@pytest.mark.parametrize('switch', ['RVT_CAPPED', 'RVT_NO_CAP'])
def test_capped_skip(cli, monkeypatch, switch):
    monkeypatch.setenv(switch, '1')
    monkeypatch.setattr(cli.plat.proc, 'popen_capped', forbidden, raising=False)
    # NOTE: The skip sentinel is None, although the docstring says False.
    assert cli._capped(['info', 'synthetic.rvt']) is None


@pytest.fixture
def cache_sources(cli, monkeypatch):
    modules = (fastquery, rvtfile, categories)
    rng = random.Random(38)
    code = {m.__file__: rng.randbytes(16) for m in modules}
    stamp = SimpleNamespace(st_size=1024, st_mtime=1234.5)

    def source_open(path, mode='r'):
        if path in code:
            assert mode == 'rb'
            return io.BytesIO(code[path])
        return open(path, mode)

    monkeypatch.setattr(cli, 'open', source_open, raising=False)
    monkeypatch.setattr(cli, 'os', SimpleNamespace(
        stat=lambda path: stamp, path=cli.os.path, makedirs=cli.os.makedirs,
        getpid=cli.os.getpid, replace=cli.os.replace,
    ))
    return stamp, code


@pytest.mark.parametrize('factor', ['path', 'size', 'mtime', 'version',
                                    'fastquery', 'rvtfile', 'categories'])
def test_cache_identity(cli, cache_sources, monkeypatch, factor):
    stamp, code = cache_sources
    path = 'synthetic.rvt'
    before = cli.cache_file(path)
    assert cli.cache_file(str(Path(path).absolute())) == before
    assert Path(before).parent == Path(cli.reader.CACHE_DIR)
    assert Path(before).name.startswith('info-') and before.endswith('.json')
    if factor == 'path':
        path = 'other.rvt'
    elif factor == 'size':
        stamp.st_size += 1
    elif factor == 'mtime':
        stamp.st_mtime += 0.5
    elif factor == 'version':
        monkeypatch.setattr(cli, 'VERSION', 'test-next')
    else:
        code[globals()[factor].__file__] = random.Random(39).randbytes(16)
    assert cli.cache_file(path) != before


def test_scan_cache_refresh_and_readback(cli, cache_sources, monkeypatch):
    np = pytest.importorskip('numpy')
    path = 'synthetic.rvt'
    calls = []
    arrays = np.frombuffer(random.Random(40).randbytes(16), dtype=np.uint8)

    def scan(received, *, log, want_elements):
        assert received == path and want_elements is True
        calls.append(received)
        log('scan')
        return {'counts': {'Wall': len(calls)}, 'arrays': {'id': arrays + len(calls)}}

    monkeypatch.setattr(fastquery, 'scan', scan)
    messages = []
    assert cli._scan_cached(path, say=messages.append) == {'counts': {'Wall': 1}}
    assert cli._scan_cached(path) == {'counts': {'Wall': 1}}
    with cli._elements(path) as archive:
        np.testing.assert_array_equal(archive['id'], arrays + 1)
    assert cli._scan_cached(path, refresh=True, say=messages.append) == {'counts': {'Wall': 2}}
    with cli._elements(path) as archive:
        np.testing.assert_array_equal(archive['id'], arrays + 2)
    Path(cli.cache_file(path)).write_bytes(random.Random(41).randbytes(16))
    assert cli._scan_cached(path) == {'counts': {'Wall': 3}}
    assert messages == ['scan', 'scan'] and calls == [path] * 3
    assert {p.suffix for p in Path(cli.reader.CACHE_DIR).iterdir()} == {'.json', '.npz'}


@pytest.fixture
def extract(cli, monkeypatch):
    records = {}
    calls = []
    decoder = ModuleType('rvt_fast')

    def read(path, **kwargs):
        calls.append((path, kwargs))
        return {'recs': records[path]}

    decoder.extract = read
    monkeypatch.setitem(sys.modules, decoder.__name__, decoder)
    monkeypatch.setattr(rvtfile, '_tune', lambda: None)
    monkeypatch.setattr(rvtfile, '_paths', lambda: None)
    return records, calls


def test_walk_paths_and_bounds(cli):
    out = {}
    cli._walk({'z': (1, {'a': 'hi'}), 'b': [2], 'empty': {}}, '', out)
    assert list(out.items()) == [('.z[0]', '1'), ('.z[1].a', "'hi'"), ('.b[0]', '2')]
    long = list(range(65))
    out = {}
    cli._walk({'short': list(range(64)), 'long': long}, '', out, lim=65)
    assert len(out) == 65 and out['.short[63]'] == '63' and out['.long'] == repr(long)
    out = {}
    cli._walk(list(range(64)), '', out)
    assert len(out) == 60 and list(out)[-1] == '[59]'
    cli._walk('x' * 12500, '.value', out, lim=61)
    assert out['.value'] == repr('x' * 12500)[:12000]


def test_deep_selected_records_and_shape(cli, extract):
    records, calls = extract
    fields = {'f%02d' % i: [i] for i in reversed(range(42))}
    records['a'] = {(7, 'Wall'): {'fields': {**fields, 'left': 0}},
                    (1, 'OnlyA'): {'fields': {}}, (99, 'Unrequested'): {}}
    records['b'] = {(7, 'Wall'): {'fields': {'right': 1}},
                    (2, 'OnlyB'): {'fields': {}}}
    ids = [7, 1, 2, 3]
    result = cli._deep('a', 'b', ids)
    assert calls == [(p, {'only_ids': ids, 'want_all': True}) for p in ('a', 'b')]
    # NOTE: Missing records use present; paired records have fields_changed,
    # omit only_a/only_b, and list at most 40 changed paths.
    assert result == {
        '7': {'class': 'Wall', 'fields_changed': 44,
              'changed': {'.f%02d[0]' % i: [str(i), None] for i in range(40)}},
        '1': {'present': [True, False]}, '2': {'present': [False, True]},
        '3': {'present': [False, False]},
    }
    assert list(result['7']['changed']) == ['.f%02d[0]' % i for i in range(40)]
    records['a'][(7, 'Wall')]['fields'] = {'left': 0, 'nested': [{'v': 3}]}
    records['b'][(7, 'Wall')]['fields']['nested'] = [{'v': 4}]
    assert cli._deep('a', 'b', [7])['7']['changed'] == {
        '.left': ['0', None], '.nested[0].v': ['3', '4'], '.right': [None, '1'],
    }


def test_allrec_counts_and_first_twenty_sorted_paths(cli, extract):
    records, calls = extract
    records['a'] = {
        (7, 'Wall'): {'fields': {'f%02d' % i: i for i in reversed(range(21))}},
        (8, 'OldClass'): {'fields': {}},
    }
    records['b'] = {
        (7, 'Wall'): {'fields': {}}, (8, 'NewClass'): {'fields': {}},
        (9, 'Another'): {'fields': {}},
    }
    result = cli._allrec('a', 'b')
    assert calls == [(p, {'want_all': True}) for p in ('a', 'b')]
    assert result == {
        'records': 2, 'only_a': 1, 'only_b': 2,
        'differing': {'7': {'class': 'Wall', 'fields_changed': 21,
                            'changed': {'.f%02d' % i: [str(i), None] for i in range(20)}}},
    }
    assert list(result['differing']['7']['changed']) == ['.f%02d' % i for i in range(20)]


@pytest.mark.parametrize('by, field', [('level', 'm_assocLevelId'),
                                       ('phase', 'm_createdPhaseId')])
def test_by_signed_range_names_and_order(cli, extract, by, field):
    records, calls = extract
    refs = [7, 8, -1, 2**64 - 1, None, 0, 2**31 - 1, 2**64 - 2**31,
            2**31, 2**64 - 2**31 - 1, 2**31 + 1]
    records['a'] = {(100 + i, 'Wall'): {'fields': {field: ref}}
                    for i, ref in enumerate(refs)}
    records['a'][(100, 'IgnoredDuplicate')] = {'fields': {field: 99}}
    names = {7: 'Named', 8: 'Named', 2**31 + 1: 'Large known'}
    if by == 'phase':
        records['a'].update({(i, 'ProjectPhase'): {'fields': {'m_name': name, field: 0}}
                             for i, name in names.items()})
    summary = {'levels': [{'id': i, 'name': name} for i, name in names.items()]}
    output = []
    assert cli._by('a', summary, options(by=by), output.append) == 0
    result = json.loads(output.pop())
    # NOTE: Missing fields also count as none. Known IDs bypass the int32 filter.
    expected = {'Named': 2, 'none': 3, 'id 0': 4 if by == 'phase' else 1,
                'id 2147483647': 1, 'id -2147483648': 1, 'implausible': 2, 'Large known': 1}
    assert result == expected and list(result) == sorted(expected)
    assert cli._by('a', summary, options(by=by, json=False), output.append) == 0
    assert output[0] == 'elements per %s (%d records):' % (by, sum(expected.values()))
    assert [int(line.split()[0]) for line in output[1:]] == sorted(expected.values(), reverse=True)
    assert calls == [('a', {'want_all': True})] * 2


@pytest.fixture
def diff_inputs(cli, monkeypatch):
    np = pytest.importorskip('numpy')
    a = dict(counts={'Wall': 5}, levels=[{'id': 20, 'name': 'Before'}],
             sheets=['A'], views=['Plan'])
    b = dict(counts={'Wall': 3, 'Door': 2}, levels=[{'id': 20, 'name': 'After'}],
             sheets=['B'], views=['Section'])

    def headers(ids, cats, owners, families, extents):
        return dict(id=np.array(ids), cat=np.array(cats), owner_view=np.array(owners),
                    family=np.array(families),
                    bbox=np.array([[extent, np.nan, 0, 0, 0, 0] for extent in extents]))

    arrays = {
        'a': headers([8, 7, 5, 3], [1, 1, 1, 1], [0, 0, 0, 0], [0, 0, 0, 0], [0] * 4),
        'b': headers([12, 7, 11, 5], [1, 1, 1, 2], [0, 0, 0, 2], [0, 0, 0, 3], [0, 0, 0, 4]),
    }
    calls = []

    def scan(path, refresh, log):
        calls.append((path, refresh, log))
        return {'a': a, 'b': b}[path]

    monkeypatch.setattr(cli, '_scan_cached', scan)
    monkeypatch.setattr(cli, '_elements', arrays.__getitem__)
    return a, b, arrays, calls


def test_diff_header_fields_and_allowlist(cli, diff_inputs):
    a, b, _, calls = diff_inputs
    output = []
    assert cli._diff('a', 'b', options(refresh=True), output.append, forbidden) == 1
    assert calls == [('a', True, forbidden), ('b', True, forbidden)]
    assert json.loads(output.pop()) == {
        'lost': [3, 8], 'new': [11, 12], 'changed': {'5': ['cat', 'owner_view', 'family', 'bbox']},
        'count_diffs': {'Wall': [5, 3], 'Door': [0, 2]}, 'sheets_equal': False,
        'views_equal': False, 'level_names_changed': {'20': ['Before', 'After']},
        'unexpected': 8,
    }

    allowed = options(allow='12,11,8,5,3,20')
    # NOTE: Sheet and view list differences each remain unexpected regardless of IDs.
    assert cli._diff('a', 'b', allowed, output.append, forbidden) == 1
    assert json.loads(output.pop())['unexpected'] == 2
    b.update(sheets=a['sheets'], views=a['views'])
    assert cli._diff('a', 'b', allowed, output.append, forbidden) == 0
    assert json.loads(output.pop())['unexpected'] == 0


def run_count_only_diff(cli, diff_inputs):
    a, b, arrays, _ = diff_inputs
    b.update(sheets=a['sheets'], views=a['views'], levels=a['levels'])
    arrays['b'] = arrays['a']
    output = []
    status = cli._diff('a', 'b', options(), output.append, forbidden)
    return status, json.loads(output[0])


def test_diff_reports_count_only_difference_as_actual_behavior(cli, diff_inputs):
    status, result = run_count_only_diff(cli, diff_inputs)
    # NOTE: Category counts are reported but absent from unexpected.
    assert status == result['unexpected'] == 0
    assert result['count_diffs'] == {'Wall': [5, 3], 'Door': [0, 2]}


@pytest.mark.xfail(strict=True, reason='category-count-only differences do not fail diff')
def test_diff_unallowed_count_change_should_fail(cli, diff_inputs):
    status, _ = run_count_only_diff(cli, diff_inputs)
    assert status == 1


def equalize_headers(diff_inputs):
    a, b, arrays, _ = diff_inputs
    b.update(a)
    arrays['b'] = arrays['a']


def test_diff_deep_reports_requested_ids(cli, diff_inputs, extract):
    equalize_headers(diff_inputs)
    records, calls = extract
    records['a'] = {(7, 'Wall'): {'fields': {'v': 1}}}
    records['b'] = {(7, 'Wall'): {'fields': {'v': 2}}}
    output = []
    # NOTE: Deep changes alone are informational and do not affect the exit code.
    assert cli._diff('a', 'b', options(deep='7, ,8'), output.append, forbidden) == 0
    assert calls == [(p, {'only_ids': [7, 8], 'want_all': True}) for p in ('a', 'b')]
    assert json.loads(output[0])['deep'] == {
        '7': {'class': 'Wall', 'fields_changed': 1, 'changed': {'.v': ['1', '2']}},
        '8': {'present': [False, False]},
    }


def use_ops(cli, monkeypatch, ops):
    monkeypatch.setattr(cli, 'open', lambda path: io.StringIO(json.dumps(ops)), raising=False)
    monkeypatch.setattr(cli, 'os', SimpleNamespace(path=SimpleNamespace(exists=lambda path: True)))
    return options(ops='ops.json', all_records=True)


def test_diff_ops_refines_full_comparison_and_allows_header_changes(
        cli, diff_inputs, monkeypatch, capsys):
    equalize_headers(diff_inputs)
    _, _, arrays, _ = diff_inputs
    arrays['b'] = {**arrays['a'], 'cat': arrays['a']['cat'].copy()}
    arrays['b']['cat'][1] = 12
    ops = [{'id': 7, 'path': '.v', 'old': 1, 'new': 2}]
    args = use_ops(cli, monkeypatch, ops)
    calls = []

    def deep(a, b, ids):
        calls.append((a, b, ids))
        return {'7': {'class': 'Wall', 'fields_changed': 1, 'changed': {'.v': ['1', '2']}}}

    monkeypatch.setattr(cli, '_deep', deep)
    monkeypatch.setattr(cli, '_allrec',
                        lambda *args: {'only_a': 0, 'only_b': 0, 'differing': {}})
    output = []
    assert cli._diff('a', 'b', args, output.append, forbidden) == 0
    result = json.loads(output.pop())
    assert calls == [('a', 'b', [7])]
    assert result['changed'] == {'7': ['cat']}
    assert result['ops'] == {'requested': 1, 'matched': 1, 'unmatched_changes': [], 'missing_ops': []}
    args.all_records = False
    assert cli._diff('a', 'b', args, output.append, forbidden) == 2
    assert '--ops needs --all-records' in capsys.readouterr().err


@pytest.mark.parametrize('ops_mode', [
    False,
    pytest.param(True, marks=pytest.mark.xfail(
        strict=True, reason='ops ignores records found only in one file')),
])
def test_diff_all_records_detects_unexpected_non_header_record(
        cli, diff_inputs, extract, monkeypatch, ops_mode):
    equalize_headers(diff_inputs)
    records, _ = extract
    records['a'] = {(7, 'Wall'): {'fields': {'v': 1}}, (19, 'Extra'): {'fields': {}}}
    records['b'] = {(7, 'Wall'): {'fields': {'v': 2}}}
    args = (use_ops(cli, monkeypatch, [{'id': 7, 'path': '.v', 'new': 2}])
            if ops_mode else options(all_records=True, allow='7'))
    output = []
    status = cli._diff('a', 'b', args, output.append, forbidden)
    result = json.loads(output[0])
    assert result['all_records']['only_a'] == 1
    # NOTE: In ops mode only_a is displayed but ignored, so actual status is 0.
    assert status == 1


@pytest.mark.parametrize('left, right, equal', [
    (1, '1.0000000005', True), (1, '1.000000002', False),
    (1_000_000, '1000000.0005', True), ('name', "'name'", True),
    ('line\nbreak', r"'line\nbreak'", True), ('same', "'other'", False),
])
def test_same_value_matching(cli, left, right, equal):
    assert cli._same(left, right) is equal


def test_ops_two_way_matching_and_truncation(cli):
    rec = {'fields_changed': 22, 'changed': {
        '.ok': ['1', '2'], '.old': ['1', '2'], '.new': ['1', '2'],
        '.extra': ['0', '1'], **{'.f%d' % i: ['0', '1'] for i in range(16)},
    }}
    ops = [{'id': '7', 'path': '.ok', 'new': 2},
           {'id': 7, 'path': '.old', 'old': 0, 'new': 2},
           {'id': 7, 'path': '.new', 'new': 3},
           {'id': 8, 'path': '.absent', 'new': 1}]
    output = cli._ops({'differing': {'7': rec}}, ops)
    assert output['requested'] == 4
    # NOTE: matched counts requested paths that appear, including wrong values.
    assert output['matched'] == 3
    assert output['missing_ops'] == [{'id': 8, 'path': '.absent'}]
    errors = {item['path']: item['why'] for item in output['unmatched_changes']}
    assert errors['<truncated>'] == '22 fields changed, only 20 listed'
    assert errors['.extra'] == 'not requested'
    assert all(errors[p].startswith('value differs') for p in ('.old', '.new'))
    assert '.ok' not in errors

    # NOTE: A refined deep result can supply 40 paths. The actual cutoff is
    # the number supplied, with no hard-coded limit of 20 in _ops.
    changed = {'.f%d' % i: ['0', '1'] for i in range(40)}
    valid = [{'id': 7, 'path': path, 'old': 0, 'new': 1} for path in changed]
    assert cli._ops({'differing': {'7': {'fields_changed': 40, 'changed': changed}}}, valid) == {
        'requested': 40, 'matched': 40, 'unmatched_changes': [], 'missing_ops': [],
    }


@pytest.mark.xfail(strict=True, reason='ops silently collapses conflicting edits for one path')
def test_ops_conflicting_duplicate_requests_should_fail(cli):
    diff = {'differing': {'7': {'fields_changed': 1, 'changed': {'.v': ['0', '2']}}}}
    requests = [{'id': 7, 'path': '.v', 'new': value} for value in (1, 2)]
    result = cli._ops(diff, requests)
    assert result['missing_ops'] or result['unmatched_changes']


@pytest.mark.xfail(strict=True, reason='float-based comparison accepts a different integer ID')
def test_same_large_integer_ids_should_be_distinct(cli):
    assert not cli._same(2**53, str(2**53 + 1))


@pytest.mark.parametrize('kind, status, expected', [
    ('damage', 1, 'rvt-ballet: cannot read synthetic.rvt: damaged stream'),
    ('memory', 1, 'rvt-ballet: out of memory while reading this file'),
    ('change', 75, 'rvt-ballet: synthetic.rvt changed'),
])
def test_main_error_mapping(cli, monkeypatch, capsys, kind, status, expected):
    args = ['info', 'synthetic.rvt']
    output = []
    say = output.append
    friendly = ModuleType('rvtballet.cli')
    friendly.friendly_error = str
    monkeypatch.setitem(sys.modules, friendly.__name__, friendly)
    monkeypatch.setattr(rvtballet, 'cli', friendly, raising=False)
    errors = {'damage': ValueError('damaged stream'), 'memory': MemoryError(),
              'change': fastquery.FileChanged('synthetic.rvt', 'changed')}

    def run(argv, main, callback):
        assert argv is args and main is cli._main and callback is say
        raise errors[kind]

    monkeypatch.setattr(stable, 'run', run)
    assert cli.main(args, say) == status
    observed = capsys.readouterr()
    if kind == 'change':
        expected = 'rvt-ballet: ' + str(errors[kind])
    assert output == [] and observed.out == '' and observed.err == expected + '\n'


@pytest.mark.parametrize('problem_count, as_json', [(0, False), (35, False), (35, True)])
def test_check_reads_whole_buffer_and_delegates(cli, monkeypatch, problem_count, as_json):
    payload = random.Random(42).randbytes(513)
    path = 'virtual/synthetic.rvt'
    problems = ['problem %d' % i for i in range(problem_count)]
    received = []
    savegate = ModuleType('savegate')
    savegate.adapters = SimpleNamespace(RvtAdapter=lambda: SimpleNamespace(
        source_damage=lambda buf: received.append(buf) or problems))
    monkeypatch.setitem(sys.modules, 'savegate', savegate)
    monkeypatch.setattr(sys, 'path', list(sys.path))
    monkeypatch.setattr(rvtfile, '_paths', lambda: None)

    def read(name, mode):
        assert (name, mode) == (path, 'rb')
        return io.BytesIO(payload)

    monkeypatch.setattr(cli, 'open', read, raising=False)
    ticks = iter((10, 11.25))
    monkeypatch.setattr(cli, 'time', SimpleNamespace(time=lambda: next(ticks)))
    output = []
    assert cli._check(path, options(json=as_json), output.append) == bool(problems)
    assert received == [payload]
    if as_json:
        assert json.loads(output[0]) == {
            'file': 'synthetic.rvt', 'size': 513, 'problems': problems, 'seconds': 1.2,
        }
    elif problems:
        assert output[0].startswith('synthetic.rvt: 35 problem(s)')
        assert output[1:] == ['  ' + problem for problem in problems[:30]]
    else:
        assert output == ['synthetic.rvt: no damage found '
                          '(page ECC, gzip checksums, stream containers checked in 1 s)']


def test_check_missing_save_gate(cli, monkeypatch, capsys):
    monkeypatch.setitem(sys.modules, 'savegate', None)
    monkeypatch.setattr(sys, 'path', list(sys.path))
    monkeypatch.setattr(rvtfile, '_paths', lambda: None)
    monkeypatch.setattr(cli, 'open', forbidden, raising=False)
    # NOTE: Missing dependency has a separate exit status.
    assert cli._check('synthetic.rvt', options(), forbidden) == 2
    assert 'save gate library is not installed' in capsys.readouterr().err


@pytest.mark.xfail(strict=True, reason='JSON cache hits do not verify that the array sidecar exists')
def test_cache_recovers_missing_sidecar(cli, cache_sources, monkeypatch):
    np = pytest.importorskip('numpy')
    path = 'synthetic.rvt'
    arrays = {'id': np.frombuffer(random.Random(43).randbytes(8), dtype=np.uint8)}
    monkeypatch.setattr(fastquery, 'scan', lambda *args, **kw: {'arrays': arrays})
    # Simulate losing the sidecar while leaving a readable cache manifest.
    manifest = Path(cli.cache_file(path))
    manifest.parent.mkdir()
    manifest.write_text('{}', encoding='ascii')
    cli._scan_cached(path)
    assert manifest.with_suffix('.npz').is_file()


@pytest.mark.parametrize('compare', ['_deep', '_allrec'])
@pytest.mark.xfail(strict=True, reason='the leaf representation drops differences after character 12000')
def test_record_comparison_detects_changes_after_repr_limit(cli, extract, compare):
    records, _ = extract
    rng = random.Random(44)
    common = rng.randbytes(12_100).hex()
    for path in ('a', 'b'):
        records[path] = {(7, 'Wall'): {'fields': {'v': common + rng.randbytes(8).hex()}}}
    if compare == '_deep':
        changed = cli._deep('a', 'b', [7])['7']['changed']
    else:
        changed = cli._allrec('a', 'b')['differing']['7']['changed']
    assert '.v' in changed


@pytest.mark.xfail(strict=True, reason='all-records reports reordered equal mappings as differing')
def test_allrec_equal_fields_in_different_order(cli, extract):
    records, _ = extract
    records['a'] = {(7, 'Wall'): {'fields': {'x': 1, 'y': 2}}}
    records['b'] = {(7, 'Wall'): {'fields': {'y': 2, 'x': 1}}}
    assert cli._allrec('a', 'b')['differing'] == {}


def test_record_comparison_limits_actual_behavior(cli, extract):
    records, _ = extract
    common = random.Random(45).randbytes(12_100).hex()
    records['a'] = {(7, 'Wall'): {'fields': {'a': 1, 'v': common + 'a'}}}
    records['b'] = {(7, 'Wall'): {'fields': {'v': common + 'b', 'a': 1}}}
    # NOTE: Deep reports zero changes and all-records lists a differing
    # record with zero changed fields when the flattened values are identical.
    expected = {'class': 'Wall', 'fields_changed': 0, 'changed': {}}
    assert cli._deep('a', 'b', [7]) == {'7': expected}
    assert cli._allrec('a', 'b')['differing'] == {'7': expected}


def test_diff_ops_discards_stale_full_pass_fields(cli, diff_inputs, monkeypatch):
    equalize_headers(diff_inputs)
    args = use_ops(cli, monkeypatch, [{'id': 7, 'path': '.wanted', 'new': 2}])
    monkeypatch.setattr(cli, '_allrec', lambda *args: {
        'only_a': 0, 'only_b': 0, 'differing': {
            '7': {'fields_changed': 1, 'changed': {'.stale': ['0', '1']}},
        },
    })

    def deep(a, b, ids):
        assert ids == [7]
        return {'7': {'present': [False, False]}}

    monkeypatch.setattr(cli, '_deep', deep)
    output = []
    assert cli._diff('a', 'b', args, output.append, forbidden) == 1
    result = json.loads(output[0])
    assert result['all_records']['differing'] == {}
    assert result['ops']['missing_ops'] == [{'id': 7, 'path': '.wanted'}]


def test_main_explicit_trace_and_control_exceptions(cli, monkeypatch):
    def run(*args):
        raise error

    monkeypatch.setattr(stable, 'run', run)
    monkeypatch.setenv('RVT_INFO_TRACE', '1')
    # NOTE: Trace mode bypasses the one-line error handler. CLI termination
    # and interrupts always propagate.
    for error in (ValueError('trace'), KeyboardInterrupt(), SystemExit(2)):
        with pytest.raises(type(error)) as caught:
            cli.main(['info', 'synthetic.rvt'])
        assert caught.value is error


@pytest.mark.xfail(strict=True, reason='counts --by=phase is forwarded as a plain query')
def test_counts_equals_syntax_uses_full_record_grouping(cli, entry, monkeypatch):
    monkeypatch.setattr(cli, 'os', SimpleNamespace(
        environ=cli.os.environ,
        path=SimpleNamespace(abspath=cli.os.path.abspath, getsize=lambda path: 10),
    ))
    monkeypatch.setattr(cli, '_scan_cached', lambda *args: {})
    monkeypatch.setattr(cli, '_by', lambda *args: 0)
    monkeypatch.setattr(fastquery, 'main', lambda *args: 2)
    # NOTE: The router looks for a literal --by token and returns the
    # delegated query's status 2 for the equals syntax.
    assert entry(['counts', 'synthetic.rvt', '--by=phase']) == 0


def test_plain_info_guard_also_reads_raw_bytes(cli, validated, monkeypatch):
    path = 'synthetic.rvt'
    data = random.Random(46).randbytes(4096)
    reads = []
    stamp = SimpleNamespace(st_size=len(data), st_mtime_ns=0, st_ino=1, st_dev=1)

    def pread(fd, size, offset):
        assert fd == 7
        reads.append((size, offset))
        return data[offset:offset + size]

    monkeypatch.setattr(stable, 'os', SimpleNamespace(
        path=SimpleNamespace(isfile=lambda p: p == path),
        environ=stable.os.environ, open=lambda p, flags: 7, O_RDONLY=0,
        fstat=lambda fd: stamp, pread=pread, close=lambda fd: None,
    ))
    monkeypatch.setattr(stable, '_ACTIVE', [])
    monkeypatch.delenv(stable.ENV_OFF, raising=False)
    monkeypatch.delenv(stable.ENV_FULL, raising=False)
    monkeypatch.setattr(stable, 'wait_quiet', lambda *args, **kwargs: None)
    monkeypatch.setattr(stable, 'cfb_check', lambda p: None)
    monkeypatch.setattr(fastquery, 'scan', forbidden)
    monkeypatch.setattr(rvtfile, 'file_info', lambda p: {'partitions': 1})
    output = []
    assert cli.main(['info', path, '--json'], output.append) == 0
    assert json.loads(output[0]) == {'partitions': 1}
    # NOTE: The metadata branch avoids partition decoding, but the guard
    # below the public entry point can read every raw byte of a small file.
    assert reads == [(len(data), 0)] * 2


@pytest.mark.xfail(strict=True, reason='cache does not distinguish a same-size, same-mtime replacement')
def test_cache_distinguishes_same_stamp_replacement(cli, cache_sources):
    stamp, _ = cache_sources
    stamp.st_ino = 100
    before = cli.cache_file('synthetic.rvt')
    stamp.st_ino = 101
    # NOTE: The actual key ignores inode and remains unchanged.
    assert cli.cache_file('synthetic.rvt') != before


@pytest.mark.xfail(strict=True, reason='report keys collapse changed records sharing an element ID')
def test_allrec_keeps_both_changed_classes_for_one_id(cli, extract):
    records, _ = extract
    records['a'] = {(7, cls): {'fields': {'v': 1}} for cls in ('Wall', 'Other')}
    records['b'] = {(7, cls): {'fields': {'v': 2}} for cls in ('Wall', 'Other')}
    result = cli._allrec('a', 'b')
    assert result['records'] == 2
    # NOTE: Both pairs are compared, but one overwrites the other under "7".
    assert len(result['differing']) == 2


def test_diff_text_output(cli, diff_inputs):
    output = []
    assert cli._diff('a', 'b', options(json=False), output.append, forbidden) == 1
    assert output[0] == 'lost 2, new 2, changed 1 (5:cat+owner_view+family+bbox), unexpected 8'
    assert 'category count diffs:' in output[1]
    assert 'sheets equal False | views equal False' in output[1]
    assert "level names changed {'20': ['Before', 'After']}" in output[1]


@pytest.mark.xfail(strict=True, reason='friendly diagnostic preserves embedded newlines')
def test_main_damage_error_stays_on_one_line(cli, monkeypatch, capsys):
    source = Path(rvtballet.__file__).with_name('cli.py')
    spec = importlib.util.spec_from_file_location('rvtballet.cli', source)
    real_cli = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(real_cli)
    monkeypatch.setitem(sys.modules, 'rvtballet.cli', real_cli)
    monkeypatch.setattr(rvtballet, 'cli', real_cli, raising=False)

    def run(*args):
        raise ValueError('damaged stream\nfailed to inflate')

    monkeypatch.setattr(stable, 'run', run)
    assert cli.main(['info', 'synthetic.rvt']) == 1
    # NOTE: The actual diagnostic spans two lines.
    assert len(capsys.readouterr().err.splitlines()) == 1
