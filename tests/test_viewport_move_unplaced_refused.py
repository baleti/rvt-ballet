"""c2x-rvtdiff 2026-11-27: the opt-in Viewport move must refuse a Viewport record that is not placed on a sheet (Autodesk rst_basic 2021: 196654 has no owner view, m_scale 0, zero placement; Revit says 'not on a sheet') and still accept a placed one (1457000). Fails without the guard in edit._move_viewport."""
import os, sys
os.environ.update(RVTBALLET_ENABLE_VIEWPORTMOVE='1', RVTBALLET_PRE2024_OPS='1', RVTBALLET_EDIT_BACKEND='rvtedit')
sys.path[:0] = [os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')] + [os.path.expanduser(p) for p in ('~/rvt-research', '~/rvt-research/write-lab', '~/rvt-research/edit-lab', '~/src/savegate', '~/src/rvt-extract')]
from rvtballet import edit
S = os.path.expanduser('~/rvt-research/corpus/2021/24_rst_basic_sample_project.rvt')
if not os.path.exists(S): print('skip'); sys.exit(0)
buf = open(S, 'rb').read()
mv = lambda e: edit.validate_op({'op': 'move', 'eid': e, 'dx': 0.25, 'dy': 0.125})
try: edit.apply_full(buf, [mv(196654)]); raise SystemExit('ESCAPE: unplaced viewport 196654 move accepted')
except edit.EditError as x: assert 'not placed on a sheet' in str(x), x
edit.apply_full(buf, [mv(1457000)])
print('OK')

# placeholder records with an owner view but m_scale 0 (rst_advanced 2021 272867/272862; Revit GetBoxCenter throws): refused; 157595 (Revit's first placed viewport) accepted
S2 = os.path.expanduser('~/c2x-diff/tmpd/rsta21.rvt')
if os.path.exists(S2):
    b2 = open(S2, 'rb').read()
    for e in (272867, 272862):
        try: edit.apply_full(b2, [mv(e)]); raise SystemExit('ESCAPE: zero-scale viewport %d move accepted' % e)
        except edit.EditError as x: assert 'no scale' in str(x), x
    edit.apply_full(b2, [mv(157595)])
    print('OK2')
