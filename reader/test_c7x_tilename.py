"""TilePatternType Type Name from the built-in pattern index (2020 rst_basic Autodesk sample; skipped when absent)."""
import os, sys, json, subprocess
import pytest
HERE = os.path.dirname(os.path.abspath(__file__))
F = os.path.join(HERE, 'corpus/2020/18_rst_basic_sample_project.rvt')
pytestmark = pytest.mark.skipif(not os.path.exists(F), reason='corpus sample absent')
EXP = ['_No Pattern', 'Rectangle', 'Triangle (bent)', 'Rhomboid', 'Hexagon', '1/2 Step', '1/3 Step', 'Triangle Checkerboard (bent)', 'Rectangle Checkerboard', 'Rhomboid Checkerboard', 'Triangle Step (bent)', 'Arrows', 'Zig Zag', 'Octagon', 'Octagon Rotate', 'Triangle (flat)', 'Triangle Checkerboard (flat)']
def run(env=None):
    code = ("import sys,json;sys.path.insert(0,%r);import rvt_params as R;p=R.params(%r);"
            "print(json.dumps(sorted(v['params'].get('Type Name|String') for v in p.values() if v['class']=='TilePatternType' and v['params'].get('Type Name|String'))))") % (HERE, F)
    e = dict(os.environ); e.update(env or {})
    return json.loads(subprocess.run([sys.executable, '-c', code], capture_output=True, text=True, env=e, check=True).stdout.strip().splitlines()[-1])
def test_on(): assert run() == sorted(EXP)
def test_off(): assert run({'RVT_NOTILENAME': '1'}) == []
