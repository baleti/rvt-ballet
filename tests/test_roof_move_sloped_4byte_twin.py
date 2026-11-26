"""# RVT_TEST_TIMEOUT=1200. Sloped footprint roof move on a 4-byte-id file (Autodesk Commercial 2020 sample, roof 155712, +1 ft x) equals Revit's
own MoveElement (local twin opm_romv20_155712, offline Revit 2020 VM) field for field via tools/rvt_twin_move_compare.py, with RVTBALLET_SKETCHMOVE_4B=1.
The roof record holds two slope Plane.m_origin per sloped edge and Revit moves them by +d; before the fix in edit._move_roof only the footprint
GLine origins moved (compare FAIL on Plane.m_origin of 155712). Skip when the twin is absent."""
import os, sys, subprocess
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
T = os.path.expanduser(os.environ.get('RO4_TWINS', '~/c2x-diff/'))
d, e = 'opm_romv20_155712', '155712'
if not os.path.exists(T + d + '/after.rvt'): print('skip'); sys.exit(0)
env = dict(os.environ, RVTBALLET_SKETCHMOVE_4B='1', RVTBALLET_EDIT_BACKEND='rvtedit')
p = subprocess.run([sys.executable, R + '/tools/rvt_twin_move_compare.py', T + d, e], env=env, capture_output=True, text=True)
last = (p.stdout.strip().splitlines() or [''])[-1]; print(d, last[:300])
ok = p.returncode == 0 and last == 'OK'
print('OK' if ok else 'FAIL ' + p.stderr[-300:]); sys.exit(0 if ok else 1)
