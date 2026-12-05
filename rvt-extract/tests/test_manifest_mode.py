import json, os, subprocess, sys
def test_manifest_mode_classes(tmp_path):
    for n, m in (('a', {'outputs': {}}), ('b', {'mode': {'low_memory': True}}), ('c', {'mode': {'low_memory': False}})):
        (tmp_path / n).mkdir(); (tmp_path / n / 'manifest.json').write_text(json.dumps(m))
    (tmp_path / 'd').mkdir(); (tmp_path / 'd' / 'manifest.json').write_text('{broken')
    o = subprocess.run([sys.executable, os.path.join(os.path.dirname(__file__), '..', 'tools', 'manifest_mode.py'), str(tmp_path)], capture_output=True, text=True).stdout
    assert "'pre-fix': 1" in o and "'low-memory': 1" in o and "'normal': 1" in o and 'unreadable 1' in o
