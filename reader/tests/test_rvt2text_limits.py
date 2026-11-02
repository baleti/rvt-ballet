"""rvt2text --timeout / --max-mem: exit 4 with empty stdout on timeout; no partial output.
Uses an Autodesk sample (skipped if absent)."""
import os, subprocess, sys, pytest
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SAMPLE = os.path.expanduser('~/rvt-samples/2012_1_Apply_Geometry_(Finish).rvt')
pytestmark = pytest.mark.skipif(not os.path.exists(SAMPLE), reason='no sample')

def run(*a):
    return subprocess.run([sys.executable, os.path.join(HERE, 'rvt2text.py'), *a], capture_output=True, text=True, timeout=300, env=dict(os.environ, RVT_NOCACHE='1'))

def test_timeout_exit4_empty_stdout():
    r = run('--timeout=0.05', SAMPLE)
    assert r.returncode == 4 and r.stdout == '' and 'timeout' in r.stderr

def test_generous_timeout_ok():
    r = run('--timeout=250', SAMPLE)
    assert r.returncode in (0, 3) and r.stdout

def test_corrupt_exit4_missing_exit1(tmp_path):
    bad = tmp_path / 'bad.rvt'; bad.write_bytes(b'junk')
    r = run(str(bad)); assert r.returncode == 4 and r.stdout == ''
    assert run(str(tmp_path / 'nope.rvt')).returncode == 1

def test_jsonl_batch_continues_after_bad_file(tmp_path):
    import json
    bad = tmp_path / 'bad.rvt'; bad.write_bytes(b'junk')
    r = run('--jsonl', str(bad), SAMPLE)
    rows = [json.loads(l) for l in r.stdout.splitlines()]
    assert len(rows) == 2 and rows[0]['status'] == 'error' and rows[0]['exit'] == 4 and rows[0]['text'] == ''
    assert rows[1]['status'] in ('ok', 'partial') and rows[1]['schema_version'] == 1 and rows[1]['text']
    assert r.returncode == 4
