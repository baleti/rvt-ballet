"""c2x-opusmoves 2026-12-03: element id 0 is Revit's 'New Construction' ProjectPhase; rvt_elements.record_hashes counts only that record for id 0
and ignores the misparsed fragments the decoder files under id 0 (they made every delete on the Autodesk Precast templates fail verify with
('changed', 'el:0')), while every record of a real id (complete or not) still counts. Also: the snapshot cache key carries a code stamp.
Synthetic records only."""
import os, sys, tempfile, shutil
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from savegate import rvt_elements as RE
from savegate.rvt_elements import record_hashes

ph = {'complete': True, 'error': None, 'fields': {'m_id': 0, 'm_name': 'New Construction'}}
bad = lambda v: {'complete': False, 'error': 'set count 134218752 at %d' % v, 'fields': {'m_junk': v}}
junk = lambda v: {'complete': True, 'error': None, 'fields': {'m_assocLevelId': v}}
base = {(0, 'ProjectPhase'): ph, (0, 'AnalyticalPanel'): bad(1), (0, 'CurtainElement'): junk(4294967300), (5, 'SWall'): {'complete': True, 'fields': {'m_h': 3.0}}, (7, 'Floor'): bad(9)}
w = lambda k, v: {**base, k: v}
h = record_hashes(base)
assert record_hashes(w((0, 'AnalyticalPanel'), bad(2))) == h, 'failed-decode id-0 fragment must not change the hash'
assert record_hashes(w((0, 'CurtainElement'), junk(7))) == h, 'complete-looking id-0 fragment must not change the hash'
assert record_hashes({k: v for k, v in base.items() if k[0] != 0 or k[1] == 'ProjectPhase'}) == h, 'id-0 fragments must not count at all'
assert record_hashes(w((0, 'ProjectPhase'), {**ph, 'fields': {'m_id': 0, 'm_name': 'Renamed'}}))[0] != h[0], 'phase 0 record change counts'
assert record_hashes(w((5, 'SWall'), {'complete': True, 'fields': {'m_h': 4.0}}))[5] != h[5], 'real record change counts'
assert record_hashes(w((7, 'Floor'), bad(10)))[7] != h[7], 'failed decode on a real element still counts'
assert record_hashes(w((5, 'CurtainElement'), junk(1)))[5] != h[5], 'other-class records on real ids count'
print('OK')

d = tempfile.mkdtemp(); open(os.path.join(d, 'rvt_fake.py'), 'w').write('A = 1\n')
try:
    k1 = RE._cache_path(b'x', '111', d); RE._STAMPS.clear()
    open(os.path.join(d, 'rvt_fake.py'), 'w').write('A = 2\n'); k2 = RE._cache_path(b'x', '111', d); RE._STAMPS.clear()
    assert k1 != k2, 'reader code change must change the snapshot cache key'
    assert RE._cache_path(b'x', '111', d) == k2, 'same code, same key'
finally: shutil.rmtree(d); RE._STAMPS.clear()
print('stamp OK')
