"""c1x-rvtadd item 245/249: portrait Revit floor template (Snowdon Electrical 2024 pair nf224b, 5x20). Default 2024: builds since the judge1 PASS on 8x30 (item 248); other years: REFUSED, rule unjudged.
With RVT_FLOOR_PORTRAIT=1 the shorter-side rule + re-anchor make the identity check pass and an 8x30 floor builds, base untouched. Offline only, NOT a Revit verdict.
Skips when the local pair is absent."""
import os, subprocess, sys, hashlib, pytest
D = os.path.expanduser(os.environ.get('RVT_NF224B', '~/c2x-diff/nf224b'))
BASE, TPL = os.path.join(D, 'base.rvt'), os.path.join(D, 'after.rvt')
T = os.path.join(os.path.dirname(__file__), '..', 'tools', 'rvt_add_floor_gen.py')
def _run(out, env):
    return subprocess.run([sys.executable, T, BASE, TPL, str(out), '30', '40', '8', '30'], capture_output=True, text=True, timeout=1500, env={**os.environ, **env})
@pytest.mark.skipif(not (os.path.exists(BASE) and os.path.exists(TPL)), reason='Revit pair nf224b not present')
def test_portrait_env0_refused_optin_builds(tmp_path):
    h = hashlib.sha256(open(BASE, 'rb').read()).hexdigest()
    o1, o2 = tmp_path / 'a.rvt', tmp_path / 'b.rvt'
    r = _run(o1, {'RVT_FLOOR_PORTRAIT': '0'})
    assert r.returncode != 0 and not o1.exists()
    r = _run(o2, {'RVT_FLOOR_PORTRAIT': '1'})
    assert r.returncode == 0 and o2.exists(), r.stderr[-300:]
    assert hashlib.sha256(open(BASE, 'rb').read()).hexdigest() == h
