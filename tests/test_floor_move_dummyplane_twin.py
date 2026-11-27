"""# RVT_TEST_TIMEOUT=1800. Floor made by the Revit API (Revit 2021 Document.NewFloor on the Autodesk Construction template, offline VM,
base ~/c2x-diff/opm_fladd21) has a FREE sketch plane: SketchPlane.m_oPlaneRef is a DummyPlaneRef with its own Plane and no datum element
(GeomRef.m_elemId -1), not a level's OneElementMovablePlaneRef. Revit's own MoveElement +1 ft x (twin opm_flmv21b_297064) shifts that
Plane.m_origin and the sketch plane Trf.m_or by the delta. Before (c2x-opusmoves 2026-11-27) edit._move_roof refused the floor ('sketch plane
297058 is not a datum-hosted movable plane'); now the changed set and every field equal Revit's twin (tools/rvt_twin_move_compare.py OK).
Revit-made local twin only (Autodesk template + API floor); skip when absent."""
import os, sys, subprocess
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
T = os.path.expanduser(os.environ.get('FL4_TWINS', '~/c2x-diff/'))
cases = [(d, e) for d, e in (('opm_flmv21b_297064', '297064'),) if os.path.exists(T + d + '/after.rte')]
if not cases: print('skip'); sys.exit(0)
env = dict(os.environ, RVTBALLET_SKETCHMOVE_4B='1', RVTBALLET_EDIT_BACKEND='rvtedit'); bad = []
for d, e in cases:
    p = subprocess.run([sys.executable, R + '/tools/rvt_twin_move_compare.py', T + d, e], env=env, capture_output=True, text=True)
    last = (p.stdout.strip().splitlines() or [''])[-1]
    print(d, last[:200])
    if p.returncode or last != 'OK': bad.append((d, last[:200], p.stderr[-300:]))
print('FAIL', bad) if bad else print('OK')
sys.exit(1 if bad else 0)
