"""c2x-rvtdiff 2026-11-27: set_type_num / set_num with NaN/inf/huge/bool/str/None values refused at validation even with the opt-ins on."""
import os, sys
os.environ.update(RVTBALLET_EDIT_BACKEND='rvtedit', RVTBALLET_ENABLE_TYPEPARAM='1')
sys.path[:0] = [os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')] + [os.path.expanduser(p) for p in ('~/rvt-research', '~/rvt-research/write-lab', '~/rvt-research/edit-lab', '~/src/savegate', '~/src/rvt-extract')]
from rvtballet import edit
edit.validate_op({'op': 'set_type_num', 'eid': 1000, 'param': 'Width', 'value': 1.5})  # positive control
acc = []
for v in (float('nan'), float('inf'), -float('inf'), 1e300, True, 'abc', None):
    for op in ({'op': 'set_type_num', 'eid': 1000, 'param': 'Width', 'value': v}, {'op': 'set_num', 'eid': 1000, 'pid': 1, 'value': v}):
        try: edit.validate_op(op); acc.append(op)
        except Exception: pass
print('accepted:', acc); raise SystemExit(1 if acc else 0)
# NOTE: set_num by pid (no caption) accepts negative or 1e7 values at validation; the negative-size guard keys on the caption (open, Revit behaviour unverified)
