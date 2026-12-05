"""regression (c6x-opusfams 2026-11-26): a geometry worker that dies abruptly (memory cap, guard kill, segfault) made
multiprocessing.Pool.imap_unordered wait forever, so an RVT save hung for over an hour with nothing written instead of
refusing. The snapshot must raise (the save then refuses cleanly). Synthetic: a fake reader whose worker exits for one id."""
import os, sys, types, time, subprocess
if not hasattr(os, 'fork'): print('skip (no fork)'); sys.exit(0)
if os.environ.get('_SG_CHILD') != '1':      # run the body in a child with a hard timeout: the old code never returns
    try: r = subprocess.run([sys.executable, __file__], env=dict(os.environ, _SG_CHILD='1'), capture_output=True, text=True, timeout=60)
    except subprocess.TimeoutExpired: print('FAIL: snapshot hung after a worker died'); sys.exit(1)
    print(r.stdout.strip()); sys.exit(r.returncode)
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
G = types.ModuleType('rvt_geometry')
G.file_geometry_index = lambda p: {i: 'Wall' for i in range(1, 1001)}
def element_geometry(p, eid):
    if eid == 500: os._exit(9)      # abrupt worker death, no exception, no result
    return {'class': 'Wall', 'confidence': 1, 'bbox': None, 'transform': None, 'solids': []}
G.element_geometry = element_geometry; sys.modules['rvt_geometry'] = G
os.environ['SAVEGATE_RVT_WORKERS'] = '4'
from savegate import rvt_elements
try: rvt_elements._elements(b'x', reader_dir='/nonexistent', with_params=False, with_records=False)
except Exception as e: print('refused:', type(e).__name__); print('worker death OK'); sys.exit(0)
print('FAIL: snapshot returned although a worker died'); sys.exit(1)
