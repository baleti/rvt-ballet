import os, sys, pickle, hashlib
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); os.environ.setdefault('RVT_GEOM', '1')
import rvt_entities as E
try: sys.path.append(os.path.expanduser('~/src/rvt-core/python')); import rvt_fast as _F
except Exception: _F = None
D = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'xcache')
def _get_x(path):
    if _F is not None and _F.on():                                     # Rust fast extraction (binary cache; identical content, c4-rust RUST_INTEGRATION.md 2026-10-13)
        try:
            x = _F.extract(path, want_all=True); x.pop('sch', None); return x
        except Exception: pass
    os.makedirs(D, exist_ok=True)
    st = os.stat(path); k = hashlib.sha1(('full1|%s|%d|%d|%d|%d|%d' % (path, st.st_size, st.st_mtime_ns, st.st_ino, st.st_ctime_ns, int(max(os.path.getmtime(os.path.join(os.path.dirname(os.path.abspath(__file__)), m)) for m in ('rvt_decode.py', 'rvt_entities.py'))))).encode()).hexdigest()
    f = os.path.join(D, k + '.pkl')
    if os.path.exists(f):
        return pickle.load(open(f, 'rb'))
    x = E.extract(path, want_all=True)
    x.pop('sch', None)
    pickle.dump(x, open(f + '.tmp', 'wb'), protocol=5); os.replace(f + '.tmp', f)
    return x

def _get_x_ro(path, skip_shared):
    """READ-ONLY records (shared within the process when the Rust path is on, c2-rust RUST_INTEGRATION.md 'Proposed hook 2'): callers must not mutate them"""
    if _F is not None and _F.on() and not skip_shared:
        try: return _F.extract_shared(path)
        except Exception: pass
    return _get_x(path)


# c7x-opusmoves q90 (severity-1, process-state dependent records): rvt_decode fixes Dec.STOP from RVT_GEOM at its IMPORT. When a query imported it
# before this module set RVT_GEOM=1, every later "want_all" extraction here was cut at GeomTable (nested objects after it dropped, e.g. FamilyInstance
# m_endStructId, SymbolInfo names): edit guards and the gate's record fingerprints silently saw less. Both entry points now force the full decoder for
# their extraction (depth-counted under a lock, so a concurrent caller never restores the skip mode mid-extraction), and get_x_ro bypasses the
# in-process shared copy when the process was in skip mode (a Model may have shared a cut extraction). The Rust binary cache key includes STOP.
import threading as _th
_FL = _th.Lock(); _FD = [0, None]
def _full_enter():
    try: import rvt_decode as D
    except Exception: return None, False
    with _FL:
        if _FD[0] == 0: _FD[1] = D.Dec.STOP
        _FD[0] += 1; D.Dec.STOP = ()
        return D, bool(_FD[1])
def _full_exit(D):
    if D is None: return
    with _FL:
        _FD[0] -= 1
        if _FD[0] == 0: D.Dec.STOP = _FD[1]; _FD[1] = None
def get_x(path):
    D, _ = _full_enter()
    try: return _get_x(path)
    finally: _full_exit(D)
def get_x_ro(path):
    D, was_skip = _full_enter()
    try: return _get_x_ro(path, was_skip)
    finally: _full_exit(D)
