"""Regression for 2026-layout derived parameters (Autodesk Snowdon Towers Structural sample 2026; skipped when absent).
Each value is checked with the rule on and (via its env switch) off."""
import os, sys, json, subprocess
import pytest
HERE = os.path.dirname(os.path.abspath(__file__))
F = os.path.join(HERE, 'corpus/2026/55_Snowdon_Towers_Sample_Structural.rvt')
pytestmark = pytest.mark.skipif(not os.path.exists(F), reason='corpus sample absent')
IDS = [('NP1', 'Non-planar|Integer'), ('NP0', 'Non-planar|Integer'), (834131, 'Shape Name|String'), (951705, 'Type At Start|ElementId'), (951705, 'Type At End|ElementId'), (873000, 'Host Count|Integer'), (844933, 'Leader Line|Integer'), (33781, 'Family Name|String'), (237144, 'Family Name|String'), (19034, 'Family Name|String'), (253387, 'Family Name|String')]
def run(env=None):
    ids = [(NP.get(i, i), k) for i, k in IDS]
    code = ("import sys,json;sys.path.insert(0,%r);import rvt_params as R;p=R.params(%r);ids=%r;"
            "print(json.dumps([(p.get(i) or {'params':{}})['params'].get(k) for i,k in ids]))") % (HERE, F, ids)
    e = dict(os.environ); e.update(env or {})
    return json.loads(subprocess.run([sys.executable, '-c', code], capture_output=True, text=True, env=e, check=True).stdout.strip().splitlines()[-1])
NP = {'NP1': 793747, 'NP0': 800034}
def test_on():
    r = run()
    assert r == [1, 0, 'Rebar Shape 1', 90211, 90211, 3, 0, 'Floor Plan', 'Mass Walls', 'Radial Dimension Style', 'Non-Monolithic Run']
def test_off():
    r = run({'RVT_NONONPLANAR': '1', 'RVT_NOSHAPENAME': '1', 'RVT_NOHOSTCOUNT26': '1', 'RVT_NOLEADER26': '1'})
    assert r[0] is None and r[2] is None and r[3] is None and r[5] is None
    r2 = run({'RVT_NOFAMNAME': '1'})
    assert r2[7] is None and r2[8] is None and r2[9] is None and r2[10] is None
