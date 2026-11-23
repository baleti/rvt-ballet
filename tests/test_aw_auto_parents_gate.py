"""rvt_aw_auto refuses a wall ADD whose new header parents are invalid (c3x-opusjudge 2026-11-23).
Builds the Site 2026 wall with the old hard-coded parent lists (RVT_HDRPAR_ROSETTA=1 in the lab writer; Revit 2026 silently
dropped that wall in the VM): the tool must exit non-zero with REFUSED and leave no output. Without the gate the output is
written (exit 0). Slow (~10 min); local Revit-saved Autodesk Site 2026 sample only."""
import os, subprocess, sys, tempfile
import pytest

BASE = os.path.expanduser('~/c2x-diff/opus_sitetw26/base.rvt')
TOOL = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tools', 'rvt_aw_auto.py')
pytestmark = pytest.mark.skipif(not os.path.exists(BASE), reason='local Revit-saved Site 2026 sample not present')


def test_aw_auto_refuses_dangling_parents():
    with tempfile.TemporaryDirectory() as d:
        out = os.path.join(d, 'old.rvt')
        env = dict(os.environ, RVTGEN_INPLACE='1', RVT_ADD26_EXPERIMENT='1', RVT_HDRPAR_ROSETTA='1')
        env.pop('RVT_ADD_PARENTS_FORCE', None)
        r = subprocess.run([sys.executable, TOOL, BASE, out, '-250', '-100', '-240', '-88', '12', '2026'],
                           env=env, capture_output=True, text=True, timeout=5400)
        assert r.returncode != 0 and 'REFUSED: new element header parents invalid' in r.stderr, r.stdout[-400:] + r.stderr[-400:]
        assert not os.path.exists(out)
