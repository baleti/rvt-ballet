"""c3x-opusjudge 2026-11-23: Revit 2026 add_wall must DERIVE the new wall's header parent lists (ElementParents).
The old code hard-coded the rosetta project's lists (deletion parent 0, GStyle 30); on the Site 2026 sample (Revit-saved
Autodesk sample) id 0 is not an element and Revit 2026 silently dropped the wall (VM). With the fix the lists equal
Revit's own Site wall. Runs the real writer twice (fixed / RVT_HDRPAR_ROSETTA=1) and the offline parents check:
fixed -> PASS, old behaviour -> FAIL (the test fails without the fix). Slow (~10 min); local Autodesk-sample base only."""
import os, subprocess, sys, tempfile
import pytest

BASE = os.path.expanduser('~/c2x-diff/opus_sitetw26/base.rvt')
RB = os.path.expanduser('~/src/rvt-ballet')
pytestmark = pytest.mark.skipif(not os.path.exists(BASE), reason='local Revit-saved Site 2026 sample not present')


def _build(out, extra_env):
    env = dict(os.environ, RVTGEN_INPLACE='1', RVT_ADD26_EXPERIMENT='1', **extra_env)
    r = subprocess.run([sys.executable, os.path.join(RB, 'tools/rvt_aw_auto.py'), BASE, out,
                        '-250', '-100', '-240', '-88', '12', '2026'], env=env, capture_output=True, text=True, timeout=5400)
    assert r.returncode == 0 and os.path.exists(out), r.stdout[-500:] + r.stderr[-500:]


def _check(out):
    return subprocess.run([sys.executable, os.path.join(RB, 'tools/rvt_parents_check.py'), BASE, out],
                          capture_output=True, text=True, timeout=2400)


def test_parents_derived_vs_rosetta():
    with tempfile.TemporaryDirectory() as d:
        fixed, old = os.path.join(d, 'fixed.rvt'), os.path.join(d, 'old.rvt')
        _build(fixed, {})
        r = _check(fixed); assert r.returncode == 0, r.stdout
        os.remove(fixed)
        _build(old, {'RVT_HDRPAR_ROSETTA': '1', 'RVT_ADD_PARENTS_FORCE': '1'})      # keep the bad output: rvt_aw_auto now refuses it (rvt-ballet parents gate)
        r = _check(old); assert r.returncode == 1 and 'deletion parent 0 does not exist' in r.stdout, r.stdout
