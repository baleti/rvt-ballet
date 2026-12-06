"""Numeric boundaries in infocli, with synthetic inputs and isolated backends."""

import hashlib
import importlib.util
import io
import json
import math
import os
import random
import struct
import sys
from types import SimpleNamespace

import pytest

import rvtballet
from rvtballet import fastquery, rvtfile, stable


EXTREMES = (0, -1, 2**31 - 1, 2**31, 2**32 - 1, 2**32, 2**63)


def around(*limits, extremes=EXTREMES):
    return sorted(set(extremes) | {n + step for n in limits for step in (-1, 0, 1)})


def synthetic_bytes(size):
    return random.Random(279).randbytes(size)


@pytest.fixture
def info(monkeypatch):
    # This source-only checkout omits reader and plat. Load a private module
    # instance so their stubs and the import-time environment cannot leak.
    reader = SimpleNamespace(CACHE_DIR='/synthetic-cache')
    plat = SimpleNamespace(proc=SimpleNamespace())
    monkeypatch.setattr(rvtballet, 'reader', reader, raising=False)
    monkeypatch.setattr(rvtballet, 'plat', plat, raising=False)
    monkeypatch.delenv('RVT_ALLREC_MB', raising=False)
    spec = importlib.util.find_spec('rvtballet.infocli')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    cli = SimpleNamespace(check_input=lambda path: None,
                          friendly_error=lambda ex: str(ex))
    monkeypatch.setattr(rvtballet, 'cli', cli, raising=False)
    return module


@pytest.mark.parametrize('route, threshold', [
    ('check', 150_000_000),
    ('counts', 120_000_000),
    ('diff-first', 120_000_000),
    ('diff-second', 120_000_000),
])
@pytest.mark.parametrize('offset', [-1, 0, 1, *[str(n) for n in EXTREMES]])
def test_decimal_megabyte_gate(info, monkeypatch, capsys, route, threshold, offset):
    cmd = route.split('-')[0]
    argv = [cmd, 'first.rvt']
    if cmd == 'counts':
        argv += ['--by', 'level']
    elif cmd == 'diff':
        argv += ['second.rvt', '--all-records']
    target = 'second.rvt' if route == 'diff-second' else 'first.rvt'
    size = int(offset) if isinstance(offset, str) else threshold + offset
    monkeypatch.delenv('RVT_CHECK_MB', raising=False)
    monkeypatch.delenv('RVT_INFO_MEM_GB', raising=False)
    monkeypatch.setattr(info, 'os', SimpleNamespace(
        environ=os.environ,
        path=SimpleNamespace(basename=os.path.basename,
                             getsize=lambda p: size if p == target else 0),
    ))
    launches = []
    monkeypatch.setattr(info, '_capped', lambda args: launches.append(args) or 37)
    assert info.ALLREC_MB == 120
    status = info._main(argv)
    if size > threshold:
        assert status == 2
        assert launches == []
        assert target in capsys.readouterr().err
        assert 'RVT_CHECK_MB' not in os.environ  # default is read locally
        assert 'RVT_INFO_MEM_GB' not in os.environ
    else:
        assert status == 37
        assert launches == [argv]
        assert os.environ['RVT_INFO_MEM_GB'] == '3.5'
        monkeypatch.delenv('RVT_INFO_MEM_GB')


@pytest.mark.parametrize('size', [-1, 0])
def test_small_reported_size_reaches_cap(info, monkeypatch, size):
    monkeypatch.setenv('RVT_INFO_MEM_GB', '2.5')
    monkeypatch.setenv('RVT_CHECK_MB', '150')
    monkeypatch.setattr(info, 'os', SimpleNamespace(
        environ=os.environ, path=SimpleNamespace(getsize=lambda path: size)))
    monkeypatch.setattr(info, '_capped', lambda argv: 0)
    assert info._main(['check', 'synthetic.rvt']) == 0
    assert os.environ['RVT_INFO_MEM_GB'] == '2.5'


