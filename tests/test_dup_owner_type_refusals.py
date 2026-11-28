"""rvt_dup_owner_type (c3x-opusdiag 2026-11-28): fails closed. Off by default, refuses unsupported years / 2026 multi-partition files, refuses an existing output,
writes nothing in each case. Cheap: no model build (refusals come before any decode). Autodesk samples; skipped when absent."""
import glob, os, subprocess, sys, tempfile, pytest
H = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); T = os.path.join(H, 'tools', 'rvt_dup_owner_type.py')
S25 = sorted(glob.glob(os.path.expanduser('~/rvt-research/corpus/2025/*Electrical.rvt'))); S26 = sorted(glob.glob(os.path.expanduser('~/rvt-research/corpus/2026/*Electrical.rvt')))
def run(seed, out, env=None):
    e = dict(os.environ); e.pop('RVTBALLET_DUP_OWNER_TYPE', None); e.update(env or {})
    return subprocess.run([sys.executable, T, seed, out, '729643', 'X dim'], capture_output=True, text=True, env=e)
@pytest.mark.skipif(not S25, reason='sample absent')
def test_off_by_default():
    o = tempfile.mktemp(suffix='.rvt'); r = run(S25[0], o)
    assert r.returncode and 'RVTBALLET_DUP_OWNER_TYPE' in r.stderr and not os.path.exists(o)
@pytest.mark.skipif(not S26, reason='sample absent')
def test_2026_multipartition_refused():
    # the 2026 Electrical sample has several element partitions: Revit 2026 moves the newest one on this save (twin), not modelled
    o = tempfile.mktemp(suffix='.rvt'); r = run(S26[0], o, {'RVTBALLET_DUP_OWNER_TYPE': '1'})
    assert r.returncode and 'Revit moves the newest partition' in r.stderr and not os.path.exists(o)
@pytest.mark.skipif(not S25, reason='sample absent')
def test_existing_output_refused():
    fd, o = tempfile.mkstemp(suffix='.rvt'); os.write(fd, b'keep'); os.close(fd)
    r = run(S25[0], o, {'RVTBALLET_DUP_OWNER_TYPE': '1'})
    assert r.returncode and 'already exists' in r.stderr and open(o, 'rb').read() == b'keep'
@pytest.mark.skipif(not S25, reason='sample absent')
def test_2025_suspended_after_cases74():
    """VM cases74 (2025 HVAC, d48_Text): an untouched type of the edited Family lost Height/Width although every offline gate passed;
    the 2025 superseding mode is refused (nothing written) until a fix is VM-proven"""
    o = tempfile.mktemp(suffix='.rvt'); r = run(S25[0], o, {'RVTBALLET_DUP_OWNER_TYPE': '1'})
    assert r.returncode and 'suspended' in r.stderr and not os.path.exists(o)
