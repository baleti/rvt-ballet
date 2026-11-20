"""c6x-rvtwrite items 4 and 6: the Global/Latest patches for a structural column add and an empty-sheet add must reproduce Revit 2024's OWN adds byte for byte on the Revit-saved Autodesk Snowdon Structural pairs (A -> col, A -> sheet; local witnesses made by tools/rvt_add_witness_vm.py in ~/c6x-tmp/witness; skipped when absent). Also: a wrong template must be refused."""
import os, sys
sys.path[:0] = ['~/rvt-research/write-lab', '~/rvt-research', os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tools')]; os.environ['RVT_GEOM'] = '1'
D = os.path.expanduser('~/c6x-tmp/witness/')
if not all(os.path.exists(D + p) for p in ('A.rvt', 'col.rvt', 'sheet.rvt')): print('skip'); sys.exit(0)
import adiff, rvt_geometry as G, rvt_column_latest_patch as C, rvt_sheet_latest_patch as S
ix = G.file_geometry_index(D + 'A.rvt'); B = adiff.graw(D + 'A.rvt', 'Global/Latest')
out, _ = C.patch(B, 606564, 1028040, ix); assert out == adiff.graw(D + 'col.rvt', 'Global/Latest'), 'column Latest differs from Revit'
assert S.patch(B, ix, 1028040, 1028043) == adiff.graw(D + 'sheet.rvt', 'Global/Latest'), 'sheet Latest differs from Revit'
wall = min(e for e, c in ix.items() if str(c) == 'SWall')
try: C.patch(B, wall, 1028040, ix); raise SystemExit('FAIL: wall accepted as column template')
except AssertionError: pass
print('OK: column and sheet Latest patches byte-identical to Revit; wrong template refused')
