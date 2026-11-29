"""c7x-opusmoves 2026-11-29 (queue 39): DimensionStyle delete cascade == Revit. Twin c7tw24_140558 (Construction 2024 template, Revit's own Delete
of DimensionStyle 140558): Revit removes the style + FontElem + 3 CategoryElems + their 3 GStyleElems (8 ids) and edits only Family 5292 (m_familyIds
loses the 8 entries, header lists drop them). Before: refused by the in-use guard (15 occurrences). Now removed set, every header of the edited partition
and every decoded record equal Revit's. Skips when the local twin dir is absent."""
import os, sys, subprocess
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'); D = os.path.expanduser('~/c2x-diff/c7tw24_140558')
if not os.path.isdir(D): print('skip'); sys.exit(0)
env = dict(os.environ, RVTBALLET_ENABLE_DELETE='1', RVTBALLET_EDIT_BACKEND='rvtedit'); env.pop('RVTBALLET_DELETE_ANY', None)
r = subprocess.run([sys.executable, os.path.join(R, 'tools/rvt_twin_delete_compare.py'), D, '140558'], env=env, capture_output=True, text=True, stdin=subprocess.DEVNULL)
print(r.stdout[-600:]); assert r.returncode == 0 and 'removed: ours 8 revit 8 EQUAL' in r.stdout, r.stderr[-400:]
print('DimensionStyle cascade == Revit twin OK')
