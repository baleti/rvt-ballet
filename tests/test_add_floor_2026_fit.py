"""c4x-opusadds 2026-11-30 (queue 120): floor ADD on the Autodesk Snowdon Structural 2026 vendor sample. Before, 2026 was refused by the year
gate and the old floorfit_2026.json (fitted on an older seed) carried no record lengths. Now the fit is refitted from a Revit 2026 floors12
witness and the rows take the target partition's newest creation episode with f0 == f1 (Revit 2026 drops f0 != f1 rows); VM judge1 PASS
(8/8 present, untouched 100%). Needs the Autodesk sample + a local Revit 2026 floor witness; skipped when absent."""
import os, struct, subprocess, sys, tempfile, hashlib, re
import pytest
H = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); T = os.path.join(H, 'tools', 'rvt_add_floor_gen.py')
S = os.path.expanduser('~/rvt-research/corpus/2026/55_Snowdon_Towers_Sample_Structural.rvt')
X = os.path.expanduser('~/c4x-opusadds-work/st26f/wit/floor.rvt')

@pytest.mark.skipif(not (os.path.exists(S) and os.path.exists(X)), reason='Autodesk 2026 sample or local Revit witness absent')
def test_floor_add_2026_creation_rows():
    sys.path[:0] = [os.path.expanduser('~/rvt-research/write-lab'), os.path.expanduser('~/rvt-research')]
    import rvtgen
    d = tempfile.mkdtemp(); o = os.path.join(d, 'f.rvt'); h = hashlib.sha256(open(S, 'rb').read()).hexdigest()
    r = subprocess.run([sys.executable, T, S, X, o, '0', '0', '10', '10'], capture_output=True, text=True, timeout=3600)
    assert hashlib.sha256(open(S, 'rb').read()).hexdigest() == h
    assert r.returncode == 0 and os.path.exists(o), (r.stdout[-300:], r.stderr[-400:])
    new = [int(i) for i in re.search(r'ids \[([^\]]*)\]', r.stdout).group(1).split(',')]
    et = rvtgen.Gen(o)._et(); n = struct.unpack_from('<I', et, 2)[0]
    rows = {struct.unpack_from('<Q', et, 6 + 40 * k)[0]: struct.unpack_from('<3I', et, 6 + 40 * k + 8) for k in range(n)}
    got = [rows[i] for i in new]
    assert len(new) == 8 and all(t[0] == t[1] == got[0][0] for t in got), got
