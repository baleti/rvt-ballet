"""# RVT_TEST_TIMEOUT=3600. c7x-opusmoves queue 72: a Grid whose own record names a scope box (VolumeOfInterest) must not be moved
by the plane-only datum writer (Revit re-clips a scoped grid). Every scoped grid of Autodesk Snowdon HVAC 2024 is also referenced by
other records, so the dependents guard is stubbed out here to isolate the scope-box rule: fails without _grid_scope_boxes (the
perpendicular move is accepted), passes with it (refused). Autodesk sample, skip when absent."""
import os, sys, glob
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
os.environ.update(RVTBALLET_EDIT_BACKEND='rvtedit', RVTBALLET_ENABLE_LEVELMOVE='1', RVT_CORE_NOCACHE='1')
F = (glob.glob(os.path.expanduser('~/rvt-research/corpus/2024/*Snowdon_Towers_Sample_HVAC.rvt')) or [''])[0]
if not os.path.exists(F): print('skip'); sys.exit(0)
from rvtballet import edit
edit._grid_dependents = lambda ed, g: []
buf = open(F, 'rb').read()
for gid in (1363057, 1363060, 1363065):
    hit = None
    for d in ({'dx': 1.0}, {'dy': 1.0}):      # one of the two is along the grid normal for an axis-aligned grid
        try:
            edit.apply_full(buf, [edit.validate_op(dict({'op': 'move', 'eid': gid}, **d))])
            print('FAIL scoped grid %d moved by %s' % (gid, d)); sys.exit(1)
        except (edit.EditError, NotImplementedError) as x:
            if 'scope box' in str(x): hit = str(x); break
    assert hit, 'grid %d: no scope-box refusal' % gid
    print('OK', gid, hit[:140])
