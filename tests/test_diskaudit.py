import json, subprocess, sys, pathlib, shutil
import olefile  # noqa
T = pathlib.Path(__file__).parent.parent / 'tools' / 'diskaudit.py'
def _run(d): return subprocess.run([sys.executable, str(T), str(d)], capture_output=True, text=True)
def test_flags_missing_and_unlisted(tmp_path):
    (tmp_path / 'manifest.json').write_text(json.dumps({'families': [{'name': 'a', 'rfa': {'file': 'a.rfa', 'status': 'written'}}]}))
    r = _run(tmp_path); assert r.returncode == 1 and 'missing' in r.stdout
    (tmp_path / 'manifest.json').write_text(json.dumps({'families': []}))
    (tmp_path / 'b.rfa').write_bytes(b'x'); r = _run(tmp_path); assert r.returncode == 1 and 'unlisted' in r.stdout


def _rfa(path, bfi_text):
    import sys as _s
    _s.path.insert(0, str(pathlib.Path(__file__).parent.parent))
    from rvtx import cfbw
    st = {e[0]: b'x' * 600 for e in cfbw.RFA_DIR if e[1] == 2}
    st['BasicFileInfo'] = bfi_text.encode('utf-16le')
    path.write_bytes(cfbw.write_rfa(st, 'Partitions/0'))


def test_host_path_in_basicfileinfo_flagged_and_not_rehashed(tmp_path):
    import hashlib
    for name, text, expect_bad in (('dirty.rfa', 'Worksharing: Not enabled\x00out/all/2024/families/Doors/dirty.rfa', True),
                                   ('clean.rfa', 'Worksharing: Not enabled\x00clean.rfa', False)):
        _rfa(tmp_path / name, text)
    ents = [{'name': n, 'rfa': {'file': n, 'status': 'written', 'sha256': hashlib.sha256((tmp_path / n).read_bytes()).hexdigest(), 'bytes': (tmp_path / n).stat().st_size}} for n in ('dirty.rfa', 'clean.rfa')]
    (tmp_path / 'manifest.json').write_text(json.dumps({'families': ents}))
    r = _run(tmp_path)
    assert r.returncode == 1 and 'host path' in r.stdout and 'dirty.rfa' in r.stdout and 'clean.rfa' not in r.stdout
    R = pathlib.Path(__file__).parent.parent / 'tools' / 'refresh_manifest_sha.py'
    for e in ents: e['rfa']['sha256'] = 'stale'
    (tmp_path / 'manifest.json').write_text(json.dumps({'families': ents}))
    q = subprocess.run([sys.executable, str(R), str(tmp_path)], capture_output=True, text=True)
    m = json.loads((tmp_path / 'manifest.json').read_text())['families']
    assert m[0]['rfa']['sha256'] == 'stale' and m[1]['rfa']['sha256'] != 'stale', q.stdout
