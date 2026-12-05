import json, subprocess, sys, pathlib
T = pathlib.Path(__file__).parent.parent / 'tools' / 'refresh_manifest_sha.py'
def test_non_ole_file_is_not_blessed(tmp_path):
    (tmp_path / 'a.rfa').write_bytes(b'not an ole file')
    (tmp_path / 'manifest.json').write_text(json.dumps({'families': [{'rfa': {'file': 'a.rfa', 'status': 'written', 'sha256': 'old', 'bytes': 1}}]}))
    r = subprocess.run([sys.executable, str(T), str(tmp_path)], capture_output=True, text=True)
    m = json.loads((tmp_path / 'manifest.json').read_text())
    assert 'skipped 1' in r.stdout and m['families'][0]['rfa']['sha256'] == 'old'
