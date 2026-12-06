"""Seeded state transitions using synthetic segment bytes and no project files."""

import gzip
import os
import random
import sys
import tempfile
from types import SimpleNamespace

import pytest

from rvtballet import segedit


def random_bytes(rng, length):
    return bytes(rng.randrange(256) for _ in range(length))


def container_sizes():
    return {
        name: len(value)
        for name, value in vars(segedit).items()
        if not name.startswith('__') and isinstance(value, (dict, list, set))
    }


def fd_count():
    return len(os.listdir('/proc/self/fd'))


@pytest.fixture
def scan_sources(monkeypatch):
    rng = random.Random(27609)
    sources = {}
    for path in ('memory-a', 'memory-b', 'memory-damaged'):
        raws = [random_bytes(rng, 40) for _ in range(3)]
        payload = bytearray()
        members = []
        offsets = [0]
        for k, raw in enumerate(raws):
            compressed = bytearray(gzip.compress(raw, mtime=0))
            compressed[:10] = bytes.fromhex('1f8b080000000000000b')
            if path == 'memory-damaged' and k == 1:
                compressed[-8] ^= 1
            start = len(payload)
            payload.extend(compressed)
            members.append((start, len(payload), len(raw), len(compressed) + 8))
            offsets.append(offsets[-1] + len(raw))
        assert len(payload) < 512
        meta = dict(name=path, mem=members, offs=offsets, jlen=offsets[-1],
                    ss=512, chain=[0], size=len(payload), plen=len(payload))
        image = random_bytes(rng, 512) + payload
        sources[path] = bytes(image), meta, raws

    def open_memory_image(path, mode):
        assert mode == 'rb'
        fp = tempfile.TemporaryFile()
        fp.write(sources[path][0])
        fp.flush()
        return fp

    # Keep the actual light reader, pread, gzip verification and scanner.
    monkeypatch.setattr(segedit, 'open', open_memory_image, raising=False)
    monkeypatch.setattr(segedit, '_SCAN', {})
    yield sources
    reader = segedit._SCAN.get('sp')
    if reader is not None:
        reader.fp.close()


def scan_sequence(sources):
    rng = random.Random(27610)
    paths = list(sources)
    # Each call is replayed immediately, including the refused scan.
    plan = [(paths[0], [0, 1]), (paths[2], [1]), (paths[1], []), None]
    for _ in range(16):
        path = rng.choice(paths)
        members = rng.sample(range(3), rng.randrange(4))
        plan.append(None if rng.randrange(5) == 0 else (path, members))
    for step in plan:
        if step is None:
            # Simulate fresh worker state between batches without masking
            # retention after the final scan.
            segedit._SCAN.clear()
            continue
        path, members = step
        _, meta, raws = sources[path]
        sp = SimpleNamespace(path=path, mem=meta['mem'], offs=meta['offs'], meta=lambda: meta)
        patterns = [raws[0][4:7], raws[0][-2:] + raws[1][:2],
                    raws[2][9:12], random_bytes(rng, 5)]
        joined = b''.join(raws)
        expected = {
            p: [i for i in range(len(joined) - len(p) + 1)
                if joined.startswith(p, i)
                and all(j // 40 in members for j in range(i, i + len(p)))]
            for p in patterns
        }
        for _ in range(2):
            if path == 'memory-damaged' and 1 in members:
                with pytest.raises(segedit.Refused, match='CRC/ISIZE/length'):
                    segedit.occurrences_in(sp, members, patterns, workers=1)
            else:
                assert segedit.occurrences_in(sp, members, patterns, workers=1) == expected

    # Guarantee that the last operation after any reset is a real scan.
    path = paths[0]
    _, meta, raws = sources[path]
    sp = SimpleNamespace(path=path, mem=meta['mem'], offs=meta['offs'], meta=lambda: meta)
    assert segedit.occurrences(sp, [raws[0]], workers=1) == {raws[0]: [0]}


def test_scan_sequence_results(scan_sources):
    scan_sequence(scan_sources)


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='occurrences_in leaves a reader in the module global _SCAN')
def test_scan_sequence_module_state(scan_sources):
    before = container_sizes()
    scan_sequence(scan_sources)
    assert container_sizes() == before


@pytest.mark.skipif(sys.platform != 'linux', reason='requires Linux /proc/self/fd')
@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='the last scan keeps its file descriptor open')
def test_scan_sequence_descriptors(scan_sources):
    before = fd_count()
    scan_sequence(scan_sources)
    assert fd_count() == before


