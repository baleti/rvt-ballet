"""# RVT_TEST_TIMEOUT=1800. Opt-in room delete cascade (RVTBALLET_DELETE_ROOM_CASCADE=1) on the Autodesk Snowdon Structural 2025 sample, room 583143:
its LevelRoomPlan 582607 and plan holder 4909 live in Partitions/24, the room in Partitions/22, and the edit backend writes one partition per save.
The delete must be refused with that reason (before: an IndexError from the holder template lookup, caught only by the generic wrapper).
Autodesk sample; skip when absent."""
import os, sys
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'); sys.path.insert(0, R)
S = os.path.expanduser('~/rvt-research/corpus/2025/49_Snowdon_Towers_Sample_Structural.rvt')
if not os.path.exists(S): print('skip'); sys.exit(0)
os.environ.update(RVTBALLET_EDIT_BACKEND='rvtedit', RVTBALLET_ENABLE_DELETE='1', RVTBALLET_DELETE_YEAR_ANY='1', RVTBALLET_DELETE_ROOM_CASCADE='1')
from rvtballet import edit
try: edit.apply_full(open(S, 'rb').read(), [edit.validate_op({'op': 'delete', 'eid': 583143})]); print('FAIL: accepted'); sys.exit(1)
except edit.EditError as e: m = str(e)
print(m[:300])
ok = 'spans partitions' in m and '4909 in Partitions/24' in m
print('OK' if ok else 'FAIL'); sys.exit(0 if ok else 1)
