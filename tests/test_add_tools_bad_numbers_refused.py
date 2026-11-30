"""c4x-opusadds 2026-11-30 (queue 123): the level/text/column ADD tools parsed their numbers with float() and used them unchecked, so
NaN, inf and points beyond Revit's 20-mile limit went into the new element (rvt_add_column_gen3 even accepted NaN as 'same position as
the template', because abs(nan - t) > tol is False). Each must refuse before reading or writing anything, base untouched. Local
Autodesk sample (only used as an argument); skipped when absent."""
import os, subprocess, sys, tempfile, hashlib, pytest
T = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tools')
S = os.path.expanduser('~/rvt-research/corpus/2025/49_Snowdon_Towers_Sample_Structural.rvt')
SHAPES = {      # tool -> argv builder (o = output path, v = (x, y) or (z,))
    'rvt_add_level_gen.py': lambda o, v: [S, o, 'Lx', v[0]],
    'rvt_add_level_gen4.py': lambda o, v: [S, o, 'Lx', v[0]],
    'rvt_add_text_gen.py': lambda o, v: [S, S, '1', v[0], v[1], 'hello', o],
    'rvt_add_column_gen.py': lambda o, v: [S, '1', v[0], v[1], o],
    'rvt_add_column_gen2.py': lambda o, v: [S, '1', S, '1', v[0], v[1], o],
    'rvt_add_column_gen3.py': lambda o, v: [S, '1', S, '1', v[0], v[1], o]}
BAD = [('nan', '0'), ('0', 'inf'), ('-inf', '0'), ('200000', '0'), ('0', '-1e9')]
CASES = [(t, v) for t in SHAPES for v in BAD if not (t.startswith('rvt_add_level') and v[0] == '0')]

@pytest.mark.skipif(not os.path.exists(S), reason='Autodesk 2025 sample absent')
@pytest.mark.parametrize('tool,v', CASES)
def test_bad_numbers_refused(tool, v):
    h = hashlib.sha256(open(S, 'rb').read()).hexdigest()
    with tempfile.TemporaryDirectory() as d:
        o = os.path.join(d, 'o.rvt')
        r = subprocess.run([sys.executable, os.path.join(T, tool)] + SHAPES[tool](o, v), capture_output=True, text=True, timeout=120)
        assert r.returncode != 0 and 'must be finite' in r.stdout + r.stderr, (tool, v, r.stdout[-200:], r.stderr[-300:])
        assert 'Traceback' not in r.stderr and not os.path.exists(o)
    assert hashlib.sha256(open(S, 'rb').read()).hexdigest() == h
