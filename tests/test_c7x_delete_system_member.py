import os, sys; sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from rvtballet.save import risky_membership as r
m = {5: ['member of system 9']}
assert r(m, [{'eid': 5, 'op': 'delete'}]) == {5: ['member of system 9']}      # c7x item 219: deleting a circuit member leaves an empty system
assert r(m, [{'eid': 5, 'op': 'set_string'}]) == {}
assert r(m, [{'eid': 5, 'op': 'move'}]) == {}      # circuit members may still move (another lane judges moves)
print('PASS')
