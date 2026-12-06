"""Seeded lifecycle tests for rvtfile using synthetic dependency boundaries."""

import io
import os
import random
import string
import struct
import sys
import time
import types
import weakref
import zipfile

import pytest

import rvtballet
from rvtballet import rvtfile as rv


def shuffled_steps(rng, *actions):
    """Run every action in each round, with a different interleaving."""
    for _ in range(4):
        steps = list(actions)
        rng.shuffle(steps)
        yield from steps


@pytest.fixture(autouse=True)
def unchanged_module_containers():
    def snapshot():
        return {
            name: value.copy() if isinstance(value, dict) else tuple(value)
            for name, value in vars(rv).items()
            if name != '__builtins__' and isinstance(value, (dict, list, tuple, set))
        }

    before = snapshot()
    yield
    assert snapshot() == before


@pytest.mark.parametrize('seed', [284, 285])
def test_reader_environment_sequence(seed, monkeypatch, tmp_path):
    rng = random.Random(seed)
    directories = [str(tmp_path / name) for name in
                   ('reader-a', 'reader-b', 'rvt-research', 'src/rvt-core/python')]
    monkeypatch.setenv('HOME', str(tmp_path))
    monkeypatch.setenv('USERPROFILE', str(tmp_path))
    # Simulate the optional platform import without running its own path setup.
    platform = types.ModuleType('rvtballet.plat')
    monkeypatch.setattr(rvtballet, 'plat', platform, raising=False)
    monkeypatch.setitem(sys.modules, platform.__name__, platform)

    def unavailable_libc(name):
        raise OSError(name)

    monkeypatch.setitem(sys.modules, 'ctypes', types.SimpleNamespace(CDLL=unavailable_libc))
    baseline = list(sys.path)
    monkeypatch.setattr(sys, 'path', baseline.copy())
    # Register both env keys for restoration, even when the module sets them.
    monkeypatch.setenv('RVT_THREADS', '')
    monkeypatch.delenv('RVT_THREADS')
    monkeypatch.setenv('RVT_READER_DIR', '')
    reader = None
    threads = None
    appended = []
    existing = set()
    for action in shuffled_steps(rng, 'reader', 'directory', 'threads', 'clear threads',
                                 'reset paths', 'unset reader'):
        if action == 'reader':
            reader = rng.choice(directories)
            monkeypatch.setenv('RVT_READER_DIR', reader)
        elif action == 'directory':
            directory = rng.choice(directories)
            if directory in existing:
                os.rmdir(directory)
                existing.remove(directory)
            else:
                os.makedirs(directory)
                existing.add(directory)
        elif action == 'threads':
            threads = rng.choice(('', '4', 'invalid'))
            monkeypatch.setenv('RVT_THREADS', threads)
        elif action == 'clear threads':
            threads = None
            monkeypatch.delenv('RVT_THREADS', raising=False)
        elif action == 'reset paths':
            sys.path[:] = baseline
            appended.clear()
        else:
            reader = None
            monkeypatch.delenv('RVT_READER_DIR', raising=False)

        if threads is None:
            threads = '1'
        # NOTE: removing a directory does not remove a previously added path.
        for candidate in (reader, *directories[2:]):
            if candidate in existing and candidate not in appended and candidate not in baseline:
                appended.append(candidate)
        for _ in range(2):
            rv._paths()
            rv._tune()
            rv._trim()
            assert os.environ['RVT_THREADS'] == threads
            assert sys.path == baseline + appended


@pytest.mark.parametrize('seed', [286, 287])
def test_index_lifecycle_sequence(seed, monkeypatch):
    rng = random.Random(seed)
    required = {'id': 'id', 'cat': 'cat', 'owner_view': 'ownerview',
                'family': 'family', 'class_tag': 'tag', 'has_header': 'has_header'}
    paths = ('left', 'right')
    backend = {}
    model = {}
    events = []

    def load(path):
        events.append(('load', path))
        value = backend.get(path)
        if isinstance(value, type):
            raise value(path)
        if value is None:
            raise FileNotFoundError(path)
        return value

    def build(path):
        events.append(('build', path))
        value = candidates[path]
        backend[path] = {required.get(key, key): values for key, values in value.items()}
        return backend[path]

    def row(legacy):
        data = {key: (rng.randrange(1000),) for key in required}
        if not legacy:
            data['cat_resolved'] = (-rng.randrange(1, 1000),)
        return data

    stub = types.ModuleType('rvtballet.elemindex')
    stub.load = load
    stub.build = build
    monkeypatch.setitem(sys.modules, stub.__name__, stub)
    monkeypatch.setattr(rvtballet, 'elemindex', stub, raising=False)

    for action in shuffled_steps(rng, 'reset', 'legacy', 'current', 'stale',
                                 'unexpected', 'build'):
        path = rng.choice(paths)
        candidates = {name: row(legacy=False) for name in paths}
        if action == 'reset':
            backend.clear()
            model.clear()
        elif action in ('legacy', 'current'):
            data = row(legacy=action == 'legacy')
            model[path] = dict(cat_resolved=None, **data) if action == 'legacy' else data
            backend[path] = {required.get(key, key): values for key, values in data.items()}
        elif action in ('stale', 'unexpected'):
            error = OSError if action == 'stale' else ValueError
            backend[path] = model[path] = error

        build_requested = action == 'build'
        name = rng.choice(paths) if action in ('build', 'reset') else path
        for _ in range(2):
            wanted = model.get(name)
            expected_events = [('load', name)]
            if wanted is ValueError:
                with pytest.raises(ValueError, match=name):
                    rv.elements_from_index(name, build=build_requested)
            else:
                if wanted is OSError or wanted is None:
                    wanted = None
                    if build_requested:
                        wanted = model[name] = candidates[name]
                        expected_events.append(('build', name))
                # NOTE: legacy indexes still expose cat_resolved with value None.
                result = rv.elements_from_index(name, build=build_requested)
                assert result == wanted
                if result is not None:
                    result.clear()
            assert events == expected_events
            events.clear()


