"""c7x-opusmoves 2026-11-29 (queue 38): deleting a type also deletes its own preview element. Revit 2024 twin c7tw24_7030 (Construction 2024
template, Revit's own Delete of CompoundCeilingType 7030) removes 7030 + LegendComponent 141073 (the type's m_previewElemId, which names the type back
as m_componentType) and changes nothing else. Before the rule we refused (in-use guard: 7 occurrences > 5); now our removed set, every header of the
edited partition and every decoded record equal Revit's (tools/rvt_twin_delete_compare.py). Skips when the local twin dir is absent."""
import os, sys, subprocess
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'); D = os.path.expanduser('~/c2x-diff/c7tw24_7030')
if not os.path.isdir(D): print('skip'); sys.exit(0)
env = dict(os.environ, RVTBALLET_ENABLE_DELETE='1', RVTBALLET_EDIT_BACKEND='rvtedit'); env.pop('RVTBALLET_DELETE_ANY', None)
r = subprocess.run([sys.executable, os.path.join(R, 'tools/rvt_twin_delete_compare.py'), D, '7030'], env=env, capture_output=True, text=True, stdin=subprocess.DEVNULL)
print(r.stdout[-600:]); assert r.returncode == 0 and 'removed: ours 2 revit 2 EQUAL' in r.stdout, r.stderr[-400:]
print('type delete with preview == Revit twin OK')
