"""c1x-rvtadd item 244: chained floor ADD (BASE = our own floor-ADD output, TEMPLATE = the Revit pair's after.rvt, or TEMPLATE = that output) must be REFUSED
with nothing written (the fit assumes a Revit-saved base with exactly one new floor; a chain gave a wrong bbox/Area in the VM for the writer-lab route).
Needs the local Revit pair nf235 (Snowdon Electrical 2024); skips when absent."""
import os, subprocess, sys, hashlib, pytest
D = os.path.expanduser(os.environ.get('RVT_NF235', '~/c2x-diff/nf235'))
BASE, TPL = os.path.join(D, 'base.rvt'), os.path.join(D, 'after.rvt')
T = os.path.join(os.path.dirname(__file__), '..', 'tools', 'rvt_add_floor_gen.py')
def _run(*a):
    return subprocess.run([sys.executable, T, *a], capture_output=True, text=True, timeout=1500, env={**os.environ, 'RVT_SNAP': '1'})
@pytest.mark.skipif(not (os.path.exists(BASE) and os.path.exists(TPL)), reason='Revit pair nf235 not present')
def test_chain_refused(tmp_path):
    o1, o2, o3 = tmp_path / 'o1.rvt', tmp_path / 'o2.rvt', tmp_path / 'o3.rvt'
    r = _run(BASE, TPL, str(o1), '30', '40', '12', '8'); assert r.returncode == 0, r.stderr[-300:]
    h = hashlib.sha256(o1.read_bytes()).hexdigest()
    for tpl, out in ((TPL, o2), (str(o1), o3)):
        r = _run(str(o1), tpl, str(out), '60', '40', '12', '8')
        assert r.returncode != 0 and not out.exists(), (r.stdout[-200:], r.stderr[-200:])
    assert hashlib.sha256(o1.read_bytes()).hexdigest() == h
