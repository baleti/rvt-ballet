"""set_string values: C0 control characters (except tab/LF/CR), DEL and U+FFFE/FFFF are refused by validate_op; ordinary text, tab, newline, accents still accepted (no files)."""
import os, sys
os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from rvtballet import edit
def ok(v):
    try: edit.validate_op({'op': 'set_string', 'eid': 5, 'param': 'Comments', 'value': v}); return True
    except edit.EditError: return False
bad = [c for c in ['\x01', '\x07', '\x08', '\x0b', '\x0c', '\x0e', '\x1b', '\x1f', '\x7f', '￾', '￿'] if ok('a' + c + 'b')]
good = [c for c in ['', ' ', '\t', '\n', '\r', 'é', ' ', ' '] if not ok('a' + c + 'b')]
print('accepted control chars:', bad, 'wrongly refused:', good)
sys.exit(1 if bad or good else 0)
