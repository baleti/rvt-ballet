"""c2x-rvtdiff 2026-11-27: a move with a non-finite or absurd delta must be refused at validation (a NaN/inf double written into a record would corrupt placement). No sample needed."""
import os, sys
os.environ.update(RVTBALLET_EDIT_BACKEND='rvtedit')
sys.path[:0] = [os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')] + [os.path.expanduser(p) for p in ('~/rvt-research', '~/rvt-research/write-lab', '~/rvt-research/edit-lab', '~/src/savegate', '~/src/rvt-extract')]
from rvtballet import edit
bad = [float('nan'), float('inf'), -float('inf'), 1e300, 'abc', None, True]
for v in bad:
    for k in ('dx', 'dy', 'dz'):
        op = {'op': 'move', 'eid': 1000, 'dx': 0.0, 'dy': 0.0, k: v}
        try: edit.validate_op(op)
        except Exception: continue
        raise SystemExit('ESCAPE: move %s=%r accepted by validate_op' % (k, v))
edit.validate_op({'op': 'move', 'eid': 1000, 'dx': 1.0, 'dy': 0.5})
print('OK')