def project_zip(title):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, 'w') as archive:
        entry = zipfile.ZipInfo('metadata.xml')
        archive.writestr(entry, f'<title>{title}</title>'.encode('ascii'))
    return buffer.getvalue()


class DescriptorLeak(AssertionError):
    pass


@pytest.mark.parametrize('retain_errors', [
    False,
    pytest.param(True, marks=pytest.mark.xfail(
        strict=True, raises=DescriptorLeak,
        reason='file_info leaves the OLE descriptor open in retained error tracebacks',
    )),
], ids=['normal-resources', 'retained-error-descriptors'])
def test_file_info_resource_sequence(retain_errors, monkeypatch):
    proc_fds = '/proc/self/fd'
    has_proc_fds = sys.platform.startswith('linux') and os.path.isdir(proc_fds)
    if retain_errors and not has_proc_fds:
        pytest.skip('descriptor count requires Linux procfs')

    rng = random.Random(288)
    containers = {}
    expected = {}
    handles = []
    failures = []
    paths = ('memory-a', 'memory-b')
    history_stream = 'Global/DocumentIncrementTable'

    class MemoryOle:
        def __init__(self, path):
            if path not in containers:
                raise FileNotFoundError(path)
            self.streams = containers[path]
            # Use a real descriptor to model OleFileIO ownership. All project
            # data is in memory, and no synthetic project path is opened.
            self.handle = open(os.devnull, 'rb')
            handles.append(weakref.ref(self.handle))

        def listdir(self, *, streams):
            assert streams
            return [name.split('/') for name in self.streams]

        def openstream(self, name):
            assert not name.startswith('Partitions/')
            if name not in self.streams:
                raise OSError(name)
            return io.BytesIO(self.streams[name])

        def close(self):
            self.handle.close()

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            self.close()

    def size(path):
        return sum(map(len, containers[path].values()))

    stamp = 1700000000 + rng.randrange(10000)
    monkeypatch.setattr(rv, '_paths', lambda: None)
    monkeypatch.setattr(rv, 'os', types.SimpleNamespace(
        path=types.SimpleNamespace(getsize=size, getmtime=lambda path: stamp)))
    monkeypatch.setitem(sys.modules, 'olefile', types.SimpleNamespace(OleFileIO=MemoryOle))
    monkeypatch.setitem(sys.modules, 'rvtfmt', types.SimpleNamespace(
        inflate_stream=lambda raw: (b'', raw, b'')))

    def publish(path, action):
        title = ''.join(rng.choices(string.ascii_letters, k=12))
        streams = {'BasicFileInfo': f'Build: {title}'.encode('utf-16le')}
        project = {}
        partitions = 0
        if action == 'full':
            project = {'title': title}
            streams['ProjectInformation'] = project_zip(title)
            partitions = rng.randrange(1, 4)
            for number in range(partitions):
                streams[f'Partitions/{number}'] = rng.randbytes(8)
        elif action == 'invalid project':
            streams['ProjectInformation'] = rng.randbytes(8)
        elif action == 'missing header':
            del streams['BasicFileInfo']
        save_time = stamp + rng.randrange(10000)
        history = title.encode('utf-16le')
        if action == 'full':
            history += struct.pack('<IIIII', 0, rng.randrange(10), rng.randrange(10),
                                   0, save_time)
        streams[history_stream] = history
        containers[path] = streams
        expected[path] = {
            'file_size': sum(len(value) for value in streams.values()),
            'info': {'Build': title}, 'project': project, 'editors': [title],
            'partitions': partitions,
            'mtime': time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(stamp)),
        } if action != 'missing header' else None
        if action == 'full':
            saved = time.gmtime(save_time)
            expected[path].update(
                last_saved_by=title,
                last_saved=time.strftime('%Y-%m-%d %H:%M:%S UTC', saved),
                first_saved=time.strftime('%Y-%m-%d', saved),
                save_records=1,
            )

    before = len(os.listdir(proc_fds)) if has_proc_fds else None
    try:
        for action in shuffled_steps(rng, 'full', 'plain', 'invalid project',
                                     'missing header', 'reset'):
            path = rng.choice(paths)
            if action == 'reset':
                containers.clear()
                expected.clear()
            else:
                publish(path, action)
            name = rng.choice(paths) if action == 'reset' else path
            for _ in range(2):
                if name not in expected:
                    with pytest.raises(FileNotFoundError, match=name):
                        rv.file_info(name)
                elif expected[name] is None:
                    # NOTE: a missing BasicFileInfo stream propagates OSError.
                    with pytest.raises(OSError, match='BasicFileInfo') as error:
                        rv.file_info(name)
                    if retain_errors:
                        failures.append(error.value)
                    del error
                else:
                    result = rv.file_info(name)
                    assert result == expected[name]
                    result['info'].clear()
        if has_proc_fds:
            after = len(os.listdir(proc_fds))
            if after != before:
                raise DescriptorLeak(f'descriptor count changed from {before} to {after}')
    finally:
        for ref in handles:
            handle = ref()
            if handle is not None:
                handle.close()
        failures.clear()
