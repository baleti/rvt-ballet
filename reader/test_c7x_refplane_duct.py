"""RefPlane Subcategory (m_subcategoryId; -1 -> -2000530) and AbsDuctType Family Name (2024 Snowdon Facades Autodesk sample; skipped when absent)."""
import os, sys, json, subprocess
import pytest
HERE = os.path.dirname(os.path.abspath(__file__))
F = os.path.join(HERE, 'corpus/2024/46_Snowdon_Towers_Sample_Facades.rvt')
pytestmark = pytest.mark.skipif(not os.path.exists(F), reason='corpus sample absent')
IDS = [(593181, 'Subcategory|ElementId'), (663713, 'Subcategory|ElementId'), (737935, 'Subcategory|ElementId'), (738146, 'Subcategory|ElementId')]
def run(env=None):
    code = ("import sys,json;sys.path.insert(0,%r);import rvt_params as R;p=R.params(%r);ids=%r;"
            "print(json.dumps([(p.get(i) or {'params':{}})['params'].get(k) for i,k in ids]))") % (HERE, F, IDS)
    e = dict(os.environ); e.update(env or {})
    return json.loads(subprocess.run([sys.executable, '-c', code], capture_output=True, text=True, env=e, check=True).stdout.strip().splitlines()[-1])
def test_on(): assert run() == [-2000530, 664590, 737764, 737766]
def test_off(): assert run({'RVT_NOREFPLANESUB': '1'}) == [None] * 4
