"""regression (c6x-opusfams 2026-11-25, 5. Families 'family type table' 2022): set_type_num 'Width' on an Autodesk rme_basic 2022 type was refused by the
readback ('untouched parameter Width|Double changed 0.03125 -> 1.5'): the reader shows the ONE edited NamedParam slot both as 'Width' (built-in
positional alias) and as 'Width|Double' (family parameter caption). The writer changes exactly one 8-byte value, so the same-caption '|Double' key
carrying the requested value with the same old value is an alias, not a collateral change. A different '|Double' key, a wrong value or an unchanged
output must still refuse. Synthetic (reader output patched), scene-free."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
os.environ['RVTBALLET_HEADER_CHECK'] = '0'
from rvtballet import save
sg = save._import()
if not sg: print('skip'); sys.exit(0)
E = 583381
def run(before, after, value=1.5, param='Width'):
    save._read_params = lambda b: {E: dict(before if b == b'A' else after)}
    save._readback(b'A', b'B', [{'op': 'set_type_num', 'eid': E, 'param': param, 'value': value}])
base = {'Width': 0.03125, 'Width|Double': 0.03125, 'Height|Double': 0.5}
try: run(base, dict(base, **{'Width': 1.5, 'Width|Double': 1.5}))
except sg.VerifyFailed as x: print('FAIL honest Width edit refused:', str(x)[:200]); sys.exit(1)
cases = (('other Double key changed too', dict(base, **{'Width': 1.5, 'Width|Double': 1.5, 'Height|Double': 1.5})),
         ('|Double key with a different value', dict(base, **{'Width': 1.5, 'Width|Double': 2.0})),
         ('unchanged output', base))
for label, after in cases:
    try: run(base, after); print('FAIL accepted:', label); sys.exit(1)
    except sg.VerifyFailed as x: print('refused', label + ':', str(x)[:110])
print('type num alias |Double key OK')
