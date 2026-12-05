"""TextNote Horizontal Align from the low 2 bits of m_flags (2020 rst_basic Autodesk sample; skipped when absent)."""
import os, sys, json, subprocess
import pytest
HERE = os.path.dirname(os.path.abspath(__file__))
F = os.path.join(HERE, 'corpus/2020/18_rst_basic_sample_project.rvt')
pytestmark = pytest.mark.skipif(not os.path.exists(F), reason='corpus sample absent')
def run(env=None):
    code = ("import sys,json;sys.path.insert(0,%r);import rvt_params as R;p=R.params(%r);"
            "print(json.dumps([(p.get(i) or {'params':{}})['params'].get('Horizontal Align|Integer') for i in (1386050,1386145)]))") % (HERE, F)
    e = dict(os.environ); e.update(env or {})
    return json.loads(subprocess.run([sys.executable, '-c', code], capture_output=True, text=True, env=e, check=True).stdout.strip().splitlines()[-1])
def test_on(): assert run() == [64, 128]
def test_off(): assert run({'RVT_NOTEXTALIGN': '1'}) == [None, None]
