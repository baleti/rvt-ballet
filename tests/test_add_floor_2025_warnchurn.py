"""c4x-opusadds 2026-11-30 (queue 107, c2x q53): floor ADD on the Autodesk Snowdon HVAC 2025 sample from a Revit 2025 floor witness.
Revit's witness save regenerates its warning bookkeeping (PostedWarningElem ids added/removed), which is not part of the floor. Before
the filter the tool refused ('BASE is not the template project: 1 base ids missing'). Now the warning churn alone is ignored, the 8 floor
elements are built in the target partition's creation episode, and the original stays byte-identical. A template floor record that names
a regenerated warning id is still refused. Local Autodesk sample + local Revit witness; skipped when absent."""
import os, subprocess, sys, tempfile, hashlib, re
import pytest
H = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); T = os.path.join(H, 'tools', 'rvt_add_floor_gen.py')
S = os.path.expanduser('~/rvt-research/corpus/2025/48_Snowdon_Towers_Sample_HVAC.rvt')
X = os.path.expanduser('~/c2x-opusadds-work/hv25f/wit/floor.rvt')

@pytest.mark.skipif(not (os.path.exists(S) and os.path.exists(X)), reason='Autodesk 2025 HVAC sample or local Revit witness absent')
def test_floor_add_2025_hvac_warning_churn_ignored():
    d = tempfile.mkdtemp(); o = os.path.join(d, 'f.rvt'); h = hashlib.sha256(open(S, 'rb').read()).hexdigest()
    r = subprocess.run([sys.executable, T, S, X, o, '0', '0', '10', '10'], capture_output=True, text=True, timeout=3600)
    assert hashlib.sha256(open(S, 'rb').read()).hexdigest() == h
    assert r.returncode == 0 and os.path.exists(o), (r.stdout[-300:], r.stderr[-400:])
    ids = re.search(r'ids \[([^\]]*)\]', r.stdout + r.stderr)
    assert ids and len(ids.group(1).split(',')) == 8, r.stdout[-300:]