def test_edit_journal_sequence():
    rng = random.Random(27611)
    raws = [random_bytes(rng, 12) for _ in range(4)]
    part = SimpleNamespace(offs=list(range(0, 49, 12)), jlen=48,
                           member_raw=raws.__getitem__)
    before = container_sizes()

    def fresh_session():
        session = segedit.Session.__new__(segedit.Session)
        session.sp = part
        session.J = segedit.Joined(part, cache=2)
        session.edits = []
        session.touched = set()
        return session

    # The model queues one fixed-length edit per member. A second edit at
    # that coordinate is a conflict until the session is recreated.
    session = fresh_session()
    replacements = {}
    touched = set()
    actions = ['replace', 'replace', 'inspect', 'reset', 'touch', 'inspect']
    actions += [rng.choice(('replace', 'touch', 'inspect', 'reset')) for _ in range(18)]
    for step, action in enumerate(actions):
        member = 0 if step < 2 else rng.randrange(len(raws))
        offset = member * 12 + 3
        if action == 'reset':
            session = fresh_session()
            replacements.clear()
            touched.clear()
        elif action == 'replace':
            new = random_bytes(rng, 2)
            session._replace(offset, 2, new)
            replacements.setdefault(member, []).append(new)
            touched.add(member)
        elif action == 'touch':
            session.touch(offset, 2)
            touched.add(member)

        assert session.touched == touched
        assert len(session.edits) == sum(map(len, replacements.values()))
        for _ in range(2):
            if any(len(values) > 1 for values in replacements.values()):
                with pytest.raises(segedit.Refused, match='overlapping edits'):
                    session.dirty_raws()
            else:
                expected = {k: raws[k] for k in touched}
                for k, (new,) in replacements.items():
                    expected[k] = raws[k][:3] + new + raws[k][5:]
                assert session.dirty_raws() == expected
            assert len(session.J.c) <= 2
    assert container_sizes() == before


def test_clean_cache_sequence(monkeypatch, tmp_path):
    rng = random.Random(27612)
    keys = [random_bytes(rng, 32).hex() for _ in range(3)]
    fallback = tmp_path / 'xdg' / 'rvtballet' / 'segclean'
    override = tmp_path / 'override'
    monkeypatch.setenv('XDG_CACHE_HOME', str(tmp_path / 'xdg'))
    monkeypatch.delenv('SEGEDIT_CLEAN_DIR', raising=False)
    active = fallback
    model = {fallback: {}, override: {}}
    sizes_before = container_sizes()
    fds_before = fd_count() if sys.platform == 'linux' else None

    actions = ['mark', 'repeat', 'switch', 'lookup', 'error', 'switch']
    actions += [rng.choice(('mark', 'repeat', 'switch', 'lookup', 'error'))
                for _ in range(18)]
    key, why = keys[0], random_bytes(rng, 8).hex()
    for action in actions:
        if action == 'switch':
            active = override if active == fallback else fallback
            monkeypatch.setenv('SEGEDIT_CLEAN_DIR', str(active) if active == override else '')
        elif action == 'error':
            blocker = tmp_path / 'blocked'
            blocker.write_bytes(random_bytes(rng, 1))
            with monkeypatch.context() as env:
                env.setenv('SEGEDIT_CLEAN_DIR', str(blocker))
                with pytest.raises(FileExistsError):
                    segedit.clean_mark(key, why)
        elif action in ('mark', 'repeat'):
            if action == 'mark':
                key, why = rng.choice(keys), random_bytes(rng, 8).hex()
            segedit.clean_mark(key, why)
            model[active][key] = why + '\n'

        for candidate in keys:
            expected = candidate in model[active]
            assert segedit.clean_known(candidate) == expected
            assert segedit.clean_known(candidate) == expected
        for root, entries in model.items():
            actual = {p.name: p.read_text(encoding='ascii') for p in root.glob('*')}
            assert actual == entries

    assert container_sizes() == sizes_before
    if fds_before is not None:
        assert fd_count() == fds_before


