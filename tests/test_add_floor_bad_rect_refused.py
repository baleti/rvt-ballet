"""c4x-opusadds 2026-11-30: rvt_add_floor_gen took x0 y0 W D with no check, so NaN, inf, zero or negative sizes and points beyond Revit's
20-mile limit went into the floor geometry. Each must be refused before anything is read, with no output and the base untouched.
Local Autodesk sample (only its year is read before the refusal); skipped when absent."""
import os, subprocess, sys, tempfile, hashlib, pytest
TOOL = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tools', 'rvt_add_floor_gen.py')
S = os.path.expanduser('~/rvt-research/corpus/2025/49_Snowdon_Towers_Sample_Structural.rvt')
BAD = [('nan', '0', '10', '10'), ('0', '0', 'inf', '10'), ('0', '0', '0', '10'), ('0', '0', '10', '-5'), ('0', '0', '0.01', '10'), ('200000', '0', '10', '10'), ('0', '-105595', '10', '-1')]

@pytest.mark.skipif(not os.path.exists(S), reason='Autodesk 2025 sample absent')
@pytest.mark.parametrize('rect', BAD)
def test_bad_rect_refused(rect):
    h = hashlib.sha256(open(S, 'rb').read()).hexdigest()
    with tempfile.TemporaryDirectory() as d:
        o = os.path.join(d, 'o.rvt')
        r = subprocess.run([sys.executable, TOOL, S, S, o] + list(rect), capture_output=True, text=True, timeout=120)
        assert r.returncode != 0 and 'floor rectangle' in r.stdout + r.stderr, (r.stdout[-200:], r.stderr[-300:])
        assert 'Traceback' not in r.stderr and not os.path.exists(o)
    assert hashlib.sha256(open(S, 'rb').read()).hexdigest() == h
