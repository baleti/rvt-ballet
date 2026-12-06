"""Property tests for the transformations owned by the CLI."""

import ast
import importlib.util
import io
import json
import os
from pathlib import Path
import random
import shlex
import shutil
import threading
from types import SimpleNamespace
from urllib.parse import parse_qs, unquote, urlsplit

import pytest

import rvtballet


CASES = 300
SIZES = (0, 1, 7, 8, 9, 127, 128, 255, 256, 511, 512, 513, 1024)
ALPHABET = 'abcXYZ019 /%&=+#?,"\'\\\t\n\u00e9\u03bb\U0001f680'


def sample_size(rng, case):
    if case < len(SIZES):
        return SIZES[case]
    return rng.randrange(1025)


def sample_text(rng, size):
    return ''.join(rng.choices(ALPHABET, k=size))


@pytest.fixture
def cli(monkeypatch, tmp_path):
    def bind(name, **attrs):
        stub = SimpleNamespace(**attrs)
        monkeypatch.setattr(rvtballet, name, stub, raising=False)
        return stub

    bind('reader', CACHE_DIR=str(tmp_path), reader_stamp=lambda: 'reader',
         viewer_stamp=lambda: 'viewer')
    bind('plat', browser=SimpleNamespace(), proc=SimpleNamespace())
    monkeypatch.delenv('RVT_BIG_MB', raising=False)
    # An isolated load avoids retaining dependency stubs in rvtballet.cli.
    source = Path(rvtballet.__file__).with_name('cli.py')
    spec = importlib.util.spec_from_file_location('rvtballet._cxl212_cli', source)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module, bind


