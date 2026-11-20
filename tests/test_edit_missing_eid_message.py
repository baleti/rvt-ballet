"""c5x-rvttype 128: set_string on a non-existent element id says 'does not exist' (not an IndexError text); synthetic 2024 .rte, skips when absent."""
import os, sys
os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
sys.path[:0] = [os.path.expanduser(p) for p in ('~/rvt-research', '~/rvt-research/write-lab')]
from rvtballet import edit
S = os.path.expanduser('~/rvt-research/write-lab/scenes/classtests/2024_writer_cols2.rte')
if not os.path.exists(S): print('skip'); sys.exit(0)
buf = open(S, 'rb').read()
try: edit.apply_full(buf, [edit.validate_op({'op': 'set_string', 'eid': 99999999, 'param': 'Comments', 'value': 'a'})])
except edit.EditError as e:
    assert 'does not exist' in str(e) and 'IndexError' not in str(e), str(e)
    print('OK:', e)
else: raise SystemExit('FAIL accepted')
