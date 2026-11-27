"""c2x-rvtdiff 2026-11-27: rotate angle (deg) that are NaN/inf/non-numeric must be refused at validation."""
import os, sys
os.environ.update(RVTBALLET_EDIT_BACKEND='rvtedit')
sys.path[:0] = [os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')] + [os.path.expanduser(p) for p in ('~/rvt-research', '~/rvt-research/write-lab', '~/rvt-research/edit-lab', '~/src/savegate', '~/src/rvt-extract')]
from rvtballet import edit
cases = []
for v in (float('nan'), float('inf'), 'abc', None):
    cases.append({'op': 'rotate', 'eid': 1000, 'deg': v})
edit.validate_op({'op': 'rotate', 'eid': 1000, 'deg': 30.0})  # positive control
accepted = []
for op in cases:
    try: edit.validate_op(op); accepted.append(op)
    except Exception: pass
print('accepted:', accepted)
raise SystemExit(1 if accepted else 0)