def test_normalize_argv_is_idempotent(cli):
    module, _ = cli
    rng = random.Random(21201)
    recognized = module.SUBCOMMANDS + ('-h', '--help', 'help')
    for case in range(CASES):
        tail = [sample_text(rng, rng.randrange(16)) for _ in range(case % 12)]
        if case == 0:
            argv, expected = [], []
        elif case % 3 == 0:
            argv = ['synthetic-' + sample_text(rng, sample_size(rng, case)), *tail]
            expected = ['open', *argv]
        else:
            argv = [recognized[(case - 1 - (case - 1) // 3) % len(recognized)], *tail]
            expected = argv[:]
        original = argv[:]
        for arguments in (argv, tuple(argv), iter(argv)):
            normalized = module.normalize_argv(arguments)
            assert normalized == expected, case
            assert module.normalize_argv(normalized) == normalized, case
        assert argv == original, case


def test_query_prefix_commutes_with_dispatch(cli):
    module, bind = cli
    rng = random.Random(21202)
    calls = []

    def dispatch(backend, argv):
        calls.append((backend, argv))
        return status

    bind('fastquery', main=lambda argv: dispatch('fastquery', argv))
    bind('infocli', main=lambda argv: dispatch('infocli', argv))
    for case in range(CASES):
        command = module.QUERY[case % len(module.QUERY)]
        args = [command, 'synthetic-' + sample_text(rng, sample_size(rng, case))]
        if command == 'counts' and case % 2:
            args += ['--by', 'class']
        args += rng.sample(['--json', '--tsv', '--verbose'], case % 4)
        status = rng.randrange(256)
        backend = 'infocli' if '--by' in args else 'fastquery'
        for prefix in ([], ['query']):
            with pytest.raises(SystemExit) as exc:
                module.main(prefix + args)
            assert exc.value.code == status, case
            assert calls.pop() == (backend, args), case
            assert not calls

    for suffix in ([], ['-h'], ['--help']):
        with pytest.raises(SystemExit):
            module.main(['query', *suffix])
        assert calls.pop() == ('fastquery', ['--help'])


class Models:
    def __init__(self):
        self.m = {}

    def add(self, mid, directory, label, **fields):
        self.m[mid] = dict(dir=directory, label=label, **fields)


def test_open_argv_and_viewer_url_round_trip(cli, monkeypatch, capsys):
    module, bind = cli
    rng = random.Random(21203)
    registered, opened = [], []

    def serve(models, port, ready):
        registered.append((list(models.m.values()), port))
        ready(port or 49152)

    bind('server', Models=Models, serve=serve)
    monkeypatch.setattr(module, 'check_input', lambda path: None)
    monkeypatch.setattr(module, 'open_browser', lambda *args: opened.append(args))
    monkeypatch.setattr(module, 'open', lambda path: io.StringIO('{"phase":"done"}'),
                        raising=False)
    monkeypatch.setattr(module, 'os', SimpleNamespace(path=SimpleNamespace(
        basename=os.path.basename, join=os.path.join,
        exists=lambda path: path.endswith('/meta.json'))))
    for case in range(CASES):
        hide = sample_text(rng, sample_size(rng, case))
        workspace = '-' + str(rng.randrange(100))
        port = (0, 1, 65535)[case] if case < 3 else rng.randrange(65536)
        paths = ['./' + str(i) + ' ' + sample_text(rng, i % 13).replace('/', '_')
                 + '.xrt' for i in range(1 + case % 5)]
        ids = {path: 'model-%d-%d' % (case, i) for i, path in enumerate(paths)}
        monkeypatch.setattr(module, 'model_dir', ids.__getitem__)
        options = ['--force', '--hide=' + hide, '--workspace=' + workspace,
                   '--port=' + str(port)]
        if case % 2:
            options.append('--sheets')
        if case % 3 == 0:
            options.append('--no-browser')
        outcomes = []
        for prefix in ([], ['open']):
            module.main(prefix + paths + options)
            models, requested_port = registered.pop()
            assert [model['src'] for model in models] == paths, case
            assert requested_port == port, case
            output = capsys.readouterr().out
            url = output.removeprefix('serving ').rstrip('\n')
            parts = urlsplit(url)
            assert (parts.scheme, parts.hostname, parts.port, parts.path) == (
                'http', '127.0.0.1', port or 49152, '/'), case
            query = {'sheets': ['1']} if '--sheets' in options else {}
            if hide:
                query['hide'] = [hide]
            assert parse_qs(parts.query, strict_parsing=True) == query, case
            assert unquote(parts.fragment) == ids[paths[0]], case
            if '--no-browser' in options:
                assert not opened
            else:
                assert opened.pop() == (url, workspace), case
            outcomes.append(output)
        assert outcomes[0] == outcomes[1], case


@pytest.mark.xfail(strict=True, reason='viewer fragments are interpolated without URL encoding')
def test_viewer_fragment_preserves_tab(cli, capsys):
    module, bind = cli
    bind('server', Models=Models, serve=lambda models, port, ready: ready(8000))
    module.main(['serve', './model\tname'])
    url = capsys.readouterr().out.removeprefix('serving ').rstrip('\n')
    assert unquote(urlsplit(url).fragment) == 'model\tname'


def test_hyprland_command_round_trip(cli, monkeypatch):
    module, _ = cli
    rng = random.Random(21204)
    invocations = []
    monkeypatch.setattr(module.sys, 'platform', 'linux')
    monkeypatch.setattr(module.shutil, 'which', lambda name: '/synthetic/' + name)
    monkeypatch.setattr(module, 'hypr_env', lambda: {'SYNTHETIC': '1'})
    monkeypatch.setattr(module.subprocess, 'run',
                        lambda argv, env: invocations.append((argv, env)))
    profile = os.path.join(module.reader.CACHE_DIR, 'chromium-profile')
    monkeypatch.setattr(module.plat.browser, 'app_command',
                        lambda url, prof, extra: command, raising=False)
    for case in range(CASES):
        url = 'http://127.0.0.1:8000/#' + sample_text(rng, sample_size(rng, case))
        workspace = str(1 + rng.randrange(100))
        cdp = str(rng.randrange(1, 65536))
        if case % 2:
            monkeypatch.setenv('RVT_BALLET_CDP', cdp)
        else:
            monkeypatch.delenv('RVT_BALLET_CDP', raising=False)
        extra = ['--enable-unsafe-webgpu', '--ignore-gpu-blocklist']
        if case % 2:
            extra.append('--remote-debugging-port=' + cdp)
        fallback = ['chromium', '--app=' + url, '--user-data-dir=' + profile, *extra]
        command = None if case % 3 == 0 else ['browser', url, '', *extra]
        module.open_browser(url, workspace)
        argv, env = invocations.pop()
        assert argv[:2] == ['hyprctl', 'eval'], case
        assert env == {'SYNTHETIC': '1'}, case
        prefix, suffix = 'hl.dispatch(hl.dsp.exec_cmd(', '))'
        assert argv[2].startswith(prefix) and argv[2].endswith(suffix), case
        payload = json.loads(argv[2][len(prefix):-len(suffix)])
        placement = '[workspace %s silent] ' % workspace
        assert payload.startswith(placement), case
        assert shlex.split(payload[len(placement):]) == (command or fallback), case


def mock_source_stats(module, monkeypatch, source, stat):
    path_api = SimpleNamespace(**vars(os.path))
    path_api.getsize = lambda path: stat.size if os.path.abspath(path) == source else os.path.getsize(path)
    path_api.getmtime = lambda path: stat.mtime if os.path.abspath(path) == source else os.path.getmtime(path)
    os_api = SimpleNamespace(**vars(os))
    os_api.path = path_api
    monkeypatch.setattr(module, 'os', os_api)


def test_cache_publication_load_and_reuse(cli, monkeypatch, tmp_path):
    module, bind = cli
    rng = random.Random(21205)
    source = str(tmp_path / 'synthetic.xrt')
    stat = SimpleNamespace()
    mock_source_stats(module, monkeypatch, source, stat)
    conversions = []

    def convert(path, out, log):
        assert path == source
        directory = Path(out)
        assert not directory.exists()
        directory.mkdir(parents=True)
        (directory / 'summary.json').write_text(json.dumps(summary), encoding='ascii')
        (directory / 'meta.json').write_text(json.dumps(meta), encoding='ascii')
        conversions.append(directory)

    bind('build', convert=convert)
    models = tmp_path / 'models'
    monkeypatch.chdir(tmp_path)
    for case in range(CASES):
        stat.size = sample_size(rng, case)
        stat.mtime = 1000 + case
        summary = dict(src=source, size=stat.size, mtime=stat.mtime, built=case,
                       label=sample_text(rng, stat.size))
        meta = dict(phase='done', stamps=dict(reader='reader', viewer='viewer'))
        expected = module.model_dir(source)
        assert module.model_dir('./synthetic.xrt') == expected
        assert module.best_cached(source) is None, case
        assert module.ensure(source, log=lambda message: None) == expected, case
        published = Path(expected)
        staging = conversions.pop()
        assert staging == Path(expected + '.tmp') and not staging.exists(), case
        assert json.loads((published / 'summary.json').read_text()) == summary, case
        assert module.dir_size(expected) == sum(p.stat().st_size for p in published.iterdir())
        assert module.stale_mark(expected) == '', case
        assert module.ensure(source, log=lambda message: None) == expected, case
        assert not conversions
        # A newer staged artifact must never outrank a published conversion.
        staging.mkdir()
        (staging / 'summary.json').write_text(json.dumps(dict(summary, built=case + 1)))
        (staging / 'meta.json').write_text(json.dumps(meta))
        with monkeypatch.context() as patch:
            patch.setattr(module.reader, 'reader_stamp', lambda: 'new-reader')
            assert module.model_dir(source) != expected, case
            assert module.best_cached(source) == expected, case
            assert module.stale_mark(expected).startswith(' (stale:'), case
        assert module.best_cached(source) == expected, case
        assert published.parent == models
        shutil.rmtree(staging)
        if case:
            shutil.rmtree(previous)
        previous = published


@pytest.mark.xfail(strict=True, reason='cache entries without an mtime match any source mtime')
def test_cached_conversion_requires_source_mtime(cli, monkeypatch, tmp_path):
    module, _ = cli
    source = str(tmp_path / 'synthetic.xrt')
    mock_source_stats(module, monkeypatch, source, SimpleNamespace(size=512, mtime=10))
    old = tmp_path / 'models' / 'synthetic-old'
    old.mkdir(parents=True)
    (old / 'summary.json').write_text(json.dumps(dict(src=source, size=512, built=1)))
    (old / 'meta.json').write_text('{"phase":"done"}')
    assert module.best_cached(source) is None


def test_convert_cap_replays_parsed_arguments(cli, monkeypatch):
    module, bind = cli
    rng = random.Random(21206)
    bind('server')
    monkeypatch.setattr(module, 'check_input', lambda path: None)
    monkeypatch.delenv('RVT_CAPPED', raising=False)
    monkeypatch.delenv('RVT_NO_CAP', raising=False)
    calls = []

    def cap(argv, mem_gb, env):
        calls.append((argv, mem_gb, env))
        return SimpleNamespace(wait=lambda: status)

    monkeypatch.setattr(module.plat.proc, 'popen_capped', cap, raising=False)
    for case in range(CASES):
        amount = (0, 1, 1023, 1024, 1025)[case] if case < 5 else rng.randrange(8193)
        unit = ['M', 'm', 'G', 'g', ''][case % 5]
        monkeypatch.setenv('RVT_MEM_CAP', str(amount) + unit)
        status = rng.randrange(256)
        argv = ['convert', './synthetic.xrt']
        if case % 2:
            argv.append('./out-' + sample_text(rng, sample_size(rng, case)))
        argv.append('--force')
        with pytest.raises(SystemExit) as exc:
            module.main(iter(argv))
        assert exc.value.code == status, case
        child, mem_gb, env = calls.pop()
        assert child[1] == '-c' and child[3:] == argv, case
        assert mem_gb == amount / (1024 if unit in ('M', 'm') else 1), case
        assert env['RVT_CAPPED'] == '1', case
        assert 'RVT_CAPPED' not in os.environ, case


def test_convert_error_progress_json_round_trip(cli, monkeypatch, tmp_path, capsys):
    module, bind = cli
    rng = random.Random(21207)
    bind('server')

    def fail(path, out):
        assert path == './synthetic.xrt' and out == str(tmp_path)
        raise error

    bind('build', convert=fail)
    monkeypatch.setenv('RVT_CAPPED', '1')
    monkeypatch.setattr(module, 'check_input', lambda path: None)
    progress = tmp_path / 'progress.json'
    for case in range(CASES):
        message = 'case ' + sample_text(rng, sample_size(rng, case))
        error = ValueError(message)
        with pytest.raises(SystemExit) as exc:
            module.main(['convert', './synthetic.xrt', str(tmp_path), '--force'])
        assert exc.value.code == 1, case
        expected = ('ValueError: ' + message)[:200]
        assert json.loads(progress.read_text()) == {
            'stage': 'error', 'msg': 'Cannot open this file: ' + expected,
            'pct': 0, 'stages': [],
        }, case
        assert capsys.readouterr().err == (
            'rvt-ballet: cannot convert synthetic.xrt: ' + expected + '\n'), case


def test_hypr_environment_discovery_is_idempotent(cli, monkeypatch):
    module, _ = cli
    rng = random.Random(21208)
    root = '/synthetic/hypr'
    files = {}
    environment = {'XDG_RUNTIME_DIR': '/synthetic', 'KEEP': 'original'}
    path_api = SimpleNamespace(join=os.path.join, exists=files.__contains__,
                               getmtime=lambda path: available[os.path.basename(path)])
    monkeypatch.setattr(module, 'os', SimpleNamespace(
        path=path_api, environ=environment, getuid=lambda: 123,
        listdir=lambda path: entries if path == root else pytest.fail(path)))
    for case in range(CASES):
        files.clear()
        entries = ['instance-%02d' % i for i in range(case % 17)]
        rng.shuffle(entries)
        available = {}
        for entry in entries:
            if rng.randrange(3):
                available[entry] = rng.randrange(4)
                files[os.path.join(root, entry, '.socket.sock')] = available[entry]
        if case % 4 == 1:
            environment['HYPRLAND_INSTANCE_SIGNATURE'] = 'explicit'
        elif case % 4 == 2:
            environment['HYPRLAND_INSTANCE_SIGNATURE'] = ''
        else:
            environment.pop('HYPRLAND_INSTANCE_SIGNATURE', None)
        original = environment.copy()
        expected = original.copy()
        if not expected.get('HYPRLAND_INSTANCE_SIGNATURE') and available:
            expected['HYPRLAND_INSTANCE_SIGNATURE'] = max(
                available, key=lambda entry: (available[entry], entry))
        result = module.hypr_env()
        assert result == expected and environment == original, case
        with monkeypatch.context() as patch:
            patch.setattr(module.os, 'environ', result)
            assert module.hypr_env() == result, case


def prepare_from_cache(module, monkeypatch, paths):
    directories = {path: '/synthetic/cache/%d' % i for i, path in enumerate(paths)}
    metadata = {directory + '/meta.json': '{"phase":"done"}'
                for directory in directories.values()}
    metadata.update({directory + '/summary.json': json.dumps({'elements': i})
                     for i, directory in enumerate(directories.values())})
    path_api = SimpleNamespace(**vars(os.path))
    path_api.isfile = directories.__contains__
    path_api.exists = metadata.__contains__
    path_api.isdir = lambda path: False
    monkeypatch.setattr(module, 'os', SimpleNamespace(path=path_api))
    monkeypatch.setattr(module, 'model_dir', directories.__getitem__)
    monkeypatch.setattr(module, 'dir_size', lambda path: 512)
    monkeypatch.setattr(module, 'open', lambda path: io.StringIO(metadata[path]),
                        raising=False)
    module.prepare(paths)


def test_prepare_ready_command_round_trip(cli, monkeypatch, capsys):
    module, _ = cli
    rng = random.Random(21209)
    paths = ['/synthetic/' + str(case) + '-' +
             ''.join(rng.choices('abcdefghijklmnopqrstuvwxyz019-_.',
                                 k=min(sample_size(rng, case), 128))) + '.xrt'
             for case in range(CASES)]
    prepare_from_cache(module, monkeypatch, paths)
    report = capsys.readouterr().out
    commands = [shlex.split(line.removeprefix('READY: '))
                for line in report.splitlines() if line.startswith('READY: ')]
    assert [command[1:] for command in commands] == [[path, '--sheets'] for path in paths]
    assert all(os.path.basename(command[0]) == 'rvt-ballet' for command in commands)
    for case, path in enumerate(paths):
        assert '%s: model cached (0.0 MB, %d elements)' % (os.path.basename(path), case) in report


@pytest.mark.xfail(strict=True, reason='prepare prints a shell command without quoting its path')
def test_prepare_ready_command_preserves_spaces(cli, monkeypatch, capsys):
    module, _ = cli
    path = '/synthetic/with space.xrt'
    prepare_from_cache(module, monkeypatch, [path])
    ready, = [line.removeprefix('READY: ') for line in capsys.readouterr().out.splitlines()
              if line.startswith('READY: ')]
    assert shlex.split(ready)[1:] == [path, '--sheets']


def test_background_conversion_replays_argv_and_publishes(cli, monkeypatch, tmp_path):
    module, bind = cli
    rng = random.Random(21210)
    destination = tmp_path / 'model'
    staging = tmp_path / 'model.tmp'
    registered = []
    bind('server', Models=Models,
         serve=lambda models, port, ready: registered.append(models.m))
    monkeypatch.setattr(module, 'check_input', lambda path: None)
    monkeypatch.setattr(module, 'model_dir', lambda path: str(destination))
    # Run the job to completion without a background thread or real subprocess.
    monkeypatch.setattr(threading, 'Thread',
                        lambda target, daemon: SimpleNamespace(start=target))

    def popen(argv, **streams):
        assert argv[1] == '-c'
        assert child_main_args(argv[2]) == ['convert', source, str(staging)]
        (staging / 'meta.json').write_text(json.dumps(meta), encoding='ascii')
        (staging / 'progress.json').write_text(json.dumps(progress), encoding='ascii')
        return SimpleNamespace(wait=lambda: status)

    monkeypatch.setattr(module.subprocess, 'Popen', popen)
    for case in range(CASES):
        source = './synthetic-' + sample_text(rng, sample_size(rng, case)) + '.xrt'
        status = int(case % 3 != 0)
        meta = {'phase': 'done' if status == 0 else 'building'}
        progress = {'stage': 'error' if case % 3 == 1 else 'working',
                    'msg': sample_text(rng, case % 129)}
        module.main(['open', '--force', '--rebuild', source])
        entry = registered.pop()['model']
        assert entry['src'] == source, case
        if status == 0:
            assert not entry['building'] and entry['dir'] == str(destination), case
            assert not staging.exists(), case
            assert json.loads((destination / 'meta.json').read_text()) == meta, case
            assert json.loads((destination / 'progress.json').read_text()) == progress, case
        else:
            assert entry['building'] and entry['dir'] == str(staging), case
            expected = progress if case % 3 == 1 else {
                'stage': 'error', 'msg': 'conversion failed - see the terminal output',
                'pct': 0, 'stages': [],
            }
            assert json.loads((staging / 'progress.json').read_text()) == expected, case


def child_main_args(source):
    """Read the final main call as syntax, without executing the child script."""
    node = ast.parse(source).body[-1]
    assert node.value.func.id == 'main'
    return ast.literal_eval(node.value.args[0])


@pytest.mark.xfail(strict=True, reason='Hyprland Lua rejects JSON Unicode escape syntax')
def test_hyprland_lua_accepts_unicode_url(cli, monkeypatch):
    module, _ = cli
    calls = []
    monkeypatch.setattr(module.sys, 'platform', 'linux')
    monkeypatch.setattr(module.shutil, 'which', lambda name: '/synthetic/' + name)
    monkeypatch.setattr(module, 'hypr_env', dict)
    monkeypatch.setattr(module.plat.browser, 'app_command',
                        lambda url, prof, extra: ['browser', url], raising=False)
    monkeypatch.setattr(module.subprocess, 'run', lambda argv, env: calls.append(argv))
    module.open_browser('http://127.0.0.1:8000/#caf\u00e9', workspace='1')
    argv, = calls
    # Lua requires braces around the code point in a Unicode escape.
    assert r'\u00e9' not in argv[2]
