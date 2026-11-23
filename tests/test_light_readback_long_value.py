"""# RVT_TEST_TIMEOUT=1800. save._light_readback compares parameter entries by their field BYTES. It compared the decoder's logged text, which is
cut at 60 characters: a Mark edit that changes only characters past position 60 looked like '0 entries changed' (false refusal), and an
unintended change past char 60 of ANOTHER value would have been invisible (escape). Autodesk Construction 2024 template, element 1246:
Mark 'x'*80+'A' -> 'x'*80+'B' must pass the readback; the same output judged against a different edited value must not. Fails without the fix
(first check refused). Skip when the sample is absent."""
import os, sys
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'); sys.path.insert(0, R)
SRC = os.path.expanduser(os.environ.get('CONSTR24', '~/rvt-research/corpus/2024/71_Construction-DefaultMetric.rte'))
if not os.path.exists(SRC): print('skip'); sys.exit(0)
os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'
from rvtballet import edit, save
pr0 = save._read_params(open(SRC, 'rb').read()); old = pr0[1246]['params']['Mark']
op = lambda v, m: edit.validate_op({'op': 'set_string', 'eid': 1246, 'param': 'Mark', 'value': v, 'match': m})
a = edit.apply_full(open(SRC, 'rb').read(), [op('x' * 80 + 'A', old)])[0]
b = edit.apply_full(a, [op('x' * 80 + 'B', 'x' * 80 + 'A')])[0]
try: save._light_readback(a, b, [op('x' * 80 + 'B', 'x' * 80 + 'A')])
except Exception as x: print('FAIL change past char 60 refused by the readback:', str(x)[:300]); sys.exit(1)
try: save._light_readback(a, a, [op('x' * 80 + 'B', 'x' * 80 + 'A')]); print('FAIL unchanged output accepted as an edit'); sys.exit(1)
except Exception: pass
print('OK light readback sees a change at char 81 of Mark')
