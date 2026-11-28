"""rvt_linkadd_clone refuses junk/missing inputs and bad paths cleanly (no traceback, nothing written). Synthetic data only."""
import subprocess, sys, os
T = os.path.join(os.path.dirname(__file__), '..', 'tools', 'rvt_linkadd_clone.py')
def run(tmp, src, out):
    return subprocess.run([sys.executable, T, str(src), str(out), '--inst', '1'], capture_output=True, text=True)
def test_junk_source(tmp_path):
    s = tmp_path / 's.rvt'; s.write_bytes(b'not an rvt'); o = tmp_path / 'o.rvt'
    r = run(tmp_path, s, o)
    assert r.returncode == 1 and 'REFUSED' in r.stdout + r.stderr and 'Traceback' not in r.stderr
    assert not o.exists() and not (tmp_path / 'o.rvt.part').exists()
def test_empty_source(tmp_path):
    s = tmp_path / 's.rvt'; s.write_bytes(b''); o = tmp_path / 'o.rvt'
    r = run(tmp_path, s, o)
    assert r.returncode == 1 and not o.exists()
def test_missing_source_message(tmp_path):
    r = run(tmp_path, tmp_path / 'none.rvt', tmp_path / 'o.rvt')
    assert r.returncode == 1 and 'cannot read or write a file' in r.stdout
def test_missing_output_dir(tmp_path):
    s = tmp_path / 's.rvt'; s.write_bytes(b'x')
    r = run(tmp_path, s, tmp_path / 'nodir' / 'o.rvt')
    assert r.returncode == 1 and 'REFUSED' in r.stdout and not (tmp_path / 'nodir').exists()
def test_2021_2023_layout_refused_with_clear_message(tmp_path):
    import pytest
    s = os.path.expanduser('~/c5x-link/fl/la23_noop.rvt')
    if not os.path.exists(s): pytest.skip('local Revit-made 2023 file absent')
    o = tmp_path / 'o.rvt'; r = run(tmp_path, s, o)
    assert r.returncode == 1 and '4-byte element-id partition layout' in r.stdout + r.stderr and not o.exists()
