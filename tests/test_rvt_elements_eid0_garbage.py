"""c2x-opusmoves 2026-12-03: rvt_elements.record_hashes ignores FAILED decodes filed under element id 0 (misparsed fragments; they made every
delete on the Autodesk Precast templates fail verify with ('changed', 'el:0')), but a change in a real record, a failed decode on a real
element, or a complete id-0 record still changes the hash. Synthetic records only."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from savegate.rvt_elements import record_hashes
w = lambda k, v: {**base, k: v}

ok0 = {'complete': True, 'fields': {'m_x': 1}}
bad = lambda v: {'complete': False, 'error': 'set count 134218752 at %d' % v, 'fields': {'m_junk': v}}
base = {(0, 'HVACLoadTypeElem'): ok0, (0, 'AnalyticalPanel'): bad(1), (5, 'SWall'): {'complete': True, 'fields': {'m_h': 3.0}}, (7, 'Floor'): bad(9)}
h = record_hashes(base)
assert record_hashes(w((0, 'AnalyticalPanel'), bad(2))) == h, 'garbage id-0 decode must not change the hash'
assert record_hashes({k: v for k, v in base.items() if k != (0, 'AnalyticalPanel')}) == h, 'garbage id-0 decode must not count at all'
assert record_hashes(w((0, 'HVACLoadTypeElem'), {'complete': True, 'fields': {'m_x': 2}}))[0] != h[0], 'complete id-0 record still counts'
assert record_hashes(w((5, 'SWall'), {'complete': True, 'fields': {'m_h': 4.0}}))[5] != h[5], 'real record change must count'
assert record_hashes(w((7, 'Floor'), bad(10)))[7] != h[7], 'failed decode on a real element still counts'
print('OK')

# the element snapshot cache key carries a code stamp: a snapshot cached by older code is a miss, not a stale hit
import tempfile, shutil
from savegate import rvt_elements as RE
d = tempfile.mkdtemp(); open(os.path.join(d, 'rvt_fake.py'), 'w').write('A = 1\n')
try:
    k1 = RE._cache_path(b'x', '111', d); RE._STAMPS.clear()
    open(os.path.join(d, 'rvt_fake.py'), 'w').write('A = 2\n'); k2 = RE._cache_path(b'x', '111', d); RE._STAMPS.clear()
    assert k1 != k2, 'reader code change must change the snapshot cache key'
    assert RE._cache_path(b'x', '111', d) == k2, 'same code, same key'
finally: shutil.rmtree(d); RE._STAMPS.clear()
print('stamp OK')
