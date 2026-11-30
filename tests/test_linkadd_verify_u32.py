import os, sys, subprocess, pytest
D = os.path.join(os.path.dirname(__file__), '..', 'tools'); SRC = os.path.expanduser('~/c5x-link/fl/la22_noop.rvt')
def run(*a): return subprocess.run([sys.executable, *map(str, a)], capture_output=True, text=True, timeout=300)
@pytest.fixture(scope='module')
def good(tmp_path_factory):
    if not os.path.exists(SRC): pytest.skip('local Revit-made 2022 file absent')
    o = tmp_path_factory.mktemp('v') / 'o.rvt'; r = run(os.path.join(D, 'rvt_linkadd_clone_u32.py'), SRC, o, '--inst', 1250030, '--experimental'); assert r.returncode == 0, r.stderr
    return o
def test_exact_add_accepted(good):
    assert 'VERIFY OK' in run(os.path.join(D, 'rvt_linkadd_verify_u32.py'), SRC, good).stdout
@pytest.mark.parametrize('frac', [0.5, 0.97])
def test_single_bit_flip_refused(good, tmp_path, frac):
    b = bytearray(good.read_bytes()); b[int(len(b) * frac)] ^= 4; t = tmp_path / 't.rvt'; t.write_bytes(b)
    r = run(os.path.join(D, 'rvt_linkadd_verify_u32.py'), SRC, t); assert r.returncode == 1 and 'VERIFY OK' not in r.stdout
def test_v23_exact_add_accepted_and_bitflip_refused(tmp_path):
    s = os.path.expanduser('~/c5x-link/fl/la23_noop.rvt')
    if not os.path.exists(s): pytest.skip('local Revit-made 2023 file absent')
    o = tmp_path / 'o.rvt'; r = run(os.path.join(D, 'rvt_linkadd_clone_u32.py'), s, o, '--inst', 1250030, '--experimental', '--v23'); assert r.returncode == 0, r.stderr
    assert 'VERIFY OK' in run(os.path.join(D, 'rvt_linkadd_verify_u32.py'), s, o).stdout
    b = bytearray(o.read_bytes()); b[int(len(b) * 0.6)] ^= 1; bad = tmp_path / 'b.rvt'; bad.write_bytes(b)
    assert 'VERIFY OK' not in run(os.path.join(D, 'rvt_linkadd_verify_u32.py'), s, bad).stdout
