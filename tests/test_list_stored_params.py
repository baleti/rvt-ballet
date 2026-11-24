"""tools/rvt_list_stored_params.py is read-only and lists the Double parameter ids stored on an element (Autodesk 2025 Construction template, el 407)."""
import os, subprocess, sys, hashlib, pytest
SRC = os.path.expanduser(os.environ.get('RVT_2025_CONSTRUCTION', '~/rvt-research/corpus/2025/74_Construction-DefaultMetric.rte'))
@pytest.mark.skipif(not os.path.exists(SRC), reason='Autodesk 2025 Construction template not present')
def test_lists_double_ids_and_does_not_write():
    h = lambda: hashlib.sha256(open(SRC, 'rb').read()).hexdigest()
    before = h()
    r = subprocess.run([sys.executable, os.path.join(os.path.dirname(__file__), '..', 'tools', 'rvt_list_stored_params.py'), SRC, '407', '1238'], capture_output=True, text=True, timeout=600)
    assert r.returncode == 0, r.stderr[-500:]
    rows = dict(l.split('\t', 1) for l in r.stdout.strip().splitlines())
    assert 'Double=' in rows['407'] and 'Int=' in rows['1238']
    assert h() == before
