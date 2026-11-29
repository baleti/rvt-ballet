"""c4x-opusadds 2026-11-29 (Revit 2025 VM b79): a --same-file full link clone on the Autodesk Snowdon HVAC 2025 sample opened clean but the
EXISTING link type read Room Bounding 0 -> 1. The tool must refuse it before building; --instance-only stays allowed. Autodesk sample, skipped when absent."""
import os, subprocess, sys, tempfile, hashlib
import pytest
H = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); T = os.path.join(H, 'tools', 'rvt_add_link.py')
S = os.path.expanduser('~/rvt-research/corpus/2025/48_Snowdon_Towers_Sample_HVAC.rvt')

@pytest.mark.skipif(not os.path.exists(S), reason='Autodesk 2025 sample absent')
def test_same_file_clone_refused_on_2025():
    d = tempfile.mkdtemp(); o = os.path.join(d, 'o.rvt'); h = hashlib.sha256(open(S, 'rb').read()).hexdigest()
    r = subprocess.run([sys.executable, T, S, o, '--src', '1363937', '--same-file'], capture_output=True, text=True, timeout=600)
    assert r.returncode and 'REFUSED' in r.stderr and 'Room Bounding' in r.stderr, r.stderr[-400:]
    assert not os.path.exists(o) and hashlib.sha256(open(S, 'rb').read()).hexdigest() == h
