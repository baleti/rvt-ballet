"""c6x-rvtread 393: set_type_yesno (opt-in) applied to its own output: byte-identical or cleanly refused, never a second change. Structural 2024 pair base c1xyn9, FamilySymbol 378."""
import os, sys
H = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
B = os.path.expanduser('~/c2x-diff/c1xyn9/base.rvt')
if not os.path.exists(B): print('skip: base absent'); sys.exit(0)
os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'; os.environ['RVT_GEOM'] = '1'; os.environ['RVTBALLET_ENABLE_TYPEYESNO'] = '1'
sys.path[:0] = [H, os.path.expanduser('~/rvt-research/write-lab'), os.path.expanduser('~/rvt-research')]
from rvtballet import edit
mk = lambda: [edit.validate_op({'op': 'set_type_yesno', 'eid': 378, 'pid': -1019013, 'value': 1})]
pick = lambda o: o[0] if isinstance(o[0], (bytes, bytearray)) else o[1]
o1 = bytes(pick(edit.apply_full(open(B, 'rb').read(), mk())))
try: o2 = bytes(pick(edit.apply_full(o1, mk()))); r = 'identical' if o2 == o1 else 'DIFFERS'
except edit.EditError as e: r = 'refused'
assert r in ('identical', 'refused'), r
print('OK set_type_yesno second apply:', r)