@pytest.mark.parametrize('gb', [None, *around(0.9, 3.5)])
def test_capped_memory_forwarding(info, monkeypatch, gb):
    for name in ('RVT_CAPPED', 'RVT_NO_CAP', 'RVT_Q_MEM_GB', 'RVT_INFO_MEM_GB'):
        monkeypatch.delenv(name, raising=False)
    if gb is not None:
        monkeypatch.setenv('RVT_INFO_MEM_GB', str(gb))
    expected = 0.9 if gb is None else float(gb)
    seen = []

    def fake_child(cmd, *, mem_gb, env):
        seen.append(cmd[-2:])
        assert mem_gb == expected
        assert env['RVT_Q_MEM_GB'] == str(expected)
        assert env['RVT_CAPPED'] == '1'
        return SimpleNamespace(wait=lambda: 0)

    monkeypatch.setattr(info.plat.proc, 'popen_capped', fake_child, raising=False)
    assert info._capped(['info', 'synthetic.rvt']) == 0
    assert seen == [['info', 'synthetic.rvt']]


@pytest.mark.parametrize('switch', ['RVT_CAPPED', 'RVT_NO_CAP'])
@pytest.mark.parametrize('value', ['0', '1', '2', '-1'])
def test_cap_switch_is_presence_of_nonempty_value(info, monkeypatch, switch, value):
    monkeypatch.setenv(switch, value)
    # NOTE: The docstring says False for the child. The sentinel is None.
    assert info._capped([]) is None


@pytest.mark.parametrize('size', around(1_000_000, 120_000_000, 150_000_000))
def test_cache_key_preserves_full_size(info, monkeypatch, size):
    code = synthetic_bytes(24)
    path = '/synthetic.rvt'
    mtime = 123.25
    monkeypatch.setattr(info, 'os', SimpleNamespace(
        path=os.path, stat=lambda p: SimpleNamespace(st_size=size, st_mtime=mtime)))
    monkeypatch.setattr(info, 'open', lambda p, mode: io.BytesIO(code), raising=False)
    code_id = hashlib.md5(code * 3).hexdigest()[:8]
    cache_id = hashlib.md5(f'{path}|{size}|{mtime}|fq1|{code_id}'.encode()).hexdigest()[:16]
    assert info.cache_file(path) == f'/synthetic-cache/info-{cache_id}.json'


@pytest.mark.parametrize('limit', around(1, 60, 64, 100_000, 1_000_000))
def test_walk_explicit_limits(info, limit):
    out = {}
    info._walk([10, 20, 30], '', out, limit)
    assert out == {f'[{i}]': str(v) for i, v in enumerate([10, 20, 30])
                   if i < limit}


@pytest.mark.parametrize('boundary', [60, 100_000, 1_000_000])
@pytest.mark.parametrize('offset', [-1, 0, 1])
def test_walk_stops_at_effective_limit(info, boundary, offset):
    class SizedOutput(dict):
        def __len__(self):
            return boundary + offset

    out = SizedOutput()
    if boundary == 60:
        info._walk({'field': 123}, '', out)
    else:
        info._walk({'field': 123}, '', out, boundary)
    assert dict(out) == ({'.field': '123'} if offset < 0 else {})


@pytest.mark.parametrize('length', around(64, extremes=(0, 1, 2)))
@pytest.mark.parametrize('sequence', [list, tuple])
def test_walk_sequence_cutover(info, length, sequence):
    values = sequence(range(length))
    out = {}
    info._walk(values, '.seq', out, 100)
    expected = ({f'.seq[{i}]': str(i) for i in range(length)}
                if length <= 64 else {'.seq': repr(values)})
    assert out == expected


