"""Link instance rename (RvtLinkInstance.m_name) is opt-in research only (c7x-opusyears 2026-11-23): refused by default on every year, accepted by validate_op
only with RVTBALLET_ENABLE_LINKNAME=1 and the rvtedit backend, and the new name goes through the element-name check. No file needed."""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, '..'))
from rvtballet import edit
op = {'op': 'set_string', 'eid': 1250030, 'field': 'RvtLinkInstance.m_name', 'value': 'Linked Arch 2', 'match': 'Linked Arch'}
os.environ.pop('RVTBALLET_ENABLE_LINKNAME', None); os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'
try: edit.validate_op(dict(op)); ok = True
except edit.EditError as e: ok = False; assert 'not writable' in str(e), e
assert not ok, 'link instance rename accepted without opt-in'
assert 'RvtLinkInstance.m_name' not in edit.FIELDS, 'must not be a default writable field'
os.environ['RVTBALLET_ENABLE_LINKNAME'] = '1'
r = edit.validate_op(dict(op)); assert r['field'] == 'RvtLinkInstance.m_name' and r['value'] == 'Linked Arch 2', r
os.environ['RVTBALLET_EDIT_BACKEND'] = 'wledit'
try: edit.validate_op(dict(op)); ok = True
except edit.EditError: ok = False
assert not ok, 'wledit backend must refuse'
print('PASS test_linkname_optin')
