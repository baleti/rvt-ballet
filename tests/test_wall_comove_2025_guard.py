"""c6x-rvtread 415: 2025 wall move is accepted ONLY as wall + hosted dependents with RVTBALLET_ENABLE_WALL_COMOVE=1 (Revit 2025 VM witness: Facades 802674 +1 ft, window 802675 follows, dump differs in the wall line only). Without the opt-in it is refused (year guard); an isolated 2025 wall stays refused."""
import os, sys
os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
sys.path[:0] = [os.path.expanduser(p) for p in ('~/rvt-research', '~/rvt-research/write-lab')]
from rvtballet import edit
S = os.path.expanduser('~/rvt-research/corpus/2025/52_Snowdon_Towers_Sample_Facades.rvt')
if not os.path.exists(S): print('skip'); sys.exit(0)
buf = open(S, 'rb').read()
mv = lambda: [edit.validate_op({'op': 'move', 'eid': 802674, 'dx': 1.0})]
os.environ.pop('RVTBALLET_ENABLE_WALL_COMOVE', None)
try: edit.apply_full(buf, mv()); raise SystemExit('FAIL: 2025 wall move accepted without opt-in')
except edit.EditError as e: assert 'Revit-verified' in str(e) or 'not isolated' in str(e), str(e)[:120]
os.environ['RVTBALLET_ENABLE_WALL_COMOVE'] = '1'
out, _ = edit.apply_full(buf, mv()); assert out != buf and len(out) == len(buf)
print('OK 2025 wall comove: refused without opt-in, accepted with it')
