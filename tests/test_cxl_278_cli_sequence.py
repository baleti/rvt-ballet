"""Seeded CLI state transitions using synthetic cache and runtime directories."""
import builtins
import importlib.util
import json
import os
from pathlib import Path
import random
import shlex
import shutil
import sys
from types import SimpleNamespace

import pytest

import rvtballet


@pytest.fixture
def cli(monkeypatch, tmp_path):
    # The source checkout omits the reader, platform, builder and server.
    cache = tmp_path / 'cache'
    reader = SimpleNamespace(CACHE_DIR=str(cache), version='1')
    reader.reader_stamp = lambda: reader.version
    reader.viewer_stamp = lambda: 'viewer'
    for name, stub in {
        'reader': reader,
        'plat': SimpleNamespace(),
        'build': SimpleNamespace(),
        'server': SimpleNamespace(),
    }.items():
        monkeypatch.setattr(rvtballet, name, stub, raising=False)
    monkeypatch.delenv('RVT_BIG_MB', raising=False)
    # Use a fresh module so an earlier test's dependency stubs cannot persist.
    spec = importlib.util.find_spec('rvtballet.cli')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(autouse=True)
def module_containers(cli):
    def sizes():
        return {
            name: len(value)
            for name, value in vars(cli).items()
            if not name.startswith('__') and isinstance(value, (dict, list, set, tuple))
        }
    before = sizes()
    yield
    assert sizes() == before


def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding='ascii')


def source_file(tmp_path, rng):
    source = tmp_path / 'source.bin'
    source.write_bytes(bytes(rng.randrange(256) for _ in range(32)))
    os.utime(source, (100, 100))
    return source


@pytest.mark.parametrize('seed', [278, 279])
def test_cache_selection_sequence(cli, tmp_path, seed):
    rng = random.Random(seed)
    source = source_file(tmp_path, rng)
    root = Path(cli.reader.CACHE_DIR) / 'models'
    entries = {}
    mtime = 100
    for step in range(20):
        action = rng.choice(('publish', 'broken', 'pending', 'foreign',
                             'temp', 'legacy', 'touch', 'reset'))
        slot = rng.randrange(4)
        if action == 'touch':
            mtime += 10
            os.utime(source, (mtime, mtime))
        elif action == 'reset':
            shutil.rmtree(root, ignore_errors=True)
            entries.clear()
        else:
            name = 'source-%s' % slot
            if action == 'temp':
                name += '.tmp'
            directory = root / name
            write_json(directory / 'summary.json', {
                'src': str(source) if action != 'foreign' else str(source) + '.other',
                'size': 32,
                'mtime': None if action == 'legacy' else mtime,
                'built': step,
            })
            write_json(directory / 'meta.json', {
                'phase': 'building' if action == 'pending' else 'done',
            })
            if action == 'broken':
                (directory / 'meta.json').write_bytes(
                    bytes(rng.randrange(128, 256) for _ in range(8))
                )
            # NOTE: best_cached also accepts legacy summaries without an mtime.
            entries[directory] = (step, mtime if action != 'legacy' else None,
                                  action in ('publish', 'legacy'))
        eligible = [(built, str(path)) for path, (built, stamp, done) in entries.items()
                    if done and stamp in (None, mtime)]
        expected = max(eligible)[1] if eligible else None
        assert cli.best_cached(source) == cli.best_cached(source) == expected, (seed, step)


def test_ensure_sequence(cli, tmp_path, monkeypatch):
    rng = random.Random(280)
    source = source_file(tmp_path, rng)
    published = {}
    paths = {}
    conversions = []
    failing = False
    token = None

    def convert(path, out, log):
        conversions.append((path, out))
        if failing:
            write_json(Path(out) / 'meta.json', {'phase': 'building'})
            raise ValueError('synthetic truncated conversion')
        assert not Path(out).exists(), 'previous staging directory survived retry'
        write_json(Path(out) / 'meta.json', {'phase': 'done', 'token': token})

    monkeypatch.setattr(rvtballet.build, 'convert', convert, raising=False)
    for step in range(20):
        action = rng.choice(('ensure', 'force', 'fail', 'reset', 'version'))
        if action == 'reset':
            shutil.rmtree(cli.reader.CACHE_DIR, ignore_errors=True)
            published.clear()
        if action == 'version':
            cli.reader.version = str(rng.randrange(3))
        version = cli.reader.version
        directory = Path(cli.model_dir(source))
        assert paths.setdefault(version, directory) == directory
        assert len(set(paths.values())) == len(paths)

        failing = action == 'fail'
        force = action in ('force', 'fail')
        should_build = force or version not in published
        token = rng.getrandbits(32)
        conversions.clear()
        if failing:
            with pytest.raises(ValueError, match='synthetic truncated'):
                cli.ensure(source, force=True)
            if version not in published:
                assert not directory.exists()
        else:
            assert cli.ensure(source, force=force, log=lambda _: None) == str(directory)
            if should_build:
                published[version] = token
        assert conversions == ([(source, str(directory) + '.tmp')] if should_build else [])
        for key, value in published.items():
            assert json.loads((paths[key] / 'meta.json').read_text()) == {
                'phase': 'done', 'token': value,
            }

        if not failing:
            conversions.clear()
            first_log, second_log = [], []
            assert cli.ensure(source, log=first_log.append) == str(directory)
            assert cli.ensure(source, log=second_log.append) == str(directory)
            assert first_log == second_log == ['cache hit: ' + str(directory)]
            assert not conversions


