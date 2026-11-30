"""c1x-rvtadd item 236: the Revit-made LANDSCAPE 20x5 floor (Snowdon Electrical 2024 sample, pair nf235) holds fitted doubles 1 byte away from the floors12 fit.
Re-anchoring must move the offsets, the identity check must then pass and a 12x8 floor must be built (offline only; the Revit verdict is a separate judge1 run).
Skips when the local pair is absent."""
import os, subprocess, sys, hashlib, pytest
D = os.path.expanduser(os.environ.get('RVT_NF235', '~/c2x-diff/nf235'))
BASE, TPL = os.path.join(D, 'base.rvt'), os.path.join(D, 'after.rvt')
T = os.path.join(os.path.dirname(__file__), '..', 'tools', 'rvt_add_floor_gen.py')
@pytest.mark.skipif(not (os.path.exists(BASE) and os.path.exists(TPL)), reason='Revit pair nf235 not present')
def test_landscape_template_reanchored(tmp_path):
    out = tmp_path / 'o.rvt'; h = hashlib.sha256(open(BASE, 'rb').read()).hexdigest()
    r = subprocess.run([sys.executable, T, BASE, TPL, str(out), '30', '40', '12', '8'], capture_output=True, text=True, timeout=1500, env={**os.environ, 'RVT_SNAP': '1'})
    assert r.returncode == 0, r.stderr[-400:]
    assert 'fit re-anchored' in r.stdout and out.exists()
    assert hashlib.sha256(open(BASE, 'rb').read()).hexdigest() == h
