"""rvt_linkadd_clone refuses a 2025 host cleanly (nothing written) until the 2025 layout is VM-verified. Local file test: skipped if absent."""
import os, subprocess, sys, pytest
H = os.path.expanduser('~/c5x-link/fl/lx25_noop.rvt')
T = os.path.join(os.path.dirname(__file__), '..', 'tools', 'rvt_linkadd_clone.py')
@pytest.mark.skipif(not os.path.exists(H), reason='local 2025 host absent')
def test_2025_refused_nothing_written(tmp_path):
    out = tmp_path / 'o.rvt'
    r = subprocess.run([sys.executable, T, H, str(out), '--inst', '1525764'], capture_output=True, text=True, timeout=900)
    assert r.returncode != 0 and 'REFUSED' in (r.stdout + r.stderr)
    assert not out.exists()
