"""c1x-rvtadd item 251: a floor rect of the other orientation than the Revit template floor (landscape template nf235 + portrait rect, portrait template nf224b + landscape rect)
was built before (wrong layout/span arrow, Area 0 class of item 224). Must be REFUSED, nothing written, base untouched. Skips without the local pairs."""
import os, subprocess, sys, hashlib, pytest
H = os.path.expanduser('~/c2x-diff')
CASES = [('nf235', ('30', '40', '8', '30')), ('nf224b', ('30', '40', '30', '8'))]
T = os.path.join(os.path.dirname(__file__), '..', 'tools', 'rvt_add_floor_gen.py')
@pytest.mark.parametrize('pair,rect', CASES)
def test_orientation_mismatch_refused(tmp_path, pair, rect):
    b, t = os.path.join(H, pair, 'base.rvt'), os.path.join(H, pair, 'after.rvt')
    if not (os.path.exists(b) and os.path.exists(t)): pytest.skip('pair absent')
    h = hashlib.sha256(open(b, 'rb').read()).hexdigest(); o = tmp_path / 'o.rvt'
    r = subprocess.run([sys.executable, T, b, t, str(o), *rect], capture_output=True, text=True, timeout=1500, env={**os.environ, 'RVT_FLOOR_PORTRAIT': '1', 'RVT_SNAP': '1'})
    assert r.returncode != 0 and 'orientation' in r.stdout + r.stderr and not o.exists(), (r.stdout[-300:], r.stderr[-300:])
    assert hashlib.sha256(open(b, 'rb').read()).hexdigest() == h
