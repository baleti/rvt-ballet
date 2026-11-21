"""ProfileRoof delete is whitelisted (c1x-rvtdel 127c): Revit 2024 VM opened the cascade output clean (roof + sketch gone, cmp 0/0, wall geometry equal to the unedited baseline). Cheap guard that the whitelist entry and the cascade branch stay; the heavy end-to-end run is documented in progress."""
import os, sys
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, R)
from rvtballet import edit
assert 'ProfileRoof' in edit.DELETE_VM_VERIFIED
assert "cls == 'ProfileRoof'" in open(edit.__file__).read()
print('ok')