def test_browser_environment_sequence(cli, tmp_path, monkeypatch):
    rng = random.Random(281)
    runtime = tmp_path / 'runtime'
    hypr = runtime / 'hypr'
    monkeypatch.setenv('XDG_RUNTIME_DIR', str(runtime))
    monkeypatch.delenv('HYPRLAND_INSTANCE_SIGNATURE', raising=False)
    monkeypatch.delenv('RVT_BALLET_CDP', raising=False)
    # Exercise the Linux branch without invoking a browser or a compositor.
    cli.sys = SimpleNamespace(platform='linux')
    cli.shutil = SimpleNamespace(which=lambda name: '/fake/' + name)
    launches = []
    browser = SimpleNamespace(
        app_command=lambda *args, **kwargs: None,
        open_app=lambda url, profile, extra: launches.append(('app', url, profile, extra)),
    )
    cli.plat.browser = browser
    cli.subprocess = SimpleNamespace(
        run=lambda argv, env: launches.append(('hypr', argv, env)),
    )
    sessions = {}
    for step in range(20):
        action = rng.choice(('session', 'incomplete', 'override', 'cdp', 'reset'))
        if action in ('session', 'incomplete'):
            name = 'session-%d' % step
            folder = hypr / name
            folder.mkdir(parents=True)
            if action == 'session':
                (folder / '.socket.sock').touch()
                sessions[name] = step
            os.utime(folder, (step, step))
        elif action == 'override':
            monkeypatch.setenv('HYPRLAND_INSTANCE_SIGNATURE', 'explicit')
        elif action == 'cdp':
            monkeypatch.setenv('RVT_BALLET_CDP', str(rng.randrange(9000, 9999)))
        else:
            shutil.rmtree(runtime, ignore_errors=True)
            sessions.clear()
            monkeypatch.delenv('HYPRLAND_INSTANCE_SIGNATURE', raising=False)
            monkeypatch.delenv('RVT_BALLET_CDP', raising=False)

        env = dict(os.environ)
        expected_env = env.copy()
        if sessions and 'HYPRLAND_INSTANCE_SIGNATURE' not in env:
            expected_env['HYPRLAND_INSTANCE_SIGNATURE'] = max(sessions, key=sessions.get)
        url = 'http://127.0.0.1:1234/'
        profile = str(Path(cli.reader.CACHE_DIR) / 'chromium-profile')
        flags = ['--enable-unsafe-webgpu', '--ignore-gpu-blocklist']
        if 'RVT_BALLET_CDP' in env:
            flags.append('--remote-debugging-port=' + env['RVT_BALLET_CDP'])
        workspace = rng.choice((None, '3'))
        launches.clear()
        for _ in range(2):
            cli.open_browser(url, workspace=workspace)
            assert dict(os.environ) == env
        assert launches[0] == launches[1]
        if workspace:
            kind, argv, passed_env = launches[0]
            assert (kind, argv[:2], passed_env) == ('hypr', ['hyprctl', 'eval'], expected_env)
            # Check the actual shell arguments after unquoting the dispatch string.
            quoted = argv[2].removeprefix('hl.dispatch(hl.dsp.exec_cmd(').removesuffix('))')
            assert shlex.split(json.loads(quoted)) == [
                '[workspace', '3', 'silent]', 'chromium', '--app=' + url,
                '--user-data-dir=' + profile, *flags,
            ]
        else:
            assert launches[0] == ('app', url, profile, flags)