@pytest.mark.parametrize('length', [11999, 12000, 12001])
def test_walk_repr_cutover(info, length):
    value = synthetic_bytes((length + 1) // 2).hex()[:length - 2]
    out = {}
    info._walk(value, '.payload', out)
    assert len(repr(value)) == length
    assert out == {'.payload': repr(value)[:12000]}


def decoder(monkeypatch, extract):
    monkeypatch.setattr(rvtfile, '_tune', lambda: None)
    monkeypatch.setattr(rvtfile, '_paths', lambda: None)
    monkeypatch.setitem(sys.modules, 'rvt_fast', SimpleNamespace(extract=extract))


@pytest.mark.parametrize('count', around(40, extremes=(0, 1, 2)))
@pytest.mark.parametrize('eid', around(0, 1, -2**31, 2**31, 2**32, 2**63))
def test_deep_change_count_and_display_limit(info, monkeypatch, count, eid):
    def extract(path, *, only_ids, want_all):
        assert only_ids == [eid] and want_all is True
        fields = {f'f{i:02d}': int(path == 'after') for i in range(count)}
        return {'recs': {(eid, 'Synthetic'): {'fields': fields}}}

    decoder(monkeypatch, extract)
    result = info._deep('before', 'after', [eid])
    # NOTE: The docstring describes only_a/only_b and a changed-path count.
    # The actual keys are fields_changed and changed, with both sides per path.
    assert result == {str(eid): {
        'class': 'Synthetic', 'fields_changed': count,
        'changed': {f'.f{i:02d}': ['0', '1'] for i in range(min(40, count))},
    }}


@pytest.mark.parametrize('count', around(20, extremes=(0, 1, 2)))
def test_all_records_limit_and_ops_truncation(info, monkeypatch, count):
    def extract(path, *, want_all):
        assert want_all is True
        return {'recs': {(1, 'Synthetic'): {'fields': {
            f'f{i:02d}': int(path == 'after') for i in range(count)
        }}}}

    decoder(monkeypatch, extract)
    result = info._allrec('before', 'after')
    changes = {f'.f{i:02d}': ['0', '1'] for i in range(min(20, count))}
    assert result == {'records': 1, 'only_a': 0, 'only_b': 0, 'differing': (
        {'1': {'class': 'Synthetic', 'fields_changed': count, 'changed': changes}}
        if count else {}
    )}
    ops = [{'id': 1, 'path': path, 'old': 0, 'new': 1} for path in changes]
    verdict = info._ops(result, ops)
    assert verdict['requested'] == verdict['matched'] == min(20, count)
    assert verdict['missing_ops'] == []
    assert verdict['unmatched_changes'] == ([
        {'id': 1, 'path': '<truncated>', 'why': '21 fields changed, only 20 listed'}
    ] if count == 21 else [])


@pytest.mark.parametrize('reported', around(1))
def test_ops_change_count_comparison(info, reported):
    result = {'differing': {'0': {'fields_changed': reported, 'changed': {'.x': [0, 1]}}}}
    report = info._ops(result, [{'id': 0, 'path': '.x', 'new': 1}])
    assert report['missing_ops'] == []
    assert report['matched'] == report['requested'] == 1
    assert [r['path'] for r in report['unmatched_changes']] == (
        ['<truncated>'] if reported > 1 else [])


@pytest.mark.parametrize('raw', [n for n in around(-2**31, -1, 0, 2**31, 2**32, 2**63, 2**64 - 1)
                                 if n < 2**64])
@pytest.mark.parametrize('by', ['level', 'phase'])
@pytest.mark.parametrize('known', [False, True])
def test_by_signed_id_bounds(info, monkeypatch, raw, by, known):
    signed = raw - 2**64 if raw >= 2**63 else raw
    field = {'level': 'm_assocLevelId', 'phase': 'm_createdPhaseId'}[by]
    recs = {(101, 'Synthetic'): {'fields': {field: raw}},
            (101, 'Duplicate'): {'fields': {field: 999}}}
    levels = []
    if known and signed not in (-1, 0):
        levels.append({'id': signed, 'name': 'named'})
        if by == 'phase':
            recs[signed, 'ProjectPhase'] = {'fields': {'m_name': 'named', field: raw}}
    decoder(monkeypatch, lambda p, want_all: {'recs': recs})
    lines = []
    assert info._by('synthetic.rvt', {'levels': levels},
                    SimpleNamespace(by=by, json=True), lines.append) == 0
    if signed == -1:
        label = 'none'
    elif levels:
        label = 'named'
    elif signed < -2**31 or signed > 2**31 - 1:
        label = 'implausible'
    else:
        label = f'id {signed}'
    assert json.loads(lines[0]) == {label: 2 if by == 'phase' and levels else 1}


@pytest.mark.parametrize('x', around(0, 1, -1))
def test_same_numeric_tolerance(info, x):
    # Binary64 rounding changes the actual distance after adding the tolerance.
    tolerance = max(1, abs(x)) / 1_000_000_000
    boundary = float(x) + tolerance
    for y in (math.nextafter(boundary, -math.inf), boundary,
              math.nextafter(boundary, math.inf)):
        expected = abs(float(x) - y) <= 1e-9 * max(1, abs(x))
        assert info._same(x, y) is expected


@pytest.mark.parametrize('delta, expected', [
    (math.nextafter(1e-9, 0), True),
    (1e-9, True),
    (math.nextafter(1e-9, math.inf), False),
])
def test_same_absolute_cutoff(info, delta, expected):
    assert info._same(0, delta) is expected


@pytest.mark.xfail(strict=True, reason='adjacent large integer values match as the same edit')
@pytest.mark.parametrize('value', [2**31, 2**32, 2**63])
def test_ops_rejects_wrong_integer_value(info, value):
    result = {'differing': {'1': {'fields_changed': 1, 'changed': {'.id': ['0', str(value)]}}}}
    verdict = info._ops(result, [{'id': 1, 'path': '.id', 'new': value + 1}])
    assert len(verdict['unmatched_changes']) == 1


@pytest.mark.parametrize('count', around(12, extremes=(0, 1, 2)))
@pytest.mark.parametrize('size', around(1_000_000))
def test_info_editor_preview_and_size_units(info, monkeypatch, count, size):
    editors = [f'editor{i}' for i in range(count)]
    monkeypatch.setattr(rvtfile, 'file_info', lambda path: {
        'editors': editors, 'file_size': size, 'partitions': size,
        'info': {}, 'project': {'Name': 'Synthetic'}, 'mtime': 'test',
    })
    monkeypatch.setattr(info, '_capped', lambda argv: None)
    out = []
    assert info._main(['info', 'synthetic.rvt'], out.append) == 0
    assert out[0] == f'synthetic.rvt: {size / 1_000_000:.1f} MB, {size} partitions'
    assert [line for line in out if 'Editors' in line] == (
        ['  Editors (increment table): ' + ', '.join(editors[:12])] if count else [])
    assert '  Name             Synthetic' in out


@pytest.mark.parametrize('feet', [None, *around(0, 0.3048, 1, 3)])
def test_feet_formatting(info, feet):
    expected = '' if feet is None else f'{feet:.3f} ft ({feet * 3048 / 10000:.3f} m)'
    assert info._fmt_ft(feet) == expected


@pytest.mark.parametrize('count', around(30, extremes=(0, 1, 2)))
@pytest.mark.parametrize('json_mode', [False, True])
def test_check_problem_preview(info, monkeypatch, count, json_mode):
    buf = synthetic_bytes(33)
    errors = [f'problem {i}' for i in range(count)]

    def damage(data):
        assert data == buf
        return errors

    monkeypatch.setattr(rvtfile, '_paths', lambda: None)
    monkeypatch.setattr(sys, 'path', [*sys.path, os.path.expanduser('~/src/savegate')])
    monkeypatch.setitem(sys.modules, 'savegate', SimpleNamespace(adapters=SimpleNamespace(
        RvtAdapter=lambda: SimpleNamespace(source_damage=damage))))
    monkeypatch.setattr(info, 'open', lambda path, mode: io.BytesIO(buf), raising=False)
    ticks = iter([10, 11.25])
    monkeypatch.setattr(info, 'time', SimpleNamespace(time=lambda: next(ticks)))
    out = []
    assert info._check('synthetic.rvt', SimpleNamespace(json=json_mode),
                       out.append) == int(bool(errors))
    if json_mode:
        assert json.loads(out[0]) == {
            'file': 'synthetic.rvt', 'size': 33, 'problems': errors, 'seconds': 1.2,
        }
    elif errors:
        assert out[0].startswith(f'synthetic.rvt: {count} problem(s)')
        assert out[1:] == ['  ' + err for err in errors[:30]]
    else:
        assert out == ['synthetic.rvt: no damage found (page ECC, gzip checksums, '
                       'stream containers checked in 1 s)']


@pytest.mark.parametrize('error, code', [
    (struct.error('short synthetic buffer'), 1),
    (OverflowError('synthetic native bound'), 1),
    (MemoryError(), 1),
    (fastquery.FileChanged('synthetic.rvt', 'changed'), 75),
])
def test_main_translates_backend_failures(info, monkeypatch, capsys, error, code):
    monkeypatch.delenv('RVT_INFO_TRACE', raising=False)

    def fail(argv, entry, say):
        raise error

    monkeypatch.setattr(stable, 'run', fail)
    assert info.main(['info', 'synthetic.rvt']) == code
    diagnostic, = capsys.readouterr().err.splitlines()
    assert diagnostic.startswith('rvt-ballet: ')
    assert ('out of memory' if isinstance(error, MemoryError) else str(error)) in diagnostic


@pytest.mark.parametrize('count', around(8, extremes=(0, 1, 2)))
@pytest.mark.parametrize('base', [0, -1, 2**31 - 1, 2**31, 2**32 - 1, 2**32, 2**63])
def test_diff_preview_and_allowed_ids(info, monkeypatch, count, base):
    np = pytest.importorskip('numpy')
    ids = [base + i for i in range(count)]
    headers = {'id': ids, 'cat': [0] * count, 'owner_view': [0] * count,
               'family': [0] * count, 'bbox': [np.array([np.nan])] * count}
    after = dict(headers, cat=[1] * count)
    monkeypatch.setattr(info, '_elements', lambda p: headers if p == 'before' else after)
    monkeypatch.setattr(info, '_scan_cached', lambda p, refresh, log: {
        'counts': {}, 'levels': [], 'sheets': [], 'views': [],
    })
    args = SimpleNamespace(refresh=False, allow='', ops=None, json=False,
                           all_records=False, deep='')
    out = []
    assert info._diff('before', 'after', args, out.append, None) == int(bool(count))
    preview = ', '.join(f'{eid}:cat' for eid in ids[:8])
    assert out[0] == f'lost 0, new 0, changed {count} ({preview}), unexpected {count}'
    args.allow = ','.join(map(str, ids))
    args.json = True
    out.clear()
    assert info._diff('before', 'after', args, out.append, None) == 0
    assert json.loads(out[0])['changed'] == {str(eid): ['cat'] for eid in ids}
    assert json.loads(out[0])['unexpected'] == 0


@pytest.mark.xfail(strict=True, reason='all-record diff drops changes beyond the repr cutoff')
def test_all_records_keeps_changes_after_repr_cutoff(info, monkeypatch):
    prefix = synthetic_bytes(6000).hex()

    def extract(path, *, want_all):
        return {'recs': {(1, 'Synthetic'): {'fields': {
            'value': prefix + ('a' if path == 'before' else 'b'),
        }}}}

    decoder(monkeypatch, extract)
    assert info._allrec('before', 'after')['differing']['1']['fields_changed'] == 1


@pytest.mark.parametrize('count', around(1, extremes=(0, 1, 2)))
def test_main_diagnostic_uses_arg_count(info, monkeypatch, capsys, count):
    monkeypatch.delenv('RVT_INFO_TRACE', raising=False)

    def fail(*args):
        raise OverflowError('boundary')

    monkeypatch.setattr(stable, 'run', fail)
    assert info.main(['synthetic.rvt'] * count) == 1
    name = 'synthetic.rvt' if count == 2 else 'file'
    assert capsys.readouterr().err == f'rvt-ballet: cannot read {name}: boundary\n'


@pytest.mark.parametrize('mb', around(0, 1, 120, 150))
@pytest.mark.parametrize('route', ['check', 'counts', 'diff'])
@pytest.mark.parametrize('step', [-1, 0, 1])
def test_configured_size_gates(info, monkeypatch, capsys, mb, route, step):
    env = {'RVT_CHECK_MB': str(mb)}
    monkeypatch.setattr(info, 'ALLREC_MB', float(mb))
    # Use a positive constant-sized input for widely out-of-range limits.
    size = mb * 1_000_000 + step if 0 <= mb <= 150 else 1
    monkeypatch.setattr(info, 'os', SimpleNamespace(
        environ=env, path=SimpleNamespace(basename=os.path.basename,
                                        getsize=lambda path: size)))
    monkeypatch.setattr(info, '_capped', lambda argv: 0)
    extra = {'check': [], 'counts': ['--by', 'phase'],
             'diff': ['other.rvt', '--all-records']}[route]
    refused = size > mb * 1_000_000
    assert info._main([route, 'synthetic.rvt', *extra]) == (2 if refused else 0)
    assert bool(capsys.readouterr().err) is refused


@pytest.mark.parametrize('route, limit', [('deep', 100_000), ('allrec', 1_000_000)])
@pytest.mark.parametrize('offset', [-1, 0, 1])
def test_decoder_comparison_uses_its_walk_budget(info, monkeypatch, route, limit, offset):
    class SizedOutput(dict):
        def __len__(self):
            return limit + offset

    walk = info._walk

    def probe(value, path, out, lim):
        assert lim == limit
        if isinstance(value, dict):
            probe_out = SizedOutput(out)
            walk(value, path, probe_out, lim)
            out.update(probe_out)
        else:
            walk(value, path, out, lim)

    monkeypatch.setattr(info, '_walk', probe)

    def extract(path, **kwargs):
        return {'recs': {(1, 'Synthetic'): {'fields': {'x': path}}}}

    decoder(monkeypatch, extract)
    if route == 'deep':
        change = info._deep('before', 'after', [1])['1']
    else:
        change = info._allrec('before', 'after')['differing']['1']
    assert change['fields_changed'] == int(offset < 0)


@pytest.mark.parametrize('pid', around(0, 1, 5, 8, 16))
@pytest.mark.parametrize('refresh', [False, True])
def test_cache_roundtrip_uses_matching_paths(info, monkeypatch, pid, refresh):
    np = pytest.importorskip('numpy')
    fn = '/synthetic-cache/info-0123456789abcdef.json'
    storage = {}
    moved = []

    def open_cache(path, mode='r'):
        if mode == 'w':
            storage[path] = io.StringIO()
            return storage[path]
        return storage[path]

    def replace(src, dst):
        moved.append((src, dst))
        storage[dst] = storage.pop(src)
        storage[dst].seek(0)

    save, load = np.savez_compressed, np.load

    def save_cache(path, **arrays):
        storage[path] = io.BytesIO()
        save(storage[path], **arrays)

    from unittest.mock import patch

    monkeypatch.setattr(info, 'cache_file', lambda path: fn)
    monkeypatch.setattr(info, 'open', open_cache, raising=False)
    monkeypatch.setattr(info, 'os', SimpleNamespace(
        getpid=lambda: pid, makedirs=lambda path, exist_ok: None,
        path=SimpleNamespace(exists=storage.__contains__), replace=replace))
    samples = np.frombuffer(synthetic_bytes(16), dtype='uint8')
    scans = []

    def scan(path, *, log, want_elements):
        assert want_elements is True
        scans.append(path)
        return {'arrays': {'id': samples}, 'counts': {'Synthetic': len(samples)}}

    monkeypatch.setattr(fastquery, 'scan', scan)
    path = 'synthetic.rvt'
    expected = {'counts': {'Synthetic': 16}}
    npz = fn.removesuffix('.json') + '.npz'
    with patch.object(np, 'savez_compressed', save_cache), patch.object(
        np, 'load', lambda p: load(storage[p])
    ):
        assert info._scan_cached(path) == expected
        assert info._scan_cached(path, refresh=refresh) == expected
        with info._elements(path) as elements:
            assert elements['id'].tolist() == samples.tolist()
    assert scans == [path] * (2 if refresh else 1)
    assert moved == [(f'{npz}.{pid}.tmp.npz', npz), (f'{fn}.{pid}.tmp', fn)] * len(scans)
    assert set(storage) == {fn, npz}


@pytest.mark.parametrize('value', around(0))
def test_info_limit_parses_as_integer(info, monkeypatch, value):
    out = []
    monkeypatch.setattr(info, '_capped', lambda argv: None)
    monkeypatch.setattr(rvtfile, 'file_info', lambda path: {'file_size': 0})
    assert info._main(['info', 'synthetic.rvt', '--json', '--limit', str(value)],
                      out.append) == 0
    # NOTE: The fallback parser accepts --limit, and header-only info ignores it.
    assert out == ['{\n "file_size": 0\n}']


@pytest.mark.xfail(strict=True, reason='ops mode ignores records present on only one side')
@pytest.mark.parametrize('side', ['only_a', 'only_b'])
def test_diff_ops_rejects_one_sided_record(info, monkeypatch, side):
    pytest.importorskip('numpy')
    monkeypatch.setattr(info, 'os', SimpleNamespace(
        path=SimpleNamespace(exists=lambda path: True)))
    monkeypatch.setattr(info, 'open', lambda path: io.StringIO('[]'), raising=False)
    monkeypatch.setattr(info, '_elements', lambda p: {'id': []})
    monkeypatch.setattr(info, '_scan_cached', lambda *args: {
        'counts': {}, 'levels': [], 'sheets': [], 'views': [],
    })
    def extract(path, *, want_all):
        present = path == ('before' if side == 'only_a' else 'after')
        return {'recs': {(7, 'Synthetic'): {'fields': {}}} if present else {}}

    decoder(monkeypatch, extract)
    args = SimpleNamespace(refresh=False, allow='', ops='ops.json', json=True,
                           all_records=True, deep='')
    out = []
    status = info._diff('before', 'after', args, out.append, None)
    assert json.loads(out[-1])['all_records'][side] == 1
    assert status == 1


@pytest.mark.parametrize('count', [0, 1, 2, 3])
@pytest.mark.parametrize('allowed', [False, True])
def test_diff_structural_comparisons(info, monkeypatch, count, allowed):
    pytest.importorskip('numpy')
    empty = {'counts': {}, 'levels': [], 'sheets': [], 'views': []}
    after = dict(empty)
    if count >= 1:
        after['levels'] = [{'id': 2**63, 'name': 'large id'}]
    if count >= 2:
        after['sheets'] = ['added sheet']
    if count >= 3:
        after['views'] = ['added view']
    monkeypatch.setattr(info, '_elements', lambda p: {'id': []})
    monkeypatch.setattr(info, '_scan_cached',
                        lambda p, refresh, log: empty if p == 'before' else after)
    args = SimpleNamespace(refresh=False, allow=str(2**63) if allowed else '',
                           ops=None, json=True, all_records=False, deep='')
    out = []
    expected = count - int(bool(count) and allowed)
    assert info._diff('before', 'after', args, out.append, None) == int(expected > 0)
    result = json.loads(out[0])
    assert result['unexpected'] == expected
    assert result['sheets_equal'] == (count < 2)
    assert result['views_equal'] == (count < 3)
    assert result['level_names_changed'] == (
        {str(2**63): [None, 'large id']} if count else {})


@pytest.mark.parametrize('elapsed, rounded', [(0.049, 0.0), (0.05, 0.1), (0.051, 0.1),
                                            (0.9, 0.9), (1.0, 1.0), (1.1, 1.1)])
def test_check_elapsed_precision(info, monkeypatch, elapsed, rounded):
    monkeypatch.setattr(rvtfile, '_paths', lambda: None)
    monkeypatch.setattr(sys, 'path', [*sys.path, os.path.expanduser('~/src/savegate')])
    monkeypatch.setitem(sys.modules, 'savegate', SimpleNamespace(adapters=SimpleNamespace(
        RvtAdapter=lambda: SimpleNamespace(source_damage=lambda data: []))))
    monkeypatch.setattr(info, 'open', lambda path, mode: io.BytesIO(synthetic_bytes(1)),
                        raising=False)
    ticks = iter([0, elapsed])
    monkeypatch.setattr(info, 'time', SimpleNamespace(time=lambda: next(ticks)))
    out = []
    assert info._check('synthetic.rvt', SimpleNamespace(json=True), out.append) == 0
    assert json.loads(out[0])['seconds'] == rounded
