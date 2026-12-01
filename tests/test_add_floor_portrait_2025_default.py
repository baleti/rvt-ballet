"""c1x-rvtadd item 255: portrait floor ADD on Snowdon Structural 2025 (Revit pair nf253, 5x20) builds by default since judge1 PASS on 8x30, 3x40, 12x14
(items 253/254); RVT_FLOOR_PORTRAIT=0 restores the refusal; base untouched. Offline only, skips without the local pair."""
import os, subprocess, sys, hashlib, pytest
D = os.path.expanduser(os.environ.get('RVT_NF253', '~/c2x-diff/nf253'))
BASE, TPL = os.path.join(D, 'base.rvt'), os.path.join(D, 'after.rvt')
T = os.path.join(os.path.dirname(__file__), '..', 'tools', 'rvt_add_floor_gen.py')
def _run(out, env):
    return subprocess.run([sys.executable, T, BASE, TPL, str(out), '30', '40', '8', '30'], capture_output=True, text=True, timeout=1500, env={**os.environ, 'RVT_CORE_NOCACHE': '1', **env})
@pytest.mark.skipif(not (os.path.exists(BASE) and os.path.exists(TPL)), reason='Revit pair nf253 not present')
def test_portrait_2025_default_builds_env0_refused(tmp_path):
    h = hashlib.sha256(open(BASE, 'rb').read()).hexdigest()
    o1, o2 = tmp_path / 'a.rvt', tmp_path / 'b.rvt'
    env = {k: v for k, v in os.environ.items() if k != 'RVT_FLOOR_PORTRAIT'}
    r = subprocess.run([sys.executable, T, BASE, TPL, str(o1), '30', '40', '8', '30'], capture_output=True, text=True, timeout=1500, env={**env, 'RVT_CORE_NOCACHE': '1'})
    assert r.returncode == 0 and o1.exists(), r.stderr[-300:]
    r = _run(o2, {'RVT_FLOOR_PORTRAIT': '0'})
    assert r.returncode != 0 and not o2.exists()
    assert hashlib.sha256(open(BASE, 'rb').read()).hexdigest() == h