def test_cache_reads_do_not_leak_file_descriptors(cli, tmp_path):
    proc_fds = Path('/proc/self/fd')
    if not sys.platform.startswith('linux') or not proc_fds.is_dir():
        pytest.skip('requires Linux /proc/self/fd')
    rng = random.Random(282)
    source = source_file(tmp_path, rng)
    directory = Path(cli.model_dir(source))
    write_json(directory / 'summary.json', {
        'src': str(source), 'size': 32, 'mtime': 100,
    })
    before = len(os.listdir(proc_fds))
    for step in range(20):
        phase = rng.choice(('done', 'building', 'reset'))
        meta = directory / 'meta.json'
        if phase == 'reset':
            meta.unlink(missing_ok=True)
        else:
            write_json(meta, {'phase': phase, 'stamps': {'reader': '1', 'viewer': 'viewer'}})
        assert cli.best_cached(source) == (str(directory) if phase == 'done' else None)
        assert cli.stale_mark(directory) == ''
        assert len(os.listdir(proc_fds)) == before


@pytest.mark.xfail(strict=True, reason='ensure treats incomplete metadata as a cache hit')
def test_ensure_rebuilds_incomplete_cache(cli, tmp_path, monkeypatch):
    source = source_file(tmp_path, random.Random(283))
    directory = Path(cli.model_dir(source))
    write_json(directory / 'meta.json', {'phase': 'building'})

    def convert(path, out, log):
        write_json(Path(out) / 'meta.json', {'phase': 'done'})

    monkeypatch.setattr(rvtballet.build, 'convert', convert, raising=False)
    result = cli.ensure(source)
    assert json.loads((Path(result) / 'meta.json').read_text())['phase'] == 'done'


@pytest.mark.parametrize('helper', ['best_cached', 'stale_mark'])
@pytest.mark.xfail(strict=True, reason='cache metadata readers do not explicitly close files')
def test_cache_metadata_handles_are_closed(cli, tmp_path, monkeypatch, helper):
    source = source_file(tmp_path, random.Random(284))
    directory = Path(cli.model_dir(source))
    write_json(directory / 'summary.json', {
        'src': str(source), 'size': 32, 'mtime': 100,
    })
    write_json(directory / 'meta.json', {
        'phase': 'done', 'stamps': {'reader': '1', 'viewer': 'viewer'},
    })
    handles = []

    def track_open(*args, **kwargs):
        handle = builtins.open(*args, **kwargs)
        handles.append(handle)
        return handle

    monkeypatch.setattr(cli, 'open', track_open, raising=False)
    try:
        if helper == 'best_cached':
            assert cli.best_cached(source) == str(directory)
        else:
            assert cli.stale_mark(directory) == ''
        assert handles and all(handle.closed for handle in handles)
    finally:
        for handle in handles:
            handle.close()


def test_serve_registry_sequence(cli, tmp_path, capsys):
    rng = random.Random(285)
    root = Path(cli.reader.CACHE_DIR) / 'models'
    published = {}
    calls = []

    class Models:
        def __init__(self):
            self.m = {}

        def add(self, key, directory, label):
            self.m[key] = (directory, label)

    def serve(models, *, port, ready):
        calls.append((port, tuple(models.m.items())))
        ready(port)

    rvtballet.server.Models = Models
    rvtballet.server.serve = serve

    for step in range(20):
        action = rng.choice(('publish', 'remove', 'version', 'reset', 'explicit'))
        name = 'model-%d' % rng.randrange(4)
        if action == 'publish':
            published[name] = cli.reader.version
            write_json(root / name / 'meta.json', {
                'stamps': {'reader': cli.reader.version, 'viewer': 'viewer'},
            })
        elif action == 'remove':
            published.pop(name, None)
            shutil.rmtree(root / name, ignore_errors=True)
        elif action == 'version':
            cli.reader.version = str(step + 2)
        elif action == 'reset':
            published.clear()
            shutil.rmtree(root, ignore_errors=True)

        port = rng.randrange(8000, 9000)
        argv = ['serve', '--port', str(port)]
        if action == 'explicit':
            directory = tmp_path / 'explicit'
            directory.mkdir(exist_ok=True)
            argv.append(str(directory))
            expected = [('explicit', (str(directory), 'explicit'))]
        else:
            expected = []
            for entry, version in sorted(published.items()):
                label = 'model'
                if version != cli.reader.version:
                    label += ' (stale: reader/viewer changed, reopen the .rvt to reconvert)'
                expected.append((entry, (str(root / entry), label)))
        first = expected[0][0] if expected else ''
        calls.clear()
        for _ in range(2):
            assert cli.main(argv) is None
            output = capsys.readouterr()
            assert output.out == 'serving http://127.0.0.1:%d/#%s\n' % (port, first)
            assert output.err == ''
        assert calls == [(port, tuple(expected))] * 2
