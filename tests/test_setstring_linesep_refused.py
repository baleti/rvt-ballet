"""c2x-rvtdiff item 103: U+2028/2029 and noncharacters U+FDD0..FDEF have no Revit oracle verdict, so set_string must refuse them (fail closed); plain text and tab/LF/CR still pass validation."""
import os, sys
os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from rvtballet import edit
bad = ['a b', 'a b', 'x﷐y', 'x﷯y', 'a￿b']
ok = ['plain', 'a\tb\r\nc', 'ü漢']
for v in bad:
    try: edit.validate_op({'op': 'set_string', 'eid': 24, 'param': 'Comments', 'value': v})
    except edit.EditError: continue
    raise SystemExit('ESCAPE: accepted %r' % v)
for v in ok: edit.validate_op({'op': 'set_string', 'eid': 24, 'param': 'Comments', 'value': v})
print('OK')