def test_year_cache_sequence(monkeypatch):
    rng = random.Random(27613)
    path = 'synthetic-' + random_bytes(rng, 8).hex()
    backing_year = '2024'
    reads = []

    def file_version(request):
        reads.append(request)
        if backing_year is None:
            raise segedit.Refused('missing synthetic version')
        return backing_year

    monkeypatch.setattr(segedit, 'file_version', file_version)
    before = container_sizes()
    sessions = {}
    model = {}
    expected_reads = []
    actions = [('read', 0), ('update', None), ('read', 1), ('read', 0),
               ('reset', 0), ('read', 0)]
    actions += [(rng.choice(('read', 'reset', 'update')), rng.randrange(2))
                for _ in range(18)]
    for action, slot in actions:
        if action == 'update':
            backing_year = rng.choice(('2020', '2024', '2026', None)) if slot is not None else None
        elif action == 'reset':
            sessions.pop(slot, None)
            model.pop(slot, None)
        else:
            if slot not in sessions:
                session = segedit.Session.__new__(segedit.Session)
                session.ctx = SimpleNamespace(path=path)
                sessions[slot] = session
                model[slot] = None if backing_year is None else int(backing_year)
                expected_reads.append(path)
            session = sessions[slot]
            assert session.year() == session.year() == model[slot]
            assert session.fit_allowed() == (model[slot] in (2024, 2025, 2026))
        assert reads == expected_reads
    assert container_sizes() == before


def test_lab_path_sequence(monkeypatch, tmp_path):
    rng = random.Random(27614)
    # Isolate expanduser and sys.path so the developer's labs cannot affect
    # directory discovery or later imports.
    monkeypatch.setenv('HOME', str(tmp_path))
    monkeypatch.setattr(sys, 'path', ['synthetic-import-root'])
    root = tmp_path / 'rvt-research'
    default_edit = root / 'edit-lab'
    default_write = root / 'write-lab'
    alternate = tmp_path / 'alternate'
    missing = tmp_path / 'absent'
    for directory in (default_edit, default_write, alternate):
        directory.mkdir(parents=True)

    options = (None, alternate, missing)
    before = container_sizes()
    model = list(sys.path)
    for step in range(20):
        if step % 5 == 0:
            sys.path[:] = ['synthetic-import-root']
            model[:] = sys.path
        geom = rng.choice((None, '0', 'custom'))
        if geom is None:
            monkeypatch.delenv('RVT_GEOM', raising=False)
        else:
            monkeypatch.setenv('RVT_GEOM', geom)
        selected = []
        for key, default in (('RVTBALLET_EDITLAB', default_edit),
                             ('RVTBALLET_WRITELAB', default_write)):
            choice = rng.choice(options)
            if choice is None:
                monkeypatch.delenv(key, raising=False)
                selected.append(default)
            else:
                monkeypatch.setenv(key, str(choice))
                if choice != missing:
                    selected.append(choice)

        additions = list(dict.fromkeys(str(p) for p in (*selected, root)))
        model = [p for p in reversed(additions) if p not in model] + model
        for _ in range(2):
            segedit._paths()
            assert sys.path == model
            assert os.environ['RVT_GEOM'] == ('1' if geom is None else geom)

    assert container_sizes() == before
