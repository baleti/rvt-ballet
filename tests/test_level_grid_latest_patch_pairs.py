"""c6x-rvtwrite items 1-3: the seed-independent Global/Latest patches (tools/rvt_level_latest_patch.py) must reproduce Revit's OWN level add and grid add byte for byte on the Revit-saved Autodesk Snowdon Structural 2024 pairs (local pairs c3xlvl, c3xgrid; skipped when absent). Fails without the patch module (no way to add a level on this base), passes with it. Offline, no VM."""
import os, sys
sys.path[:0] = ['~/rvt-research/write-lab', '~/rvt-research', os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tools')]; os.environ['RVT_GEOM'] = '1'
D = os.path.expanduser('~/c2x-diff/')
if not all(os.path.exists(D + p) for p in ('c3xlvl/base.rvt', 'c3xlvl/after.rvt', 'c3xgrid/base.rvt', 'c3xgrid/after.rvt')): print('skip'); sys.exit(0)
import adiff, rvt_geometry as G, rvt_level_latest_patch as P
def ids(f, cls): return sorted(e for e, v in G.file_geometry_index(f).items() if str(v) == cls)
lv = ids(D + 'c3xlvl/base.rvt', 'Level'); B = adiff.graw(D + 'c3xlvl/base.rvt', 'Global/Latest'); A = adiff.graw(D + 'c3xlvl/after.rvt', 'Global/Latest')
out, _ = P.patch(B, lv, 1028040); assert out == A, 'level add Latest differs from Revit'
lv = ids(D + 'c3xgrid/base.rvt', 'Level'); gr = ids(D + 'c3xgrid/base.rvt', 'Grid'); B = adiff.graw(D + 'c3xgrid/base.rvt', 'Global/Latest'); A = adiff.graw(D + 'c3xgrid/after.rvt', 'Global/Latest')
out, _ = P.patch_grid(B, lv, gr, 1028040, 'F'); assert out == A, 'grid add Latest differs from Revit'
print('OK: level and grid Latest patches byte-identical to Revit')
