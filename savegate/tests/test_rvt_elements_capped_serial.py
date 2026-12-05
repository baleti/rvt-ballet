"""regression (c2x-opusadds 2026-12-03): the rvt-ballet verification worker caps its address space (RLIMIT_AS = memory still free) and then
rvt_elements forked 4 geometry workers that each inherited the same cap, so the process tree could take ~5x the budget: a set-string save of a
28 MB Revit 2025 file under a 6 GB cgroup was SIGKILLed by the OOM killer in verify instead of refusing cleanly. Under a finite RLIMIT_AS
the geometry pass must not fork (unless SAVEGATE_RVT_WORKERS says so). Synthetic: fake reader that records the pid computing each element."""
import os, sys, types, subprocess
if not hasattr(os, 'fork'): print('skip (no fork)'); sys.exit(0)
try: import resource
except ImportError: print('skip (no resource)'); sys.exit(0)
if os.environ.get('_SG_CHILD') != '1':
    r = subprocess.run([sys.executable, __file__], env=dict({k: v for k, v in os.environ.items() if k != 'SAVEGATE_RVT_WORKERS'}, _SG_CHILD='1'), capture_output=True, text=True, timeout=120)
    print(r.stdout.strip(), r.stderr.strip()[-300:]); sys.exit(r.returncode)
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
G = types.ModuleType('rvt_geometry')
G.file_geometry_index = lambda p: {i: 'Wall' for i in range(1, 1001)}
G.element_geometry = lambda p, eid: {'class': 'Wall', 'confidence': 1, 'bbox': [[0, 0, 0], [os.getpid(), 0, 0]], 'transform': None, 'solids': []}
sys.modules['rvt_geometry'] = G
from savegate import rvt_elements
def pids():
    out = rvt_elements._elements(b'x', reader_dir='/nonexistent', with_params=False, with_records=False)
    return {v.split(str(os.getpid()))[0] == v for v in out.values()}      # True = computed in another process
if (os.cpu_count() or 1) > 1:
    assert True in pids(), 'uncapped default should use the fork pool (test premise)'
soft, hard = resource.getrlimit(resource.RLIMIT_AS)
resource.setrlimit(resource.RLIMIT_AS, (min(hard, 64 * 2 ** 30) if hard != resource.RLIM_INFINITY else 64 * 2 ** 30, hard))
got = pids()
if True in got: print('FAIL: geometry forked workers under a finite RLIMIT_AS (each inherits the full cap)'); sys.exit(1)
os.environ['SAVEGATE_RVT_WORKERS'] = '3'
if (os.cpu_count() or 1) > 1 and True not in pids(): print('FAIL: explicit SAVEGATE_RVT_WORKERS ignored'); sys.exit(1)
print('capped serial OK'); sys.exit(0)
