"""membership() under a squeezed memory headroom must still refuse (RuntimeError, never a silent 'no groups') and the message must name the real cause (free memory), not hint at a group problem. Autodesk 2023 template."""
import sys, os, glob
sys.path[:0] = [os.path.expanduser(p) for p in ('~/rvt-research', '~/rvt-research/write-lab')]; sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from rvtballet import save
f = glob.glob(os.path.expanduser('~/rvt-research/corpus/2023/*Construction-DefaultMetric.rte'))
if not f: print('skip: no 2023 template'); sys.exit(0)
buf = open(f[0], 'rb').read()
import rvt_params
E = next(iter(sorted(rvt_params.params(f[0]))))
assert save.membership(buf, [E]) == {}
save._headroom_bytes = lambda: 1000 * 2 ** 20
try: save.membership(buf, [E]); raise SystemExit('FAIL: squeezed headroom did not refuse')
except RuntimeError as e: m = str(e)
assert 'not enough free memory' in m, m
print('ok lowmem membership refuses with a memory message')
