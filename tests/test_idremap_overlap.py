"""c6x-rvtwrite: overlapping id remap must be simultaneous (regression for the chained sheet-add corruption: 1028040..44 -> 1028042..46 cascaded and produced wrong records)."""
import os, sys, struct
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tools'))
from rvt_idremap import remap_ids
m = {1028040 + k: 1028042 + k for k in range(5)}
src = b''.join(struct.pack('<Q', 1028040 + k) for k in range(5)) + b'xx' + struct.pack('<Q', 999)
out = bytes(remap_ids(src, m))
exp = b''.join(struct.pack('<Q', 1028042 + k) for k in range(5)) + b'xx' + struct.pack('<Q', 999)
assert out == exp, 'overlapping remap cascaded'
assert bytes(remap_ids(src, {})) == src
print('OK')
