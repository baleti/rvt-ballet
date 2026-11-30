"""LinearDimString delete whitelisted only after the Revit 2024 VM opened the output clean (c1x-rvtread 288; 2024 Snowdon Structural id 579541, verify 0 unexpected diffs). Guard that the whitelist entry stays."""
import os, sys
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, R)
from rvtballet import edit
assert 'LinearDimString' in edit.DELETE_VM_VERIFIED
print('ok')
