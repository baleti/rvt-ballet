"""c6x-rvtread 392: set_num (Width on side 2 = 1.25) applied to its own output is byte-identical (set-to-value, not increment). Autodesk 2021 Construction template, element 407."""
import os, sys, glob
os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
sys.path[:0] = [os.path.expanduser(p) for p in ('~/rvt-research', '~/rvt-research/write-lab')]
from rvtballet import edit
fs = glob.glob(os.path.expanduser('~/rvt-research/corpus/2021/*Construction-DefaultMetric.rte'))
if not fs: print('skip'); sys.exit(0)
mk = lambda: [edit.validate_op({'op': 'set_num', 'eid': 407, 'param': 'Width on side 2', 'value': 1.25})]
o1, _ = edit.apply_full(open(fs[0], 'rb').read(), mk()); o2, _ = edit.apply_full(o1, mk())
assert o1 == o2, 'second set_num apply changed bytes'
print('OK set_num double apply byte-identical')
