"""Regression for two derived-parameter rules (Autodesk Snowdon Towers Structural sample, 2024; skipped when the corpus file is absent).
Each assertion fails with the rule disabled by its env switch (RVT_NOEXTWALL / RVT_NOFLOORSLOPE)."""
import os, sys, math, subprocess, json
import pytest
HERE = os.path.dirname(os.path.abspath(__file__))
F = os.path.join(HERE, 'corpus/2024/43_Snowdon_Towers_Sample_Structural.rvt')
pytestmark = pytest.mark.skipif(not os.path.exists(F), reason='corpus sample absent')
CODE = ("import sys,json;sys.path.insert(0,%r);import rvt_params as R;p=R.params(%r);"
        "g=lambda e,k:(p.get(e) or {'params':{}})['params'].get(k);"
        "print(json.dumps([g(670337,'Extend into wall (to core)|Integer'),g(670358,'Extend into wall (to core)|Integer'),g(621740,'Extend into wall (to core)|Integer'),g(722041,'Slope|Double'),g(935200,'Slope|Double'),g(935208,'Slope|Double'),g(610560,'Centerline Spacing|Double'),g(615009,'Centerline Spacing|Double'),g(695625,'Defines Beam System Slope|Integer'),g(608386,'Elevation at Bottom|Double'),g(608386,'Elevation at Top|Double'),g(595098,'Total Length|Double'),g(595120,'Value|Double')]))") % (HERE, F)
def run(env=None):
    e = dict(os.environ); e.update(env or {})
    return json.loads(subprocess.run([sys.executable, '-c', CODE], capture_output=True, text=True, env=e, check=True).stdout.strip().splitlines()[-1])
def test_rules_on():
    r = run()
    assert r[0] == 1 and r[1] == 1 and r[2] == 0            # ModelLine flag from m_endFaceVersion
    assert abs(r[3] - math.tan(math.radians(2))) < 1e-6      # slope arrow line (m_definingCurve)
    assert abs(r[4] - 0.03) < 1e-6 and abs(r[5] - 0.12) < 1e-6   # uniform boundary-line angle
    assert r[6] == 4.0 and abs(r[7] - 3.9015151515151474) < 1e-6   # joist layout rule 1 (m_spacing) / rule 3 (largest held-beam gap)
    assert r[8] == 1                                          # sketch line of a 3D joist system
    assert abs(r[9] - 5.8666666666666494) < 1e-6 and abs(r[10] - 7.375) < 1e-6   # steel member depth from the symbol Height parameter
    assert r[11] == -8.0 and r[12] == -1.0                    # equality (EQ) dimension strings
def test_rules_off():
    r = run({'RVT_NOEXTWALL': '1', 'RVT_NOFLOORSLOPE': '1', 'RVT_NOJOISTSPACING': '1', 'RVT_NOBEAMSLOPE': '1', 'RVT_NOSYMDEPTH': '1', 'RVT_NODIMEQ': '1'})
    assert r[6] is None and r[7] is None and r[8] is None
    assert r[9] is None and r[11] != -8.0
    assert r[0] is None and abs((r[3] or 0) - math.tan(math.radians(2))) > 1e-3
