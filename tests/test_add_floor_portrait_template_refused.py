"""c1x-rvtadd item 224: a Revit-made PORTRAIT 5x20 floor (Snowdon Electrical 2024 sample, Revit pair nf224b) is not reproduced by the landscape floors12 fit
(span arrow W-based instead of D-based, different Floor item layout): the old build wrote wrong values and the floor read Area 0 in Revit. The identity
self-check must refuse, writing nothing. Skips when the local pair is absent."""
import os, subprocess, sys, pytest
D = os.path.expanduser(os.environ.get('RVT_NF224B', '~/c2x-diff/nf224b'))
BASE, TPL = os.path.join(D, 'base.rvt'), os.path.join(D, 'after.rvt')
@pytest.mark.skipif(not (os.path.exists(BASE) and os.path.exists(TPL)), reason='Revit pair nf224b not present')
def test_portrait_template_refused(tmp_path):
    out = tmp_path / 'o.rvt'
    r = subprocess.run([sys.executable, os.path.join(os.path.dirname(__file__), '..', 'tools', 'rvt_add_floor_gen.py'), BASE, TPL, str(out), '3', '4', '5', '20'], capture_output=True, text=True, timeout=900, env={**os.environ, 'RVT_FLOOR_PORTRAIT': '0'})
    assert r.returncode != 0 and 'does not reproduce the template floor' in (r.stdout + r.stderr)
    assert not out.exists() and not list(tmp_path.iterdir())
