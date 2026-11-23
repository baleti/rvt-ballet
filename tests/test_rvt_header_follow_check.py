"""tools/rvt_header_follow_check.py on local Revit-made / Autodesk-sample pairs (skip when absent): Revit's own edit
(c1xeid, ElementId type parameter 579117 -> 579118) passes; the pre-2eb01ec change_type output (2020 Residential door
147540 retyped, header still naming the old type 59780) fails. 38 of 38 decodable Revit twins pass (c3x-opusjudge 2026-11-23)."""
import os, subprocess, sys
import pytest

T = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tools', 'rvt_header_follow_check.py')
D = os.path.expanduser('~/c2x-diff/c1xeid'); OLD = os.path.expanduser('~/c1x-rm/ct20/ct20.rvt')
S20 = os.path.expanduser('~/rvt-research/corpus/2020/20_Residential_Sample_Project.rvt')


def _run(b, a):
    return subprocess.run([sys.executable, T, b, a], capture_output=True, text=True, timeout=1800)


@pytest.mark.skipif(not os.path.exists(D + '/after.rvt'), reason='local Revit pair c1xeid not present')
def test_revit_own_edit_passes():
    r = _run(D + '/base.rvt', D + '/after.rvt'); assert r.returncode == 0 and 'RESULT PASS' in r.stdout, r.stdout[-400:]


@pytest.mark.skipif(not (os.path.exists(OLD) and os.path.exists(S20)), reason='local pre-fix change_type output not present')
def test_stale_type_parent_fails():
    r = _run(S20, OLD); assert r.returncode == 1 and 'still names 59780' in r.stdout, r.stdout[-400:]
