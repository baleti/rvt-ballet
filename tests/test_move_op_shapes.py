"""c1x-rvtmove item 113: malformed move/rotate ops (string eid/dx/deg, unknown key, missing delta, list, bool, 1e7 ft, wrong-case op) are all refused at validate_op with EditError; the well-formed ones are accepted. Offline, no file needed."""
import os, sys
os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from rvtballet import edit
bad = [{'op': 'move', 'eid': '301595', 'dx': 1}, {'op': 'move', 'eid': 301595, 'dx': '1.0'}, {'op': 'move', 'eid': 301595, 'dx': 1, 'bogus': 3}, {'op': 'move', 'eid': 301595},
       {'op': 'move', 'eid': 301595, 'dx': [1]}, {'op': 'move', 'eid': 301595, 'dx': True}, {'op': 'rotate', 'eid': 301595, 'deg': '30'}, {'op': 'move', 'eid': 301595, 'dx': 1e7}, {'op': 'MOVE', 'eid': 301595, 'dx': 1}]
for op in bad:
    try: edit.validate_op(dict(op)); raise SystemExit('FAIL accepted %r' % (op,))
    except edit.EditError as e: assert 'backend' not in str(e), ('refused for the wrong reason', op, e)
for op in ({'op': 'move', 'eid': 301595, 'dx': 1.0}, {'op': 'move', 'eid': 301595, 'dx': 1, 'dy': -2.5}, {'op': 'rotate', 'eid': 301595, 'deg': 30.0}): edit.validate_op(dict(op))
print('PASS')
