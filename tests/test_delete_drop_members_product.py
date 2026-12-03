"""c2x-opusadds q78: product delete path with the LAB flag RVTBALLET_DROP_EMPTY_MEMBERS=1 declares the dropped members to savegate
(manifest members_dropped, savegate d0c0224) and remaps dirty members to output indexing. Snowdon HVAC 2025 (Autodesk) + our TextNote ADD
1544330: the product writes exactly the bytes Revit 2025 opened clean (VM q81j: id gone, 0 untouched differ); the input is untouched.
Before: refused ('adding members is not proven safe' / savegate IndexError). Local files; skips when absent."""
import os, subprocess, hashlib, pytest
H = os.path.expanduser
BASE, VMPASS = H('~/c4x-opusadds-work/q126/one.rvt'), H('~/c2x-opusadds-work/q81/dlt.rvt')
CLI = os.path.join(os.path.dirname(__file__), '..', 'rvt-ballet')
sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()


@pytest.mark.skipif(not (os.path.exists(BASE) and os.path.exists(VMPASS)), reason='local q81 files absent')
def test_product_drop_delete_writes_vm_passed_bytes(tmp_path):
    h0 = sha(BASE); out = tmp_path / 'd.rvt'
    env = {**os.environ, 'RVTBALLET_ENABLE_DELETE': '1', 'RVTBALLET_DELETE_ANY': '1', 'RVTBALLET_DROP_EMPTY_MEMBERS': '1',
           'RVTBALLET_EDIT_BACKEND': 'rvtedit', 'RVT_CORE_NOCACHE': '1'}
    r = subprocess.run([CLI, 'edit', BASE, '--delete', '1544330', '-o', str(out)], capture_output=True, text=True, timeout=3000, env=env)
    if 'too_big' in r.stdout + r.stderr: pytest.skip('host memory too low')
    assert r.returncode == 0 and out.exists(), (r.stdout[-400:], r.stderr[-400:])
    assert sha(str(out)) == sha(VMPASS)
    assert sha(BASE) == h0
