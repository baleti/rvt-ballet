"""regression (c6x-opusfams 2026-11-26): _geom_one caught MemoryError like any decode error and returned '|ERR MemoryError'.
When both the source and the output run out of memory on the same element, both snapshots carry the same marker and that
element's geometry is never compared (a changed solid passes). MemoryError must fail the snapshot (the save refuses as
too big); an ordinary decode error still yields the per-element ERR marker. Synthetic reader, scene-free."""
import os, sys, types
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
G = types.ModuleType('rvt_geometry')
def element_geometry(p, eid):
    if eid == 1: raise MemoryError()
    raise ValueError('bad record')
G.element_geometry = element_geometry; sys.modules['rvt_geometry'] = G
from savegate import rvt_elements
assert rvt_elements._geom_one(('x', 2))[1] == '|ERR ValueError', 'decode error marker changed'
try: r = rvt_elements._geom_one(('x', 1)); print('FAIL: MemoryError swallowed as', r); sys.exit(1)
except MemoryError: print('MemoryError propagates OK')
