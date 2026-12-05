"""Save wiring: optional savegate adapter. Everything degrades to 'unavailable' when savegate is not installed."""
import os, sys

def _import():
    """the real savegate package. Since the one-repo layout (savegate/ project dir at the repo root, package in savegate/savegate) a bare
    'import savegate' with the repo root on sys.path (cwd = repo root) binds the project dir as an EMPTY namespace package: no Config,
    every in-place save failed. Put the project dirs on sys.path first and never accept a namespace module."""
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    for p in (os.path.expanduser('~/src/savegate'), os.path.join(root, 'savegate')):      # inserted in turn at 0: the repo's own copy wins
        if os.path.isfile(os.path.join(p, 'savegate', '__init__.py')) and p not in sys.path:
            sys.path.insert(0, p)
    m = sys.modules.get('savegate')
    if m is not None and getattr(m, '__file__', None) is None:
        for k in [k for k in sys.modules if k == 'savegate' or k.startswith('savegate.')]: del sys.modules[k]
    try:
        import savegate as sg
    except ImportError:
        return None
    return sg if getattr(sg, '__file__', None) else None

_WORKER = r'''
import sys, os, pickle
a, o, lim, wl, here = sys.argv[1:6]
try:      # POSIX only: on Windows (no 'resource') the worker runs WITHOUT a memory cap (a Job Object would be needed)
    import resource
    resource.setrlimit(resource.RLIMIT_AS, (int(lim), int(lim)))
except Exception:
    pass
sys.path[:0] = [here, wl, os.path.join(here, 'savegate'), os.path.expanduser('~/src/savegate'), os.path.expanduser('~/rvt-research')]
try:
    from savegate.adapters import RvtAdapter
    from savegate import rvt_elements
    ad = RvtAdapter(elements_fn=rvt_elements.elements); buf = open(a, 'rb').read(); snap = ad.snapshot(buf)
    res = ('ok', (snap, list(ad._keys)))
except MemoryError:
    res = ('MemoryError', '')
except Exception as e:
    res = (type(e).__name__, str(e)[:300])
pickle.dump(res, open(o + '.tmp', 'wb')); os.replace(o + '.tmp', o)      # atomic: a worker killed mid-write leaves no half result
'''


def _run_worker(argv, lim, timeout):
    """run the verification worker with captured text output. POSIX: the worker caps itself (RLIMIT_AS in _WORKER). Windows has no resource module, so the
    child is put in a Job Object with a per-process memory limit (plat.proc.popen_capped): a model that does not fit makes the worker raise MemoryError (-> TooBig), never the viewer."""
    import subprocess
    if sys.platform != 'win32':
        return subprocess.run(argv, capture_output=True, text=True, timeout=timeout, env=dict(os.environ, MALLOC_ARENA_MAX=os.environ.get('MALLOC_ARENA_MAX', '2')))      # fewer glibc arenas: less reserved address space under the RLIMIT_AS cap
    from . import plat
    p = plat.proc.popen_capped(argv, lim / 2 ** 30, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try:
        out, err = p.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        p.kill(); p.communicate(); raise
    return subprocess.CompletedProcess(argv, p.returncode, out, err)


def _disk_dir():
    d = os.environ.get('RVTBALLET_SNAPSHOT_CACHE')
    if d == '0': return None
    from . import plat
    return os.path.expanduser(d) if d else os.path.join(plat.dirs.cache_dir('rvtballet'), 'snapshots')


def _file_digest(path):
    """sha256 of the file CONTENT (a touch / checkout / copy that keeps the bytes must not invalidate the snapshot cache; any byte change must). Not memoised on stat: a same-size rewrite inside one mtime tick would return a stale digest and weaken verification."""
    import hashlib
    try: return hashlib.sha256(open(path, 'rb').read()).hexdigest()[:20]
    except OSError: return 'unreadable'


def _reader_stamp():
    """changes whenever the reader / write-lab code that produces the dump changes (a stale dump would weaken verification)"""
    import hashlib
    h = hashlib.sha256()
    for root in (os.path.expanduser(os.environ.get('SAVEGATE_RVT_LIB') or '~/rvt-research/write-lab'), os.path.expanduser('~/rvt-research'), os.path.dirname(os.path.abspath(__file__)), os.path.expanduser('~/src/savegate/savegate'), os.path.expanduser('~/rvt-research/edit-lab')):
        try:
            for n in sorted(os.listdir(root)):
                if n.endswith('.py'): h.update(('%s:%s;' % (n, _file_digest(os.path.join(root, n)))).encode())
        except OSError: pass
    return h.hexdigest()[:16]


def _disk_get(key):
    """(snap, keys) cached on disk for this source sha256 and reader stamp, or None; any damage (short file, bad checksum, unpickle error) is a miss, never an error"""
    import hashlib, pickle
    d = _disk_dir()
    if not d: return None
    f = os.path.join(d, '%s-%s.pkl' % (key.hex(), _reader_stamp()))
    try:
        raw = open(f, 'rb').read()
        if len(raw) < 32 or hashlib.sha256(raw[32:]).digest() != raw[:32]: return None
        snap, keys = pickle.loads(raw[32:]); return snap, keys
    except Exception: return None


def _disk_put(key, snap, keys, keep=6):
    import hashlib, pickle
    d = _disk_dir()
    if not d: return
    try:
        os.makedirs(d, exist_ok=True); body = pickle.dumps((dict(snap), set(keys)), 4); f = os.path.join(d, '%s-%s.pkl' % (key.hex(), _reader_stamp())); t = f + '.%d.tmp' % os.getpid()
        with open(t, 'wb') as o: o.write(hashlib.sha256(body).digest() + body)
        os.replace(t, f)
        old = sorted((os.path.join(d, n) for n in os.listdir(d) if n.endswith('.pkl')), key=os.path.getmtime)
        for x in old[:-keep]: os.remove(x)
    except Exception: pass


_SWEEP_PREFIXES = ('rvtballet-snap-', 'rvtballet-rb-', 'rvtballet-mem-', 'rvtballet-hc-', 'rvtballet-hf-', 'rvtballet-dc-', 'rvtballet-lrb-', 'rvtballet-trf-', 'rvtballet-gl-', 'rvtballet-gd-')


def _sweep_stale_snaps(max_age=6 * 3600):
    """verification-worker dirs (rvtballet-snap-*) that a killed process left behind (SIGKILL skips the finally): remove those untouched for max_age seconds, so /tmp does not fill with copies of models."""
    import glob, shutil, tempfile, time
    # rb-* = readback dirs of _rb_params; mem/hc/hf/dc/lrb/trf/gl/gd = the other save-path workers, each a full copy of the model (c5x-opusyears: SIGKILL in the edit phase left mem-* and hc-*)
    for d in [x for pfx in _SWEEP_PREFIXES for x in glob.glob(os.path.join(tempfile.gettempdir(), pfx + '*'))]:
        try:
            if os.path.isdir(d) and not os.path.islink(d) and os.stat(d).st_uid == os.getuid() and time.time() - os.stat(d).st_mtime > max_age: shutil.rmtree(d, ignore_errors=True)
        except OSError: pass


def _cached_adapter():
    """RvtAdapter whose snapshot() is memoised by content hash (last 3 buffers): the source dump (~14 s on a 5.6k-element file) is taken once per loaded
    file instead of at every save; the output of a save is cached too, so after SAVE (overwrite) the new loaded bytes cost nothing."""
    import hashlib
    _import()      # the real package, never the repo-root namespace dir (one-repo layout)
    from savegate.adapters import RvtAdapter
    class CachedRvtAdapter(RvtAdapter):
        def _snapshot_in_worker(self, buf):
            """the element dump (the memory hog: GBs on real projects) runs in a child process under RLIMIT_AS: a model that does not fit kills the WORKER, the save is refused cleanly (TooBig) and the viewer / host are never at risk.
            Reader errors inside the worker come back as RuntimeError('<Type>: msg') (-> 'output_unreadable' as before)."""
            import subprocess, tempfile, pickle
            from ._vendor.rvtplat import mem
            lim = os.environ.get('RVTBALLET_SNAPSHOT_MEM_GB'); lim = float(lim) * 2 ** 30 if lim else max(mem.limit_gb(0.7) * 2 ** 30 - mem.rss_bytes(), 2 * 2 ** 30)
            try:      # return the parent's freed heap (edit Gen, record indexes) to the OS before measuring what the worker can take
                import gc, ctypes; gc.collect(); ctypes.CDLL('libc.so.6').malloc_trim(0)
            except Exception: pass
            _h = _headroom_bytes()      # c5x-opusyears: the cap must fit in what the WHOLE process tree can still take (cgroup max - current, and system MemAvailable), with a margin: capped at (limit - parent RSS) the worker plus the 6-8 GB parent filled a 14G cgroup and the kernel OOM-killed the PARENT (the viewer), the largest task (real 36 MB 2021-2023 projects; tests/test_save_oom_parent_safe.py)
            if _h is not None and not os.environ.get('RVTBALLET_SNAPSHOT_MEM_GB'):
                lim = min(lim, _cap_from_headroom(_h))
                if lim < 1.5 * 2 ** 30: raise TooBig('only %.1f GB of memory is still free for the verification worker: this model cannot be verified on this machine now (close other programs), nothing was written' % (max(_h, 0) / 2 ** 30))
            _sweep_stale_snaps(); d = tempfile.mkdtemp(prefix='rvtballet-snap-'); a = os.path.join(d, 'in.rvt'); o = os.path.join(d, 'out.pkl')
            try:
                with open(a, 'wb') as f: f.write(buf)
                r = _run_worker([sys.executable, '-c', _WORKER, a, o, str(int(lim)), os.path.expanduser(os.environ.get('SAVEGATE_RVT_LIB') or '~/rvt-research/write-lab'), os.path.dirname(os.path.dirname(os.path.abspath(__file__)))], lim, float(os.environ.get('RVTBALLET_SNAPSHOT_TIMEOUT', '7200')))
                if os.path.exists(o):
                    try: kind, payload = pickle.load(open(o, 'rb'))
                    except Exception as e: raise RuntimeError('verification worker left an unreadable result (%s, exit %s)' % (type(e).__name__, r.returncode))
                    if kind == 'ok': self._keys = set(payload[1]); return payload[0]
                    if kind == 'MemoryError': raise TooBig('the element dump needs more than the %.1f GB allowed for it (RVTBALLET_SNAPSHOT_MEM_GB / RVTPLAT_MEM_GB): this model is too large to verify on this machine, nothing was written' % (lim / 2 ** 30))
                    raise RuntimeError('%s: %s' % (kind, payload))
                err = (r.stderr or '').lower()
                if r.returncode in (-6, -9) or 'memory' in err or 'alloc' in err:      # abort / SIGKILL under the address-space limit, or an allocator message
                    raise TooBig('the verification worker ran out of memory under its %.1f GB limit (it was stopped, exit %s): this model is too large to verify on this machine, nothing was written' % (lim / 2 ** 30, r.returncode))
                raise RuntimeError('verification worker failed (exit %s%s): the model could not be read back, nothing was written' % (r.returncode, ('; ' + (r.stderr or '').strip().splitlines()[-1][:100]) if (r.stderr or '').strip() else ''))      # a crash is NOT reported as too_big: the UI must not invite skipping the full verify for it
            except subprocess.TimeoutExpired:      # a cap that is too tight for the model makes the dump crawl (seen: 51 MB project at 5 GB, no result after 2 h) instead of failing: stop it, refuse, nothing written
                raise TooBig('the element dump did not finish within %s s under its %.1f GB limit (RVTBALLET_SNAPSHOT_TIMEOUT / RVTBALLET_SNAPSHOT_MEM_GB): the model could not be verified on this machine, nothing was written' % (os.environ.get('RVTBALLET_SNAPSHOT_TIMEOUT', '7200'), lim / 2 ** 30))
            finally:
                import shutil; shutil.rmtree(d, ignore_errors=True)

        def __init__(self, *a, **k): super().__init__(*a, **k); self._memo = []; self.report = lambda stage: None
        def snapshot(self, buf):
            snap = self._snapshot_core(buf); self._seen = (getattr(self, '_seen', []) + [snap])[-2:]; return snap      # savegate dumps source then output: remember both for extra_checks

        def extra_checks(self, manifest):
            """a DECLARED edit that left its element unchanged did not happen (savegate only fails on UNDECLARED changes; a declared-but-unchanged element is merely informational there). Found on a real project: two moves in
            different partitions of one multi-pass save returned 200 although the second element never moved. Refuse instead of reporting success."""
            sup = getattr(super(), 'extra_checks', None); inherited = list(sup(manifest) or []) if sup else []      # savegate's own rule (dirty_members): it was SHADOWED by this override, so it never ran
            seen = getattr(self, '_seen', []); self._seen = []
            if len(seen) < 2: return inherited
            a, b = seen
            return inherited + [('not_applied', k) for k in sorted(manifest.get('modified', ())) if k != 'el:0' and k in a and k in b and a[k] == b[k]]      # el:0 is declared as tolerance (id-0 ghost bucket), not as an edit

        def _snapshot_core(self, buf):
            key = hashlib.sha256(buf).digest()
            for k, snap, keys in self._memo:
                if k == key: self._keys = set(keys); return dict(snap)
            hit = _disk_get(key)
            if hit is not None:
                snap, keys = hit; self._keys = set(keys); self._memo = ([(key, dict(snap), set(keys))] + self._memo)[:3]; return dict(snap)
            self.report('reading %d MB (element dump for verification)' % (len(buf) >> 20))
            snap = (self._snapshot_in_worker(buf) if os.environ.get('RVTBALLET_SNAPSHOT_WORKER', '1') != '0' else super().snapshot(buf)); self._memo = ([(key, dict(snap), set(self._keys))] + self._memo)[:3]
            _disk_put(key, snap, self._keys)
            return snap
    return CachedRvtAdapter


def _cap_from_headroom(h):
    """RLIMIT_AS for a verification worker given h bytes of real headroom: h minus a margin of max(1 GB, 15%), but never below min(1.5 GB, h - 0.25 GB).
    The cap limits ADDRESS SPACE, and the native reader reserves ~1.5 GB of it even for a 5 MB model whose worker peaks at ~0.64 GB resident: with 2.0 GB
    free the plain margin gave a 1.0 GB cap and the membership check failed falsely (in-place saves refused as GroupOrOption under memory pressure).
    Resident memory never exceeds the cap, so the worker stays within h + 0.25 GB at worst. c5x-opusyears 2026-11-22"""
    return max(h - max(2 ** 30, 0.15 * h), min(1.5 * 2 ** 30, h - 2 ** 28))


def _headroom_bytes():
    """memory the whole process tree can still take before an OOM killer acts: min(cgroup v2 memory.max - memory.current, /proc/meminfo MemAvailable); None when unknown (non-Linux). memory.current counts reclaimable cache, so this errs low (safe direction)"""
    h = []
    try:
        cg = open('/proc/self/cgroup').read().strip().split('::')[-1]; b = '/sys/fs/cgroup%s/' % cg; mx = open(b + 'memory.max').read().strip()
        if mx != 'max':
            cur = int(open(b + 'memory.current').read().strip())
            try: cur -= int(next(l.split()[1] for l in open(b + 'memory.stat') if l.startswith('inactive_file ')))      # c1x-opusmoves 2026-11-23: inactive page cache (the source/output copies just written) is reclaimed before the cgroup OOM-kills anything (kubelet working-set rule); counting it refused a 6G-scope SAVE AS of a 2024 sample at 1.2 GB 'free'
            except Exception: pass
            h.append(int(mx) - cur)
    except Exception: pass
    try:
        for l in open('/proc/meminfo'):
            if l.startswith('MemAvailable:'): h.append(int(l.split()[1]) * 1024); break
    except Exception: pass
    return min(h) if h else None


class TooBig(Exception):
    """not enough memory budget to hold source + output + snapshots (measured ~8x the file size)"""


def element_rows(src):
    """decompressed Global/ElemTable bytes / 28 = rough element count (cheap: one stream). `src` is the file's bytes (already loaded by the save session) or a path; None when the write-lab modules are unavailable or the file cannot be parsed"""
    try:
        from .edit import WL
        if WL not in sys.path: sys.path.insert(0, WL)
        import cfb, rvtw
        if not isinstance(src, (bytes, bytearray)):
            with open(src, 'rb') as f: src = f.read()
        P = bytes(rvtw.Stream(cfb.CFB(bytes(src)).streams()['Global/ElemTable'].data).payload)
        return sum(r for (_, _, r) in rvtw.members(P, P.find(rvtw.GZ))) // 28
    except Exception:
        return None


def check_memory_early(path):
    """size-only subset of check_memory, run BEFORE the document is opened: opening plus the damage scan of a huge file already costs several GB (measured 5.1 GB peak for a 509 MB file), so refuse first. Factor 13 x size: the damage scan (source_damage) measured 12-12.7 x file size peak (21 MB real HVAC 267 MB, 125 MB synthetic 1.5 GB). May refuse a file the later check would accept, which is the safe direction."""
    from ._vendor.rvtplat import mem
    size = os.path.getsize(path); need = size * float(os.environ.get('RVTBALLET_SAVE_EARLY_FACTOR', '13')); budget = mem.limit_gb(0.7) * 2 ** 30 - mem.rss_bytes()
    if need > budget:
        raise TooBig('saving this %.0f MB file needs roughly %.1f GB of memory but only %.1f GB is available to the viewer (raise RVTPLAT_MEM_GB or close other programs)' % (size / 2 ** 20, need / 2 ** 30, max(budget, 0) / 2 ** 30))


def check_memory(path, buf=None):
    """refuse BEFORE opening when the element-level verify would not fit: need = max(9 x file size, KB-per-row x element rows). Measured on real 2024 projects: a 24 MB file with ~26k rows used ~4.5 GB+
    (~170 KB/row) while a padded 305 MB container with 5.6k rows used 2.4 GB: memory follows element count / geometry, not file size. 200 KB/row is deliberately conservative (refusing is safe, running out of memory is not)."""
    from ._vendor.rvtplat import mem
    size = os.path.getsize(path); need = size * float(os.environ.get('RVTBALLET_SAVE_MEM_FACTOR', '9')); rows = element_rows(buf) if buf is not None else None      # rows come from the bytes the session already holds: no second read of the file
    if rows: need = max(need, rows * float(os.environ.get('RVTBALLET_SAVE_MEM_PER_ROW_KB', '200')) * 1024)
    budget = mem.limit_gb(0.7) * 2 ** 30 - mem.rss_bytes()
    if need > budget:
        raise TooBig('saving this %.0f MB file (about %s elements) needs roughly %.1f GB of memory but only %.1f GB is available to the viewer (raise RVTPLAT_MEM_GB or close other programs)'
                     % (size / 2 ** 20, '%d' % rows if rows else '?', need / 2 ** 30, max(budget, 0) / 2 ** 30))


import contextlib
@contextlib.contextmanager
def _pre2024_open(src):
    """opening (loading) a 2020-2023 file is allowed while RVTBALLET_PRE2024_OPS=1; what can be SAVED is decided per op by _pre2024_gate"""
    y = None
    try:
        with open(src, 'rb') as f: head = f.read(8)
        if head == b'\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1':
            with open(src, 'rb') as f: y = _buf_year(f.read())
    except OSError: y = None
    if not (y in PRE2024_OPS and os.environ.get('RVTBALLET_PRE2024_OPS') == '1' or y in PRE2024_DEFAULT_SAVEAS): yield; return      # opening is read-only; what may be WRITTEN is decided per call by _pre2024_gate and enforced in _guard
    from savegate import adapters
    old = adapters.RVT_WRITABLE; adapters.RVT_WRITABLE = tuple(old) + (y,)
    try: yield
    finally: adapters.RVT_WRITABLE = old

class SaveSessions:
    """one savegate Doc per model id, opened lazily from the source .rvt (fingerprint taken at first use = load time)"""
    def __init__(self, cfg=None):
        self.docs = {}; self.ed = {}; self.busy = set(); self.progress = {}; self.applied = {}; self.derived = {}; import threading; self._lk = threading.RLock(); self._cfg = cfg
    @property
    def cfg(self):
        """Config(allow_overwrite from env RVTBALLET_ALLOW_OVERWRITE=1; the oracle gate stays on)"""
        if self._cfg is not None: return self._cfg
        sg = _import()
        if not sg: return None
        try: cap = int(float(os.environ.get('RVTBALLET_BACKUP_MAX_GB', '12')) * 2 ** 30)      # 20 full copies of a 1 GB model would fill the user's disk: cap the history (the oldest = state before the first overwrite and the newest are always kept)
        except ValueError: cap = 12 * 2 ** 30
        return sg.Config(allow_overwrite=os.environ.get('RVTBALLET_ALLOW_OVERWRITE') == '1', backup_max_bytes=max(cap, 0))
    @property
    def available(self): return _import() is not None
    def doc(self, mid, src, precheck=True):
        with self._lk: return self._doc(mid, src, precheck)
    def _doc(self, mid, src, precheck=True):
        sg = _import()
        if sg is None: raise RuntimeError('savegate is not installed')
        import stat as _st
        try: _m = os.stat(src).st_mode
        except OSError: _m = None
        if _m is not None and not _st.S_ISREG(_m): raise sg.UnsupportedVersion('%s is not a regular file (directory, FIFO or device); nothing can be saved' % os.path.basename(src))      # a FIFO would block the read forever
        d = self.docs.get(mid)
        if d is None or d.path != os.path.abspath(src):
            pass      # the memory estimate is enforced when a non-limited save starts (save_as / save_overwrite), not at open
            if d is not None: d.close(); self.docs.pop(mid, None)       # replaced: do not leak its journal
            from savegate import rvt_elements
            with _pre2024_open(src): d = sg.open_doc(src, _cached_adapter()(elements_fn=rvt_elements.elements), cfg=self.cfg)      # element-level verify
            if d.version == '?':          # an explicit adapter skips pick_adapter's refusal of non-Revit bytes
                d.close()
                if open(src, 'rb').read(8) == b'\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1': raise SourceDamaged('the model file is damaged (an OLE container whose Revit streams cannot be read); nothing was written')
                raise sg.UnsupportedVersion('%s is not a Revit file (unknown format, nothing can be saved)' % os.path.basename(src))
            self.docs[mid] = d
        return d
    def edits(self, mid):
        from .edit import Edits
        return self.ed.setdefault(mid, Edits())
    def info(self, mid, src):
        if not src or not os.path.exists(src): return {'available': self.available, 'open': False}
        if not self.available: return {'available': False, 'open': False}
        try: d = self.doc(mid, src)
        except Exception as e: return {'available': True, 'open': False, 'error': str(e)}
        fp = d.fingerprint
        return {'available': True, 'open': True, 'version': d.version, 'size': fp.size, 'sha256': fp.sha256[:12]}
    def close(self, mid=None):
        for k in ([mid] if mid else list(self.docs)):
            d = self.docs.pop(k, None)
            if d: d.close()


_MEMBER_WORKER = r"""
import sys, os, re, json
sys.path[:0] = [os.path.expanduser('~/rvt-research')]
import rvt_xcache
x = rvt_xcache.get_x_ro(sys.argv[1]); want = set(json.load(open(sys.argv[2])))
ids = lambda v: [int(m) for m in re.findall(r'\d+', str(v))]
def find(o, key, res):
    if isinstance(o, dict):
        for k, v in o.items():
            if k == key: res.append(v)
            else: find(v, key, res)
    elif isinstance(o, list):
        for v in o: find(v, key, res)
members = {}      # element id -> group ids: ElementGroup.m_pElemIdsPairSet lists the members; the group instance is itself flagged
for (e, c), r in x['recs'].items():
    if c != 'ElementGroup': continue
    mm = []; find(r.get('fields'), 'm_pElemIdsPairSet', mm); mem = []
    for v in mm: find(v, 'm_elementId', mem)
    for m in mem:
        for i in ids(m): members.setdefault(i, set()).add(e)
    members.setdefault(e, set()).add(e)
sysmem = {}      # c7x item 219: element id -> Rbs*System ids whose record names it (circuit member); deleting the last member leaves an empty system Revit removes at load
for (e, c), r in x['recs'].items():
    if c.startswith('Rbs') and c.endswith('System'):
        for i in set(ids(r.get('fields'))):
            if i in want and i != e: sysmem.setdefault(i, set()).add(e)
out = {}; hosting = {}      # host id -> elements whose m_hostId names it (a moved host leaves them behind: Revit's own MoveElement drags them along)
for (e, c), r in x['recs'].items():
    h = []; find(r.get('fields'), 'm_hostId', h)
    for v in h:
        for i in ids(v):
            if i < 2 ** 32 - 1 and i != e: hosting.setdefault(i, set()).add(e)
leveled = {}      # level id -> elements associated with it (m_assocLevelId / m_levelId / m_upperLevelId): Revit moves level-relative elements with a moved level, the writer moves the Level record only
for (e, c), r in x['recs'].items():
    if c == 'Level': continue
    for key in ('m_assocLevelId', 'm_levelId', 'm_upperLevelId', 'm_refLevelId', 'm_topLevelId', 'm_baseLevelId', 'm_idLevel', 'm_datumPlaneId', 'm_genElemId'):      # 2022 rst sample: m_refLevelId (132 instances), SketchPlane.m_datumPlaneId, StairsElement.m_topLevelId, DBViewPlan.m_genElemId referenced levels the old 3 keys missed
        t = []; find(r.get('fields'), key, t)
        for v in t:
            for i in ids(v):
                if i < 2 ** 32 - 1 and i != e: leveled.setdefault(i, set()).add(e)
nested = {}      # child id -> parent FamilyInstances listing it in m_subInstTable (nested sub-component): deleting the child alone leaves the parent's raw sub list dangling
for (e, c), r in x['recs'].items():
    t = []; find(r.get('fields'), 'm_subInstTable', t)
    for v in t:
        f = []; find(v, 'first', f)
        for w in f:
            for i in ids(w):
                if i < 2 ** 32 - 1 and i != e: nested.setdefault(i, set()).add(e)
parent_of = {}   # parent id -> child ids; Revit 2024 VM (rbnest1): a parent-only move leaves the nested children where they were (not re-derived on open)
for c_, ps in nested.items():
    for p_ in ps: parent_of.setdefault(p_, set()).add(c_)
joined = {}      # element id -> other elements named in its own m_affectedEdgesTags (joined walls: Revit rewrites the neighbours' end params / envelopes on a move, the writer moves only the wall; Site 2024 wall 1139388 touched 7 neighbours)
for (e, c), r in x['recs'].items():
    t = []; find(r.get('fields'), 'm_affectedEdgesTags', t)
    for v in t:
        f = []; find(v, 'first', f)
        for w in f:
            for i in ids(w):
                if i < 2 ** 32 - 1 and i != e: joined.setdefault(e, set()).add(i); joined.setdefault(i, set()).add(e)
for (e, c), r in x['recs'].items():      # geometry joins (m_geomJoined, Structural 2024 instance 607834 has 6): Revit re-cuts the joined partners on a move, the writer moves only the one record
    t = []; find(r.get('fields'), 'm_geomJoined', t)
    for v in t:
        f = []; find(v, 'm_elemId', f)
        for w in f:
            for i in ids(w):
                if i < 2 ** 32 - 1 and i != e: joined.setdefault(e, set()).add(i); joined.setdefault(i, set()).add(e)
for (e, c), r in x['recs'].items():      # FamilyInstance join/miter records (m_JoinInfo, m_otherInfoAtMiter name the other instance; Structural 2024: 4 targets such as 686385 were referenced only this way, so their move was not flagged)
    for key in ('m_JoinInfo', 'm_otherInfoAtMiter'):
        t = []; find(r.get('fields'), key, t)
        for v in t:
            f = []; find(v, 'm_elemId', f)
            for w in f:
                for i in ids(w):
                    if i < 2 ** 32 - 1 and i != e: joined.setdefault(e, set()).add(i); joined.setdefault(i, set()).add(e)
framed = {}      # support id -> instances whose m_refs.m_endStructId names it (beams framing into a column/wall end; Structural 2024: 59 accepted point-located columns carry 10-16 beams); Revit re-ends framing members on a support move, the writer moves one record (paired run mvcol24c pending: relax if Revit leaves the beams alone)
for (e, c), r in x['recs'].items():
    t = []; find(r.get('fields'), 'm_endStructId', t)
    for v in t:
        for i in ids(v):
            if i < 2 ** 32 - 1 and i != e: framed.setdefault(i, set()).add(e)
connected = {}   # element id -> MEP elements named in its own m_pConnectorManager m_arrRefs (Revit 2024 paired run, HVAC fitting move +1 ft: 24 connected duct/fitting records regenerated (GLine origin/endParams, MEPAnalyticalNode); the writer moves only the one instance, leaving the connected curves stale)
for (e, c), r in x['recs'].items():
    t = []; find(r.get('fields'), 'm_pConnectorManager', t)
    for v in t:
        f = []; find(v, 'm_arrRefs', f)
        for w in f:
            for i in ids(w):
                if i < 2 ** 32 - 1 and i != e: connected.setdefault(e, set()).add(i); connected.setdefault(i, set()).add(e)
dimmed = {}      # element id -> dimensions whose witness geomRef (m_elemId) names it (a moved wall leaves the dimension value stale until Revit regenerates)
for (e, c), r in x['recs'].items():
    if 'Dim' not in c: continue
    t = []; find(r.get('fields'), 'm_elemId', t)
    for v in t:
        for i in ids(v):
            if i < 2 ** 32 - 1 and i != e: dimmed.setdefault(i, set()).add(e)
cls_of = {e: c for (e, c) in x['recs']}
annot = {}      # target id -> annotation/rebar/alignment elements naming it via m_elemId (Snowdon Structural 2024: 630 SpotElevations name FamilyInstances; Revit recomputes their values on a move, the writer moves the instance only)
for (e, c), r in x['recs'].items():
    if not re.search(r'Spot|Rebar|Alignment|Tag|Callout|Annotation', c): continue
    t = []; find(r.get('fields'), 'm_elemId', t); find(r.get('fields'), 'm_linkInstOrHostId', t)      # IndependentTag names its host here (Electrical 2024: 6 tagged instances were unflagged)
    for v in t:
        for i in ids(v):
            if i < 2 ** 32 - 1 and i != e and cls_of.get(i) not in (None, 'Level'): annot.setdefault(i, set()).add(e)
gridded = {}     # grid id -> non-dimension elements whose GeomRef m_elemId names it (columns placed at grid intersections, constrained railings: Revit-made grid move on house3 2024 moved 6 columns and regenerated a railing; the writer moves the Grid record only)
for (e, c), r in x['recs'].items():
    if 'Dim' in c: continue
    t = []; find(r.get('fields'), 'm_elemId', t)
    for v in t:
        for i in ids(v):
            if i < 2 ** 32 - 1 and i != e and cls_of.get(i) == 'Grid': gridded.setdefault(i, set()).add(e)
attached = {}      # element id -> support ids named in its OWN m_refs[].m_endStructId (a beam end attached to a column/wall): Revit VM (Structural 2024 795822, end at 663713) MoveElement fails 'Can't keep elements joined' and rolls back; the support side is already reported as 'supports N framing member(s)'
for (e, c), r in x['recs'].items():
    if c != 'FamilyInstance' or e not in want: continue
    t = []; find(r.get('fields'), 'm_endStructId', t)
    for v in t:
        for i in ids(v):
            if i < 2 ** 32 - 1 and i != e: attached.setdefault(e, set()).add(i)
sketched = set()      # instances named as m_assocId by CurveElem / VarSketch curves (Structural 2024 774939/774940): Revit VM MoveElement of 774939 +1 ft ends 'RolledBack' (Revit itself refuses the move), the writer would produce a state Revit never makes
for (e, c), r in x['recs'].items():
    if c not in ('CurveElem', 'VarSketch'): continue
    t = []; find(r.get('fields'), 'm_assocId', t)
    for v in t:
        for i in ids(v):
            if i < 2 ** 32 - 1 and i != e: sketched.add(i)
gridtrk = set()      # instances with a NON-empty GridsForColumn entry in a GCSTracker m_colGridMap (column on a grid intersection): Revit VM (Structural 2024 column 606069 +1 ft) rewrote that entry (m_dist 0 -> 1, m_gridIntRefType 0 -> 1), the writer would leave it stale
for (e, c), r in x['recs'].items():
    if c != 'GCSTracker': continue
    t = []; find(r.get('fields'), 'm_colGridMap', t)
    for m in t:
        for en in (m if isinstance(m, list) else []):
            try:
                if en['second']['m_gridIntRefArray']: gridtrk.update(ids(en['first']))
            except (KeyError, TypeError): pass
for (e, c), r in x['recs'].items():      # c4x-rvtdiff 331: a column placed by the Revit API on a grid intersection has an EMPTY GridsForColumn entry but StructAttachInfo.m_oParentRefs naming the two Grids (Revit VM c4x_cgmv 2024: move +1 ft rewrites m_oParentRefs, m_interXparam and drops a ref; the writer left them stale, diff_cmp 'only API changes it')
    if c != 'FamilyInstance' or e not in want: continue
    t = []; find(r.get('fields'), 'm_oParentRefs', t)
    if not t: continue
    g = []; find(r.get('fields'), 'm_elemId', g)
    if any(i < 2 ** 32 - 1 and i != e and cls_of.get(i) == 'Grid' for v in g for i in ids(v)): gridtrk.add(e)
for (e, c), r in x['recs'].items():
    if e not in want: continue
    d = []; find(r.get('fields'), 'm_designOptionId', d); h = []; find(r.get('fields'), 'm_hostId', h)
    out.setdefault(str(e), []).append({'cls': c, 'groups': sorted(members.get(e, ())), 'options': [i for v in d for i in ids(v) if i < 2 ** 31], 'hosts': [i for v in h for i in ids(v) if i < 2 ** 32 - 1], 'hosting': len(hosting.get(e, ())), 'nested': sorted(nested.get(e, ())), 'children': sorted(parent_of.get(e, ())), 'joined': len(joined.get(e, ())), 'connected': len(connected.get(e, ())), 'framed': len(framed.get(e, ())), 'dimmed': len(dimmed.get(e, ())), 'leveled': len(leveled.get(e, ())), 'gridded': len(gridded.get(e, ())), 'annot': len(annot.get(e, ())), 'gridtrk': e in gridtrk, 'sketched': e in sketched, 'attached': sorted(attached.get(e, ())), 'sysmem': sorted(sysmem.get(e, ()))})
print(json.dumps(out))
"""


def membership(buf, eids):
    """{eid: [reasons]} for the edited elements: member of a group (m_groupId names an ElementGroup) or of a design option (m_designOptionId is a real id).
    Raises when the records cannot be read (callers treat that as 'unknown': refuse the in-place save)."""
    import subprocess, tempfile, json
    d = tempfile.mkdtemp(prefix='rvtballet-mem-')
    try:
        p = os.path.join(d, 'm.rvt')
        with open(p, 'wb') as f: f.write(buf)
        ip = os.path.join(d, 'ids.json')
        with open(ip, 'w') as f_ids: json.dump(sorted(int(e) for e in eids), f_ids)      # a file, not argv: a long id list exceeds the argument limit
        _h = _headroom_bytes(); _pre = None      # c5x-opusyears: same rule as the snapshot worker: an uncapped child next to a 6-8 GB parent can make the OOM killer take the viewer; capped, it fails with MemoryError -> RuntimeError -> callers treat it as 'unknown' (warning on SAVE AS, refusal in place)
        if _h is not None and sys.platform != 'win32':
            _lim = int(max(_cap_from_headroom(_h), 2 ** 28))
            def _pre():
                import resource; _hard = resource.getrlimit(resource.RLIMIT_AS)[1]; _l = _lim if _hard == resource.RLIM_INFINITY else min(_lim, _hard); resource.setrlimit(resource.RLIMIT_AS, (_l, _l))      # c1x-rvtsave: never ask for more than the inherited hard cap (that raised in preexec_fn and refused every in-place save under ulimit -v)
        r = subprocess.run([sys.executable, '-c', _MEMBER_WORKER, p, ip], capture_output=True, text=True, timeout=1800, preexec_fn=_pre, env=dict(os.environ, MALLOC_ARENA_MAX=os.environ.get('MALLOC_ARENA_MAX', '2')))
        if r.returncode:
            _e = (r.stderr.strip().splitlines() or ['?'])[-1][:150]
            if _h is not None and any(k in r.stderr for k in ('RUST_BACKTRACE', 'MemoryError', 'allocation', 'OpenBLAS')): _e += ' [probably not enough free memory for the check: close other programs and retry; nothing was written]'
            raise RuntimeError('group/design-option check failed: ' + _e)
        res = {}
        for e, recs in json.loads(r.stdout.strip().splitlines()[-1]).items():
            why = sorted({'group %d' % g for x in recs for g in x['groups']} | {'member of system %d' % m for x in recs for m in x.get('sysmem', [])} | {'design option %d' % o for x in recs for o in x['options']} | {'hosted on %d' % h for x in recs for h in x.get('hosts', [])} | {'nested in %d parent(s): %s' % (len(n), ','.join(str(i) for i in n)) for x in recs for n in [x.get('nested', [])] if n} | {'nesting parent of %d sub-component(s)' % len(n) for x in recs for n in [x.get('children', [])] if n} | {'joined to %d element(s)' % n for x in recs for n in [x.get('joined', 0)] if n} | {'joined family instance (%d)' % n for x in recs for n in [x.get('joined', 0)] if n and x.get('cls') == 'FamilyInstance'} | {'connected to %d MEP element(s)' % n for x in recs for n in [x.get('connected', 0)] if n} | {'supports %d framing member(s)' % n for x in recs for n in [x.get('framed', 0)] if n} | {'hosts %d element(s)' % n for x in recs for n in [x.get('hosting', 0)] if n} | {'dimensioned by %d dimension(s)' % n for x in recs for n in [x.get('dimmed', 0)] if n} | {'level constrains %d element(s)' % n for x in recs for n in [x.get('leveled', 0)] if n and x.get('cls') == 'Level'} | {'grid constrains %d element(s)' % n for x in recs for n in [x.get('gridded', 0)] if n} | {'referenced by %d annotation/rebar element(s)' % n for x in recs for n in [x.get('annot', 0)] if n} | {'on a grid intersection (GridsForColumn entry)' for x in recs if x.get('gridtrk')} | {'associated with sketch curves (m_assocId)' for x in recs if x.get('sketched')} | {'attached to support %s at an end' % ','.join(str(i) for i in x['attached']) for x in recs if x.get('attached')})
            if why: res[int(e)] = why
        return res
    finally:
        import shutil; shutil.rmtree(d, ignore_errors=True)


def survivor_parents(src_buf, nb):
    """[(survivor, list, deleted id)] for every element that survives a delete and still names a removed element in its header ElementParents
    lists (m_deletion / m_regenOnly / m_appearanceParents). Revit deletes such a survivor when it loads the file (c3x-opusjudge VM proof, rme_basic 2021
    dimensions 585317/585318), so the file opens clean but more vanishes than was deleted. Revit's own deletes drop the ids from the lists (17 twins).
    Runs tools/rvt_survivor_parents.py in a capped child; raises RuntimeError when it cannot check (callers refuse)."""
    import subprocess, tempfile, re as _re
    tl = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'tools', 'rvt_survivor_parents.py')
    d = tempfile.mkdtemp(prefix='rvtballet-surv-')
    try:
        pa, pb = os.path.join(d, 'a.rvt'), os.path.join(d, 'b.rvt')
        with open(pa, 'wb') as f: f.write(src_buf)
        with open(pb, 'wb') as f: f.write(nb)
        _h = _headroom_bytes(); _pre = None
        if _h is not None and sys.platform != 'win32':
            _lim = int(max(_cap_from_headroom(_h), 2 ** 28))
            def _pre():
                import resource; _hard = resource.getrlimit(resource.RLIMIT_AS)[1]; _l = _lim if _hard == resource.RLIM_INFINITY else min(_lim, _hard); resource.setrlimit(resource.RLIMIT_AS, (_l, _l))
        r = subprocess.run([sys.executable, tl, pa, pb], capture_output=True, text=True, timeout=1800, preexec_fn=_pre, env=dict(os.environ, MALLOC_ARENA_MAX=os.environ.get('MALLOC_ARENA_MAX', '2')))
        if r.returncode not in (0, 1) or 'RESULT' not in r.stdout: raise RuntimeError('survivor header check failed: ' + ((r.stdout + r.stderr).strip().splitlines() or ['?'])[-1][:150])
        return [(int(m.group(1)), m.group(3), int(m.group(2))) for m in _re.finditer(r'FAIL survivor (\d+) names deleted (\d+) in (\w+)', r.stdout)]
    finally:
        import shutil; shutil.rmtree(d, ignore_errors=True)


def outline_shift(src_buf, nb, eid):
    """{'base': {'outline': [...], 'zone': [...]}, 'out': ...} of element eid (tools/rvt_outline_shift.py in a capped child): the roof/floor move witness"""
    import subprocess, tempfile, json as _j
    tl = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'tools', 'rvt_outline_shift.py')
    d = tempfile.mkdtemp(prefix='rvtballet-ol-')
    try:
        pa, pb = os.path.join(d, 'a.rvt'), os.path.join(d, 'b.rvt')
        with open(pa, 'wb') as f: f.write(src_buf)
        with open(pb, 'wb') as f: f.write(nb)
        _h = _headroom_bytes(); _pre = None
        if _h is not None and sys.platform != 'win32':
            _lim = int(max(_cap_from_headroom(_h), 2 ** 28))
            def _pre():
                import resource; _hard = resource.getrlimit(resource.RLIMIT_AS)[1]; _l = _lim if _hard == resource.RLIM_INFINITY else min(_lim, _hard); resource.setrlimit(resource.RLIMIT_AS, (_l, _l))
        r = subprocess.run([sys.executable, tl, pa, pb, str(int(eid))], capture_output=True, text=True, timeout=1800, preexec_fn=_pre, env=dict(os.environ, MALLOC_ARENA_MAX=os.environ.get('MALLOC_ARENA_MAX', '2')))
        if r.returncode: raise RuntimeError(((r.stderr or r.stdout).strip().splitlines() or ['?'])[-1][:150])
        return _j.loads(r.stdout.strip().splitlines()[-1])
    finally:
        import shutil; shutil.rmtree(d, ignore_errors=True)


class Workshared(Exception):
    """in-place save of a workshared (central/local) model: the file carries worksets and a central link the writer does not maintain"""


def worksharing_state(buf):
    """BasicFileInfo 'Worksharing:' value ('Not enabled', 'Central', 'Local', ...) or None when it cannot be read"""
    import re, sys
    lib = os.environ.get('SAVEGATE_RVT_LIB') or os.path.expanduser('~/rvt-research/write-lab')
    if lib not in sys.path: sys.path.insert(0, lib)
    try:
        import cfb
        d = cfb.CFB(buf).streams()['BasicFileInfo'].data
    except Exception: return None
    for off in (0, 1):                     # the UTF-16 text starts at an odd offset in some years
        m = re.search(r'Worksharing:\s([^\r\n]*)', d[off:].decode('utf-16le', 'ignore'))
        if m: return re.split(r'Username:|[\x00-\x1f]', m.group(1))[0].strip()      # the next BasicFileInfo field can follow without a line break ('CentralUsername:')
    return None


class SourceDamaged(Exception):
    """the source holds a gzip member whose stored CRC32/ISIZE does not match its content (c7x-rvtwrite 2026-11-01: edited saves used to carry such a member silently)"""


def _ecc_bad_pages(d, rvtw):
    """indices of stored pages whose ECC fails (same test as the savegate gate); [] for XML/raw gzip streams or when ecc is unavailable"""
    try: import ecc
    except ImportError: return []
    if d[:5] == b'<?xml' or d[:2] == b'\x1f\x8b': return []
    full = len(d) // rvtw.PAGE_STORED
    bad = []; B = 32      # batches: check_many on all pages at once peaked at 10 x the stream size (196 MB for a 19 MB partition, item 137)
    for b0 in range(0, full, B):
        pg = [d[i * rvtw.PAGE_STORED:(i + 1) * rvtw.PAGE_STORED] for i in range(b0, min(full, b0 + B))]
        try: ok = ecc.check_many(pg)
        except AttributeError: ok = [ecc.check(q) for q in pg]
        bad.extend(b0 + j for j in range(len(pg)) if not ok[j])
    last = d[full * rvtw.PAGE_STORED:]
    if last and (ecc.params(len(last)) is None or not ecc.check(last)): bad.append(full)
    return bad


def _cfb_structure_bad(buf, ssz, nsec, nfat, dstart, ndif):
    """c7x-rvtread 98/100: VM-refused (Revit 2024) CFB header/directory flips the reader tolerates: FAT sector count (0x2c), first directory sector (0x30), first mini-FAT sector (0x3c), root entry type, sibling/child index out of range. Only the plain single-header case (no DIFAT) is checked."""
    import struct
    out = []
    try:
        if ndif != 0: return out
        if nfat > 109: return [('CFB header (FAT sector count)', 0)]
        per = ssz // 4
        fat = []
        for i in range(nfat):
            sec = struct.unpack_from('<I', buf, 76 + 4 * i)[0]
            if sec >= nsec: return out
            fat.extend(struct.unpack_from('<%dI' % per, buf, (sec + 1) * ssz))
        if sum(1 for e in fat if e == 0xFFFFFFFD) != nfat: out.append(('CFB header (FAT sector count)', 0))
        nds = (len(buf) - ssz + ssz - 1) // ssz      # c6x-rvtwrite 210: FAT entries of sectors BEYOND the end of the file must stay free (0xFFFFFFFF); a flipped one (free -> end-of-chain) was ACCEPTED on 2024 (second FAT sector, entries 267..)
        if any(e != 0xFFFFFFFF for e in fat[nds:]): out.append(('CFB FAT (an entry for a sector beyond the end of the file is not free)', 0))
        def chain(st):
            c, seen = [], set()
            while st < 0xFFFFFFFA:
                if st in seen or st >= len(fat): return None
                seen.add(st); c.append(st); st = fat[st]
            return c if st == 0xFFFFFFFE else None
        dch = chain(struct.unpack_from('<I', buf, 48)[0])
        if dch is None: out.append(('CFB header (directory start sector)', 0)); return out
        mstart, mcount = struct.unpack_from('<I', buf, 60)[0], struct.unpack_from('<I', buf, 64)[0]
        mch = chain(mstart) if mstart != 0xFFFFFFFE else []
        if mch is None or len(mch) > mcount:      # fewer than the header count is tolerated by Revit 2024 (VM, hdr3 0x40)
            out.append(('CFB header (mini-FAT start sector)', 0))
        raw = b''.join(buf[(c + 1) * ssz:(c + 2) * ssz] for c in dch)
        n = len(raw) // 128
        ent = [(raw[128 * i + 66], raw[128 * i + 67]) + struct.unpack_from('<III', raw, 128 * i + 68) for i in range(n)]      # type, color, left, right, child
        if not ent or ent[0][0] != 5: out.append(('CFB directory (root entry type)', 0)); return out
        bad_idx = any(any(x != 0xFFFFFFFF and x >= n for x in ((l, r, ch) if t != 2 else (l, r))) for t, c, l, r, ch in ent[1:]) or (ent[0][4] != 0xFFFFFFFF and ent[0][4] >= n)      # a stream's child field is unused: Revit 2024 opened dir_e2_child (VM)
        if bad_idx:
            out.append(('CFB directory (entry field)', 0)); return out      # VM: root left/right/color and any entry color are tolerated, so only child/sibling indices past the table are flagged
        owner = {}      # c7x-rvtread 102: cross-linked / short / overlong FAT chains of big streams that still parse
        for i in range(n):
            if raw[128 * i + 66] not in (2, 5): continue      # 5 = root: its chain is the mini stream container
            st, sz = struct.unpack_from('<I', raw, 128 * i + 116)[0], struct.unpack_from('<Q', raw, 128 * i + 120)[0]
            if sz < 4096 and i != 0: continue
            if i == 0 and sz == 0: continue
            if i == 0 and sz % 64: out.append(('CFB directory (root entry size is not a multiple of the 64-byte mini sector)', 0)); return out
            if i == 0 and mch is not None:      # c6x-rvtwrite 189: root size +256 (10240 -> 10496, still a multiple of 64 and inside the same sector count) was ACCEPTED: it must equal 64 * (highest used mini sector + 1) (127 of 127 corpus files exact)
                mf = [e for c in mch for e in struct.unpack_from('<%dI' % per, buf, (c + 1) * ssz)]; hi, bad_chain = 0, False
                for k in range(n):
                    if raw[128 * k + 66] != 2: continue
                    ssz_k = struct.unpack_from('<Q', raw, 128 * k + 120)[0]
                    if not 0 < ssz_k < 4096: continue
                    m, seen = struct.unpack_from('<I', raw, 128 * k + 116)[0], 0
                    while m < 0xFFFFFFFA and seen <= len(mf):
                        if m >= len(mf): bad_chain = True; break
                        hi = max(hi, m + 1); m = mf[m]; seen += 1
                if not bad_chain and sz != hi * 64: out.append(('CFB directory (root entry size does not match the mini stream extent)', 0)); return out
            ch = chain(st)
            if ch is None or len(ch) * ssz < sz or (len(ch) - 1) * ssz >= sz or any(owner.setdefault(c, i) != i for c in ch):
                out.append(('CFB FAT chain (stream %d)' % i, 0)); break
        for c in dch + (mch or []):
            if owner.setdefault(c, -1) != -1: out.append(('CFB FAT chain (directory overlaps stream)', 0)); break
        seen, stack = set(), [ent[0][4]]
        while stack:
            x = stack.pop()
            if x == 0xFFFFFFFF: continue
            if x in seen: out.append(('CFB directory (tree cycle)', 0)); break
            seen.add(x); stack += [ent[x][2], ent[x][3]]
            if ent[x][0] in (1, 5) and ent[x][4] != 0xFFFFFFFF: stack.append(ent[x][4])
    except Exception:
        pass
    return out


def source_damage(buf):
    """[(stream, member index)] of CRC-bad independent gzip members in the Partitions/* streams; [] when clean or when the check cannot run (a lower bound: gzcheck walks only the members it can frame; 0 false positives on 101 real partition streams of 77 corpus files)"""
    out = []
    try:
        import struct
        if len(buf) >= 28 and struct.unpack_from('<H', buf, 26)[0] not in (3, 4):      # c7x-rvtread 94: major-version high byte flipped; the reader loads it, Revit 2024 refuses (COleException 0x80030105)
            out.append(('CFB header (major version)', 0))
        if len(buf) >= 512 and buf[:8] != bytes.fromhex('d0cf11e0a1b11ae1'): out.append(('CFB header (signature)', 0))      # c5x-rvtread: one-byte flip at offset 0, Revit 2024 'could not be opened' (vm2.log), reader tolerated it
        # c7x-rvtread 97: VM verdicts on single-byte header flips (Revit 2024 refuses, reader loads): minicutoff 0x38..0x3b, minishift 0x20, DIFAT start 0x44 (no DIFAT sectors), unused DIFAT entries 0x60..0x1f0 not FREESECT
        if len(buf) >= 512 and buf[:8] == bytes.fromhex('d0cf11e0a1b11ae1'):
            ms, cut, nfat, dstart, ndif = struct.unpack_from('<H', buf, 32)[0], struct.unpack_from('<I', buf, 56)[0], struct.unpack_from('<I', buf, 44)[0], struct.unpack_from('<I', buf, 68)[0], struct.unpack_from('<I', buf, 72)[0]
            if ms != 6: out.append(('CFB header (mini sector shift)', 0))
            if buf[8:24] != bytes(16) or buf[34:40] != bytes(6) or struct.unpack_from('<I', buf, 52)[0] != 0 or struct.unpack_from('<H', buf, 28)[0] != 0xFFFE:      # c1x-rvtsave 182: single-byte flips here (CLSID, reserved, transaction signature, byte order) were accepted; 45 of 45 Revit-made corpus files have them zero / 0xFFFE
                out.append(('CFB header (reserved/CLSID/byte order)', 0))
            if cut != 4096: out.append(('CFB header (mini stream cutoff)', 0))
            if struct.unpack_from('<H', buf, 24)[0] != 62: out.append(('CFB header (minor version)', 0))      # c1x-rvtsave 187: minor version 0x3e in 369 of 369 Revit-made files; a flip to 0x7e: Revit 2024 VM refuses to open (OPEN False)
            if struct.unpack_from('<H', buf, 26)[0] == 4 and struct.unpack_from('<H', buf, 30)[0] == 12 and len(buf) >= 4096 and any(buf[512:4096]): out.append(('CFB header (v4 padding 512..4095 not zero)', 0))      # c1x-rvtsave 188: flips there were accepted as identity; 163 of 163 local CFB files have it zero (no Revit VM verdict)
            if ndif == 0 and dstart != 0xFFFFFFFE: out.append(('CFB header (DIFAT start)', 0))
            ssz = 1 << struct.unpack_from('<H', buf, 30)[0] if struct.unpack_from('<H', buf, 30)[0] in (9, 12) else 512
            nsec = max(1, len(buf) // ssz)
            if ndif > nsec or (ndif and dstart >= nsec): out.append(('CFB header (DIFAT sector count)', 0))      # c5x-rvtread: offset 72 flip, Revit 2024 'docfile has been corrupted'
            if nfat <= 109 and ndif == 0:      # c5x-rvtread: offset 76 flip, Revit 2024 'document can not be opened'; every listed FAT sector must be marked FATSECT (0xFFFFFFFD) inside the FAT itself
                per = ssz // 4
                dif = [struct.unpack_from('<I', buf, 76 + 4 * i)[0] for i in range(nfat)]
                def fatent(e):
                    k = e // per
                    if k >= nfat or dif[k] >= nsec: return None
                    off = (dif[k] + 1) * ssz + 4 * (e % per)
                    return struct.unpack_from('<I', buf, off)[0] if off + 4 <= len(buf) else None
                if any(e >= nsec or fatent(e) != 0xFFFFFFFD for e in dif): out.append(('CFB header (FAT sector index)', 0))
                else:      # c1x-rvtsave 183: one-byte flips of 'number of directory sectors' (v4) and 'number of mini FAT sectors' were accepted; both must equal the chain length (678 of 678 local files do)
                    def clen(s0):
                        n, s = 0, s0
                        while s < 0xFFFFFFFA and n <= nsec:
                            n += 1; s = fatent(s)
                            if s is None: return -1
                        return n
                    major, nd, ds, mst, nmini = struct.unpack_from('<H', buf, 26)[0], struct.unpack_from('<I', buf, 40)[0], struct.unpack_from('<I', buf, 48)[0], struct.unpack_from('<I', buf, 60)[0], struct.unpack_from('<I', buf, 64)[0]
                    if (nd != (clen(ds) if major == 4 else 0)) or nmini != (clen(mst) if mst < 0xFFFFFFFA else 0): out.append(('CFB header (directory/mini FAT sector count)', 0))
            if ndif == 0 and nfat <= 109 and any(struct.unpack_from('<I', buf, 76 + 4 * i)[0] != 0xFFFFFFFF for i in range(nfat, 109)):
                out.append(('CFB header (unused DIFAT entry)', 0))
            out.extend(_cfb_structure_bad(buf, ssz, nsec, nfat, dstart, ndif))
    except Exception:
        pass
    try:      # c7x-rvtread 96: BasicFileInfo has no checksum; a damaged '.' of the stored path extension makes Revit 2024 say 'not a valid .rte file' (0 of 78 corpus files lack the extension)
        import re
        from .edit import WL
        if WL not in sys.path: sys.path.insert(0, WL)
        import cfb
        bfi = cfb.CFB(bytes(buf)).streams().get('BasicFileInfo')
        if bfi is not None and not re.search(r'\.(rvt|rte|rfa|rft)', bytes(bfi.data).decode('utf-16le', 'ignore'), re.I):
            out.append(('BasicFileInfo (path extension)', 0))
        elif bfi is not None:      # c7x-rvtread 110: Revit 2024 'internal error' when the flag byte before the 'Autodesk Revit' string (offset j-5, always 0 in 117 files) is flipped; its u32 length (j-4) is 14..300
            _d = bytes(bfi.data); _j = _d.find('Autodesk Revit'.encode('utf-16le'))
            if _j >= 5 and (_d[_j - 5] != 0 or not 14 <= int.from_bytes(_d[_j - 4:_j], 'little') <= 300): out.append(('BasicFileInfo (structure)', 0))
    except Exception:
        pass
    try:
        from .edit import WL
        if WL not in sys.path: sys.path.insert(0, WL)
        import cfb, rvtw
        from .gzcheck import member_report
        try: _cf = cfb.CFB(bytes(buf)); _streams = _cf.streams()
        except Exception:      # c7x-rvtread 101: a FAT chain loop/flip made the walk raise and source_damage reported [] (clean); an unparseable container is damage
            if bytes(buf[:8]) == bytes.fromhex('d0cf11e0a1b11ae1'): out.append(('CFB (FAT chain unreadable)', 0))
            return out
        # c5x-opusupgrade 104c: two directory entries with the same name in one storage (invalid MS-CFB; 0 of 79 corpus/sample files) are read
        # differently by different readers (write-lab cfb takes the last, olefile the first): the edit could verify one copy while Revit reads the other
        _seen = {}
        for _e in _cf.entries:
            if _e is None or _e.type not in (1, 2): continue
            _key = (_cf.path(_e).rsplit('/', 1)[0] if '/' in _cf.path(_e).lstrip('/') else '', _e.name.upper())
            if _key in _seen: out.append(('CFB directory (duplicate name %s)' % _e.name, 0))
            _seen[_key] = 1
        for k, v in _streams.items():
            if k.startswith('Partitions/'):
                out.extend((k, i) for i in member_report(bytes(rvtw.Stream(v.data).payload))[1])
                out.extend((k + ' (page ECC)', i) for i in _ecc_bad_pages(v.data, rvtw))      # c7x-rvtread 62: zeroed/flipped bytes that gzip does not see
            elif k == 'Formats/Latest':      # c1x-rvtsave 188: not page-ECC'd, but a gzip stream; flips inside it were accepted as identity. 0 of 80 clean corpus/sample files fail the member CRC, 80 of 80 mid-stream flips detected
                out.extend((k + ' (gzip CRC)', i) for i in member_report(bytes(rvtw.Stream(v.data).payload))[1])
            elif k not in rvtw.PLAIN and not k.startswith('\x05') and k != 'Formats/Latest':
                if k.startswith('Global/'): out.extend((k + ' (gzip CRC)', i) for i in member_report(bytes(rvtw.Stream(v.data).payload))[1])      # c7x-rvtread 106: a flip inside Global/ElemTable etc. with the page ECC restamped passed every check; 0 of 360 clean Global streams (60 files) fail the member CRC      # c7x-rvtread 68: the other paged streams (Global/*, Contents..) carry page ECC too; the savegate gate checks them, SAVE AS did not
                # c5x-opusupgrade 100: a stream whose name Revit never writes (third-party data) is not page-ECC'd at all: still refused, but named for what it is
                lab = ' (page ECC)' if k.startswith('Global/') else ' (not a Revit stream)'
                out.extend((k + lab, i) for i in _ecc_bad_pages(v.data, rvtw))
        return out
    except Exception:
        return out


def _refuse_damaged(d):
    bad = source_damage(d.buf)
    if bad and all(k.endswith(' (not a Revit stream)') for k, _ in bad):
        raise SourceDamaged('refused: the file carries stream(s) that Revit does not write (%s, e.g. third-party data); saving such a file is not verified. Nothing was written.' % ', '.join(sorted({k[:-len(' (not a Revit stream)')] for k, _ in bad})))
    if bad: raise SourceDamaged('refused: the source file is already damaged (%d compressed block(s) in %s fail their checksum), so saving would carry the damage into the copy. Nothing was written.' % (len(bad), ', '.join(sorted({k for k, _ in bad}))))


class DiskError(Exception):      # maps to 507 disk_error in the server (same name as the savegate library's)
    pass


class GroupOrOption(Exception):
    """in-place save of an edit that touches a group (member or instance) or a design-option element"""


class OutputUnreadable(Exception):
    """the reader crashed while re-reading the produced bytes: the output is not trustworthy, nothing was written"""


def _guard(fn, *a, **k):
    sg = _import()
    d = a[0] if a else None
    if d is not None and str(getattr(d, 'version', '')) in PRE2024_OPS and not getattr(d, '_pre2024_ok', False):
        # c6x-opusyears: savegate checks the writable years only at OPEN; a 2020-2023 document opened by _pre2024_open would otherwise save ANY op, explicit
        # new_bytes or a limited-verification SAVE AS. Every write of such a document needs the per-op approval of _pre2024_gate for this exact call.
        _why = getattr(d, '_pre2024_why', None)
        if _why: raise sg.UnsupportedVersion('Revit %s file: %s. The file was not touched.' % (d.version, _why))
        raise sg.UnsupportedVersion('Revit %s file: only these edits can be saved for this year: %s (this save has another op, raw bytes, a no-op save or a limited verification). The file was not touched.'
                                    % (d.version, ', '.join(sorted(PRE2024_OPS[str(d.version)])) or 'none'))
    try: return fn(*a, **k)
    except (sg.SaveError, TooBig): raise
    except OSError as e:      # c5x-opusyears: same for a full disk inside savegate's write (it removes its own temp)
        if e.errno in _DISK_ERRNOS: raise DiskError('disk error while writing (%s); the source was not touched and no output was left. Free disk space and save again.' % e) from e
        raise
    except Exception as e:
        raise OutputUnreadable('the edited file could not be read back (%s: %s); nothing was written' % (type(e).__name__, e)) from e


def error_status(exc):
    """savegate exception -> (http status, machine code)"""
    n = type(exc).__name__
    if n == 'Bad' and 'no layout fits' in str(exc): return (409, 'source_damaged')      # writer could not lay out a damaged source
    return {'Conflict': (409, 'conflict'), 'GateClosed': (409, 'gate_closed'), 'OverwriteDisabled': (409, 'overwrite_disabled'),
            'Exists': (409, 'exists'), 'SaveError': (409, 'refused'), 'Locked': (423, 'locked'), 'VerifyFailed': (422, 'verify_failed'),
            'EditError': (400, 'edit_error'), 'LightVerifyFailed': (422, 'verify_failed'), 'LayoutChanged': (409, 'layout_changed'), 'TooBig': (507, 'too_big'), 'OutputUnreadable': (422, 'output_unreadable'), 'BadDest': (400, 'bad_dest'), 'StaleEdits': (409, 'stale_edits'), 'Workshared': (409, 'workshared'), 'ReadOnlyTarget': (409, 'read_only'), 'GroupOrOption': (409, 'group_or_option'), 'SourceDamaged': (409, 'source_damaged'), 'CloudPlaceholder': (409, 'cloud_placeholder'), 'NetworkFS': (409, 'network_fs'), 'HardLinked': (409, 'hard_linked'), 'UnsupportedVersion': (415, 'unsupported_version'), 'DiskError': (507, 'disk_error')}.get(n, (500, 'error'))


_UNTOUCHED = ("untouched", "not touched", "unchanged", "nothing was written", "nothing written", "not changed", "nothing was replaced", "not written")


def user_message(exc, status=None):
    """refusal text for the user: the error plus a plain statement that no file was changed (unless it already says so). Not for 5xx after the write started."""
    m = str(exc).rstrip(". ")
    if "the previous version was restored from its backup" in m and "RESTORE FAILED" not in m: return m + ". The previous version is back on disk (restored from the backup made before the save); nothing more to restore"
    if "cannot create lock file" in m and "Permission denied" in m: return "the folder of this file is read-only for you (no lock or temp file can be created there), so SAVE cannot work in place; the model file was not touched. Use SAVE AS to another folder or fix the folder permissions"      # c6x-rvtread 478
    if " WAS written but could not be read back" in m: return m + ". The copy is on disk but was not verified; open it before relying on it"      # c6x-rvtread 470: never append 'not touched' to this
    if "after rename" in m: return m + ". The file on disk WAS replaced and may be damaged; use RESTORE to bring back the previous version (the backup was made before the save)"      # found wrong after the replace: never claim it is untouched
    if "'member_span'" in m and type(exc).__name__ == 'VerifyFailed':      # growing/shrinking a text value re-lays out the rest of its data block: the safety check treats that wide change as unexpected (a safe refusal, not damage)
        return m + ". This edit changes the length of a stored value, which shifts other data in the same block, so it could not be proven safe and was refused; the model file was not touched. Try a replacement value of the same length"
    if 'delete changed the parameters of' in m and 'surviving element' in m:      # delete read-back guard: other elements refer to the deleted one
        return m.rstrip('. ') + ". Other elements in the model depend on the element you tried to delete (for example views on a level), so deleting it would silently change them; nothing was changed. Remove or re-assign the dependent elements first"
    if any(w in m.lower() for w in _UNTOUCHED): return m
    return m + ("; the model file was not touched" if (status or 0) < 500 or type(exc).__name__ == "DiskError" else "")


def result_json(r):
    out = {'ok': True, 'dest': r.dest, 'size': r.size, 'sha256': r.sha256[:12], 'backup': r.backup, 'version': r.version,
           'elapsed': round(r.elapsed, 3), 'verify': r.report}
    w = [str(x) for x in ((r.report or {}).get('warnings') or [])]      # e.g. 'another program changed the file in the last moment before it was replaced': must reach the user, not stay inside verify
    if w: out['warnings'] = w
    return out


def _stage(ss, mid, text):
    import time
    p = ss.progress.setdefault(mid, {'t0': time.time()}); p['stage'] = text; p['t'] = time.time()


def _drop_reader_caches():
    """the reader libraries keep per-path state (decoded records) that a save never reuses: every apply / read-back works on a fresh temp path"""
    for mn, names in (('rvt_geometry', ('_ctx', '_docs', '_DO_CACHE')), ('rvt_fast', ('_SHARED', '_G103', '_W'))):
        m = sys.modules.get(mn)
        for n in names:
            c = getattr(m, n, None) if m else None
            if isinstance(c, dict): c.clear()


def _unused_minifat_changed(b, ref):
    """c6x-rvtwrite 247: mini FAT entries past the mini stream's last mini sector (root size // 64) are read by nothing; a flip at mini FAT byte 2564 (entry 641 of 1024, 2024 .rte) was ACCEPTED (PADDING_ONLY). Each must be FREESECT (0xFFFFFFFF), zero (what the writer's cfb.write fills in; Revit opened such files, VM) or equal to the same entry of ref. Returns 'entry N' or ''."""
    try:
        from .edit import WL
        if WL not in sys.path: sys.path.insert(0, WL)
        import cfb
        c, r = cfb.CFB(b), cfb.CFB(ref)
        used = c.entries[0].size // c.mss
        for i in range(used, len(c.minifat)):
            v = c.minifat[i]
            if v not in (0xFFFFFFFF, 0) and not (i < len(r.minifat) and v == r.minifat[i] and i >= r.entries[0].size // r.mss): return 'entry %d' % i
    except Exception:
        return ''
    return ''


def _unused_dir_changed(b, ref):
    """c6x-rvtwrite 240: an unused (type 0) directory entry is read by nothing; flipping the top byte of its size field (offset 127) was ACCEPTED on 15 of 15 unused entries of a 2024 .rte. Each unused entry must be all zero or equal to the same slot of ref. Returns 'entry N' or ''."""
    try:
        from .edit import WL
        if WL not in sys.path: sys.path.insert(0, WL)
        import cfb, struct
        def entries(x):
            c = cfb.CFB(x); ds = struct.unpack_from('<I', x, 48)[0]; out = []; n = 0
            while ds < 0xFFFFFFF0 and n <= c.nsectors:
                base = (ds + 1) * c.ss
                out += [x[base + 128 * k: base + 128 * k + 128] for k in range(c.ss // 128)]; ds = c.fat[ds]; n += 1
            return out
        eb, er = entries(b), entries(ref)
        for i, e in enumerate(eb):
            if e[66] == 0 and any(e) and (i >= len(er) or e != er[i]): return 'entry %d' % i
    except Exception:
        return ''
    return ''


def _slack_changed(b, ref):
    """first stream path whose last-sector tail (bytes after the stream end) differs from the same stream's tail in ref and is not all zero; '' if none. Regular-sector and mini-stream tails (c6x-rvtwrite 238)."""
    try:
        from .edit import WL
        if WL not in sys.path: sys.path.insert(0, WL)
        import cfb
        c, r = cfb.CFB(b), cfb.CFB(ref)
        def tails(x, cc):
            out = {}
            for e in cc.entries:
                if e.type != 2: continue
                if e.size >= cc.cutoff:
                    if e.size % cc.ss == 0: continue
                    s, last, n = e.start, None, 0
                    while s < 0xFFFFFFF0 and n <= cc.nsectors:
                        last = s; s = cc.fat[s]; n += 1
                    if last is None: continue
                    a = (last + 1) * cc.ss + e.size % cc.ss
                    out[cc.path(e)] = x[a:(last + 2) * cc.ss]
                elif e.size and e.size % cc.mss and cc.ministream is not None:      # mini stream: the tail of its last 64-byte mini sector (c6x-rvtwrite 238: 14 of 26 tail flips were accepted before)
                    s, last, n = e.start, None, 0
                    while s < 0xFFFFFFF0 and n <= len(cc.minifat):
                        last = s; s = cc.minifat[s]; n += 1
                    if last is None: continue
                    out[cc.path(e)] = bytes(cc.ministream[last * cc.mss + e.size % cc.mss:(last + 1) * cc.mss])
            return out
        tb, tr = tails(b, c), tails(ref, r)
        for k, v in tb.items():
            if v != tr.get(k) and any(v): return k
    except Exception:
        return ''
    return ''


def _empty_members_new(b, ref):
    """c2x-opusadds q62: a partition gzip member that decodes to 0 bytes in the output but not in the source. Escape found: deleting our own floor ADD
    (its records filled 3 members of their own) emptied those members but kept them; decoded content equalled the vendor file, verify passed, and
    Revit 2025 refused to open it (CorruptModelException 'needs to be recovered', VM c2x-q62j). Returns 'stream member k' or ''; fails closed ('?')
    when a changed partition cannot be decoded."""
    try:
        from .edit import WL
        if WL not in sys.path: sys.path.insert(0, WL)
        import cfb, rvtw, wlpart
        a = cfb.CFB(ref).streams(); o = cfb.CFB(b).streams()
        for k in o:
            if not k.startswith('Partitions/') or (k in a and a[k].data == o[k].data): continue
            mo = wlpart.Partition(rvtw.Stream(o[k].data)).mem
            ma = wlpart.Partition(rvtw.Stream(a[k].data)).mem if k in a else []
            for i, m in enumerate(mo):
                if len(m['raw']) == 0 and not (i < len(ma) and len(ma[i]['raw']) == 0): return '%s member %d' % (k, i)
    except Exception as x:
        return '? (%s)' % str(x)[:60]
    return ''


def _refuse_bad_output(nb, ref=None):
    """c7x-rvtread 107: the writer's own output must pass the same CFB header/directory/FAT-chain structure check as a source (5 ms); a broken container is never written"""
    import struct
    b = bytes(nb)
    if len(b) < 512 or b[:8] != bytes.fromhex('d0cf11e0a1b11ae1'): return
    ssz = 1 << struct.unpack_from('<H', b, 30)[0] if struct.unpack_from('<H', b, 30)[0] in (9, 12) else 512
    bad = _cfb_structure_bad(b, ssz, max(1, len(b) // ssz), struct.unpack_from('<I', b, 44)[0], 0, struct.unpack_from('<I', b, 72)[0])
    if bad: raise OutputUnreadable('the edited file has a damaged container structure (%s); nothing was written' % bad[0][0])
    if ref is not None and os.environ.get('RVTBALLET_SLACK_GATE', '1') == '1':      # c6x-rvtwrite 236: the unused tail of a stream's last sector is read by nothing, so a flip there passed every check (PADDING_ONLY, Precast 2026 span fuzz 235); it must equal the source's tail or be zero
        sl = _slack_changed(b, bytes(ref))
        if sl: raise OutputUnreadable('the edited file has changed unused bytes after the end of stream %s; nothing was written' % sl)
        if len(b) > 512 and len(ref) > 512 and b[:8] == ref[:8] and struct.unpack_from('<H', b, 30)[0] == 12 and (b[512:4096] != ref[512:4096] and any(b[512:4096])):      # c6x-rvtwrite 248: v4 header sector bytes 512..4095 are padding read by nothing (random flip at 1549 accepted); zero or equal to the source
            raise OutputUnreadable('the edited file has changed header padding (bytes 512..4095); nothing was written')
        um = _unused_minifat_changed(b, bytes(ref))
        if um: raise OutputUnreadable('the edited file has a changed unused mini FAT entry (%s); nothing was written' % um)
        ud = _unused_dir_changed(b, bytes(ref))
        if ud: raise OutputUnreadable('the edited file has changed bytes in an unused directory entry (%s); nothing was written' % ud)
        em = _empty_members_new(b, bytes(ref))
        if em: raise OutputUnreadable('the edited file has an empty compressed member (%s): Revit refuses such files; nothing was written' % em)
    if os.environ.get('RVTBALLET_OUTPUT_GATE', '1') == '1':      # c6x-rvtread 2026-11-11: the output must also pass the full source gate (page ECC, gzip CRCs, member tiling, header rules): with only the container check a restamped deflate corruption in a member was ACCEPTED by save_as (10 of 12 injected, verify on)
        sg = _import(); from savegate.adapters import RvtAdapter
        try: dm = RvtAdapter().source_damage(b, ref=ref) if os.environ.get('RVTBALLET_OUTPUT_GATE_REF', '0') == '1' else RvtAdapter().source_damage(b)      # ref mode (opt-in) skips streams identical to the gate-clean source; measured: NOT faster (7.6 s vs 5.5 s CPU on a 26 MB Snowdon edit), so the full scan is the default
        except TypeError: dm = RvtAdapter().source_damage(b)      # older savegate without the ref argument
        dm = [x for x in dm if not x.startswith('the file has ')]      # trailing bytes after the last sector: refused by the verify step with its own, specific code (test_save_trailing_garbage)
        if dm: raise OutputUnreadable('the edited file fails the damage check (%s); nothing was written' % dm[0][:120])


_DISK_ERRNOS = (28, 27, 122, 30, 5)      # ENOSPC, EFBIG, EDQUOT, EROFS, EIO


def _pending(ss, mid, d, new_bytes, manifest, light=False):
    """c5x-opusyears: a full disk / write limit while the edit writes its temp copies escaped SAVE AS as a bare OSError (HTTP 500 'error'): report DiskError (507)"""
    try: r = _pending_core(ss, mid, d, new_bytes, manifest, light)
    except OSError as e:
        if e.errno in _DISK_ERRNOS: raise DiskError('disk error while applying the edits (%s); the file was not touched and nothing was written. Free disk space and save again.' % e) from e
        raise
    if str(getattr(d, 'version', '')) in PRE2024_OPS and str(getattr(d, 'version', '')) not in PRE2024_RECUT_YEARS and os.environ.get('RVTBALLET_PRE2024_RECUT') != '1':
        rc = member_recuts(d.buf, r[0])
        if rc is None or rc:
            raise LayoutChanged('Revit %s: this edit makes a record grow past the partition member size limit, so the writer would re-cut %s; Revit %s acceptance of re-cut members is not proven yet (Revit VM), the file was not touched and nothing was written. Use a shorter value.'
                                % (d.version, ('%d member boundaries in %s' % (len(rc[0][1]), rc[0][0])) if rc else 'members (the layout check could not run)', d.version))
    elif str(getattr(d, 'version', '')) in ('2024', '2025', '2026') and os.environ.get('RVTBALLET_PRE2024_RECUT') != '1':
        # c4x-rvtwrite2 item 145: a long value on 2025 Facades re-cut a partition (member count 116 -> 117) and only the gate's raw 'verify_failed' text refused it; say it plainly, before the gate
        rc = member_recuts(d.buf, r[0])
        from . import edit as _ed2
        cnt = [x for x in (rc or []) if x[1] and x[1][0] >= 0 and x[0] not in _ed2.DROPPED_MEMBERS and _member_count_changed(d.buf, r[0], x[0])]      # c2x-opusadds q78: declared member drops are judged by savegate members_dropped (exact count), not refused here
        if cnt:
            raise LayoutChanged('Revit %s: this edit makes a record grow past the partition member size limit, so the writer would add a member to %s; adding members is not proven safe in Revit %s yet, the file was not touched and nothing was written. Use a shorter value.' % (d.version, cnt[0][0], d.version))
    return r


def _member_count_changed(src_bytes, out_bytes, stream):
    try:
        from .edit import WL
        if WL not in sys.path: sys.path.insert(0, WL)
        import cfb, rvtw, wlpart
        a = cfb.CFB(src_bytes).streams()[stream].data; b = cfb.CFB(out_bytes).streams()[stream].data
        return len(wlpart.Partition(rvtw.Stream(a)).mem) != len(wlpart.Partition(rvtw.Stream(b)).mem)
    except Exception:
        return False


# Revit years whose member RE-CUTS are allowed by default (c4x-opusyears 2026-11-23). EMPTY until a year has >= 3 Autodesk files VM-green with re-cut
# product-path outputs (rules (b)(c)(d) enforced by _frame_check). Evidence so far (j68A, guard bypassed): 2020 rst_basic + Commercial 4/4 PASS,
# 2021 rst_basic 2/2 PASS (+ j65 Construction research cascade); third file per year (Residential 2020, Technical_school 2021-2023) pending.
# c7x-opusyears 2026-11-24: 2020 has 3 files (rst_basic 2/2, Commercial 2/2, Residential 2/2 j68D) -> listed. 2021-2023: 2 files each PASS
# (rst_basic, Arch_Link; j68A/C, j77), Technical_school pending (j68E).
# c4x-opusyears 2026-11-24: j68E Technical_school 2021/2022/2023 re-cuts 6/6 PASS -> 3 Autodesk files per year VM-green -> 2021-2023 listed.
PRE2024_RECUT_YEARS = {'2020', '2021', '2022', '2023'}


def member_recuts(src_bytes, out_bytes):
    """c5x-opusyears: partition members whose START moved (the previous member changed size and its overflow was carried in = a re-cut): [(stream, [member indexes])], None when the
    check could not run. Found: a 4000-char Comments on Construction 2021/2022/2023 re-cuts 26/2/16 members (131072 B member limit); 2022/2023 passed the gate, Revit 2020-2023 proof pending."""
    try:
        from .edit import WL
        if WL not in sys.path: sys.path.insert(0, WL)
        import cfb, rvtw, wlpart
        a = cfb.CFB(src_bytes).streams(); b = cfb.CFB(out_bytes).streams(); out = []
        for k in a:
            if not k.startswith('Partitions/') or k not in b or a[k].data == b[k].data: continue
            ma = wlpart.Partition(rvtw.Stream(a[k].data)).mem; mb = wlpart.Partition(rvtw.Stream(b[k].data)).mem
            if len(ma) != len(mb): out.append((k, list(range(min(len(ma), len(mb)), max(len(ma), len(mb)))))); continue
            moved = [i for i in range(1, len(ma)) if len(ma[i - 1]['raw']) != len(mb[i - 1]['raw']) and bytes(ma[i]['raw'][:64]) != bytes(mb[i]['raw'][:64])]
            if moved: out.append((k, moved))
        return out
    except Exception:
        return None


def _pending_core(ss, mid, d, new_bytes, manifest, light=False):
    """bytes + manifest of the recorded edits replayed on the loaded bytes (explicit new_bytes win). light=True (limited verification of models too big for the element dump): the full reader read-back and the derived-echo scan
    (two whole-model reader dumps, 10+ GB on a 64 MB project) are replaced by a record-level read-back of the edited elements only"""
    if new_bytes is not None: return new_bytes, manifest or {}
    from .edit import apply_full, Edits
    from .edit import compose
    e = ss.edits(mid); ops = list(e.ops); ss.applied[mid] = len(ops)
    from . import edit as _ed
    _ed.MOVE_EXTRA[:] = []
    _ed.HDR_DROPS.clear(); _ed.ROOM_HOLDERS[:] = []      # c3x-opusjudge: filled by the room-delete cascade during apply_full
    nb, deleted = apply_full(d.buf, ops)
    if _ed.ASM_MOVED:      # c4x-rvtdiff 144: the writer moved a whole nested assembly (parent + sub-components) for one move op: declare every other member as its own move so the gate checks each one
        ops = ops + [{'op': 'move', 'eid': _m, 'dx': _dx, 'dy': _dy, 'dz': _dz, 'via_assembly': True} for _m, _dx, _dy, _dz in _ed.ASM_MOVED if _m not in {o.get('eid') for o in ops}]
    m = Edits(); m.ops = ops; cops = compose(ops)
    if light: _light_readback(d.buf, nb, cops)
    else: _readback(d.buf, nb, cops)
    _frame_check(d.buf, nb)
    mf = m.manifest(deleted); echoes = [] if light else derived_echoes(d.buf, nb, cops)
    if _ed.COPAIR_DONE: mf['modified'] = sorted(set(mf['modified']) | {'el:%d' % s for s in _copair_readback(d.buf, nb, _ed.COPAIR_DONE)})      # c4x-opusyears 227: FamSymSurrogate co-renamed with its type (strict VM twins j208/j210 PASS); was refused at SAVE as undeclared
    if _ed.MOVE_EXTRA: mf['modified'] = sorted(set(mf['modified']) | {'el:%d' % h for h in _ed.MOVE_EXTRA})      # c7x-opusmoves: roof/floor move rewrites its sketch and boundary lines (Revit twin: exactly these)
    if _ed.ROOM_HOLDERS: mf['modified'] = sorted(set(mf['modified']) | {'el:%d' % h for h in _ed.ROOM_HOLDERS})      # room-delete cascade rewrote the plan holder's PlanTopology list (one validated 73-byte entry; member digests still pin the bytes)
    if _ed.HDR_DROPS: mf['header_parent_drops'] = {str(k): v for k, v in _ed.HDR_DROPS.items()}      # c2x-opusmoves: survivors whose header parent lists lose exactly the deleted ids (savegate _hl_parent_drop_ok checks the bytes)
    from .edit import last_dirty_members, BACKEND
    dm = last_dirty_members() if BACKEND() == 'rvtedit' and os.environ.get('RVTBALLET_DIRTY_MEMBERS', '1') == '1' else None
    _drop_reader_caches()
    if _ed.DROPPED_MEMBERS: mf['members_dropped'] = {k: list(v) for k, v in _ed.DROPPED_MEMBERS.items()}      # c2x-opusadds q78: lab RVTBALLET_DROP_EMPTY_MEMBERS=1; savegate realigns the source members (dm is already in output indexing)
    if dm: mf['dirty_members'] = dm      # savegate refuses any member outside this set that differs from the source
    if dm and len(cops) == 1 and cops[0].get('op') in ('move', 'rotate', 'set_num') and os.environ.get('RVTBALLET_SPAN_RULE', '1') == '1': mf['member_span_max'] = 2048 if str(getattr(d, 'version', '2024')) in ('2024', '2025', '2026') else 8192
    from .edit import WALLROT      # isolated-wall rotate (Revit witness c1xwiso26): whole record + item rewritten (span 6859 B, ~300 changed bytes in ~110 runs): widened for this op only, the exact-range rule below still applies
    if WALLROT[0] and mf.get('member_span_max') and len(cops) == 1 and cops[0].get('op') == 'rotate': mf['member_span_max'] = 8192      # one same-length placement edit: the changed bytes of a member stay in one small window (measured <= 531 B); a flip elsewhere in the member is refused
    if dm and cops and all(c.get('op') in ('move', 'rotate', 'set_string', 'set_num', 'delete', 'change_type', 'set_type_num', 'set_link_path') for c in cops) and os.environ.get('RVTBALLET_FROZEN_STREAMS', '1') == '1':
        mf['frozen_streams'] = True
        if any(c.get('op') == 'delete' for c in cops): mf['frozen_except'] = ['Global/ElemTable', 'Global/Latest']      # delete drops the element from the element table AND from the Latest id-lists (Revit's own Delete does both: ~/c2x-diff/del1; the writer left the id dangling until c4x-rvtdiff 2026-11-08)      # these ops never touch a non-partition stream (measured: ws_move, ws_mark, ws_level outputs identical in every Global/* stream, BasicFileInfo, Contents, Formats); the gate then requires them byte-identical (a flip in Global/DocumentIncrementTable was ACCEPTED before)
        if dm and len(cops) == 1 and cops[0].get('op') == 'delete' and len(deleted) == 1 and not _ed.ROOM_HOLDERS and os.environ.get('RVTBALLET_CUT_RULE', '1') == '1': mf['member_pure_cut'] = True      # c2x-rvtsave: each changed dirty member must be the source with ONE span removed (a flip inside the declared member was accepted)
    if mf.get('member_span_max') and len(cops) == 1 and cops[0].get('op') in ('move', 'rotate') and os.environ.get('RVTBALLET_DIFF_BUDGET', '1') == '1': mf['member_diff_bytes_max'] = 256 if cops[0].get('op') == 'move' else 768; mf['member_diff_runs_max'] = 16 if cops[0].get('op') == 'move' else 40
    if WALLROT[0] and mf.get('member_span_max') and len(cops) == 1 and cops[0].get('op') == 'rotate' and 'member_diff_bytes_max' in mf: mf['member_diff_bytes_max'] = 1024; mf['member_diff_runs_max'] = 200
    if _ed.MOVE_EXTRA and mf.get('member_span_max') and len(cops) == 1 and cops[0].get('op') == 'move':      # c7x-opusmoves: a roof/floor move rewrites origins in 6-7 records and their zone caches (Revit twins: up to ~10 KB apart in a member, 300+ changed bytes); the exact writer byte runs (member_diff_ranges + member_raw_sha256 below) stay the bound
        mf['member_span_max'] = 65536; mf['member_diff_bytes_max'] = 4096; mf['member_diff_runs_max'] = 1024
    if dm and len(cops) == 1 and cops[0].get('op') == 'set_string' and os.environ.get('RVTBALLET_SPAN_RULE', '1') == '1': mf['member_span_max'] = 8192 + 512 + 2 * len(str(cops[0].get('value', '')))      # string edit re-lays the record out: measured prefix/suffix windows: HVAC 1087-2422, Structural 2024 4794-6248 (25 elements in 3 files), 400 same length; widest 6248, a false refusal is the safe direction
    if mf.get('member_span_max') and len(cops) == 1 and cops[0].get('op') in ('move', 'rotate', 'set_num', 'set_string') and os.environ.get('RVTBALLET_RANGE_RULE', '1') == '1':      # set_string added (c2x-rvtsave item 101: equal-length Mark edit accepted in-member window flips)
         # c2x-rvtsave: exact writer byte runs per equal-length dirty member (a flip next to the edit inside the span window was accepted)
        from .edit import member_diff_ranges
        mf['member_diff_ranges'] = member_diff_ranges(d.buf, nb, dm)
        from .edit import member_raw_digests
        mf['member_raw_sha256'] = member_raw_digests(nb, dm)
    if dm and cops and 'member_raw_sha256' not in mf and os.environ.get('RVTBALLET_DIGEST_RULE', '1') == '1':      # c2x-rvtsave 107: every other op that declares dirty members (delete, change_type, set_type_num, multi-op, ...) is pinned to the writer's own output too
        from .edit import member_raw_digests
        mf["member_raw_sha256"] = member_raw_digests(nb, dm)
    if dm and len(cops) == 1 and cops[0].get('op') == 'set_string' and cops[0].get('field') == 'FamilyBase.m_name' and mf.get('member_span_max') and _ed.FAMRENAME_DONE:      # c4x-opusyears 238
        _w = _famrename_span(d.buf, nb, dm, _ed.FAMRENAME_DONE)
        if _w: mf['member_span_max'] = max(mf['member_span_max'], _w)
    _declare_bucket0(mf)
    if _ed.VP_UNPLACED and not light:      # c6x-opusyears: the view of a deleted Viewport leaves its sheet; declare it ONLY when its reader change is exactly the sheet readouts going empty
        _g = lambda x: (x.get('params', x) if isinstance(x, dict) else {}); _a, _b = _read_params(d.buf), _read_params(nb); _dl = {int(str(x).replace('el:', '')) for x in deleted}
        _cand = set(_ed.VP_UNPLACED) | ({v for v in _a if v in _b and v not in _dl} if _ed.ROOM_HOLDERS or _ed.HDR_DROPS else set())      # c7x-opusmoves: a SHEET delete un-places several views and their related elements (HVAC 2024 1363532: 1363465/1363468 readouts only); every survivor whose change is exactly the sheet readouts going empty is declared, as the delete drift check (_sheet_unplace_only) already accepts
        echoes = list(echoes) + sorted(v for v in _cand if v not in _dl and v in _a and v in _b and _g(_a[v]) != _g(_b[v]) and _sheet_unplace_only(_g(_a[v]), _g(_b[v]), True, v))
    if echoes: mf['modified'] = sorted(set(mf['modified']) | {'el:%d' % i for i in echoes}); ss.derived[mid] = len(echoes)
    else: ss.derived.pop(mid, None)
    return nb, mf


def _declare_bucket0(mf):
    """id-0 bucket: records the reader decodes with id 0 are heuristic ghosts that overlap the writer's patched placement/field copies, so their decode flips whenever nearby bytes change (real 2024 file f31: el:0 changed on every
    edit although Revit opens the output clean and reads it correctly). The byte-level bounds (dirty_members + member_span_max) stay the safety net for them, so the bucket is declared only when those bounds are active."""
    if mf.get('member_span_max') and mf.get('dirty_members') and os.environ.get('RVTBALLET_BUCKET0', '1') == '1': mf['modified'] = sorted(set(mf.get('modified', ())) | {'el:0'})
    return mf




def _famrename_span(src_buf, nb, dm, done):
    """c4x-opusyears 238: a family rename rewrites the family and its surrogate in ONE partition, often far apart (2024 Construction template:
    167 KB), and the length change re-cuts every member in between, so the gate's one-window span rule refuses it. Prove instead that the
    dirty partition (all members concatenated) equals the source rebuilt INDEPENDENTLY here: in each of the 2 records the counted UTF-16 name
    field replaced by the new name, the record length (header and the next record's back-link) and the record's Adler32 restamped, every other
    byte identical. Only then return a span covering both records (else None: the normal rule stays and refuses)."""
    import cfb, rvtw, wlpart, struct, zlib, tempfile, shutil
    from . import edit as _ed
    if len(done) != 1 or len(dm) != 1: return None
    _f, old, new = done[0]
    for pth in (_ed.EL, _ed.WL, os.path.expanduser('~/rvt-research')):
        if pth not in sys.path: sys.path.insert(0, pth)
    import rvtedit
    td = tempfile.mkdtemp(prefix='rvtballet-famspan-'); saved = os.environ.get('PART')
    try:
        sp = os.path.join(td, 'a.rvt'); open(sp, 'wb').write(src_buf)
        os.environ.pop('PART', None); pr = rvtedit.Edit(sp); lp = pr.latest_partition(_f); del pr
        if lp: os.environ['PART'] = str(lp)
        e = rvtedit.Edit(sp); W = e.g.e.m.IDW; hs = 12 + W; recs = []
        sur = [x for x in (_ed.COPAIR_DONE or ()) if x[1] == _f]
        if len(sur) != 1: return None
        for eid, fld in ((_f, 'FamilyBase.m_name'), (sur[0][0], 'FamilySurrogateBase.m_name')):
            pn, i, r, log, q = e.g.e.trace(eid); ent = [l for l in log if l[1] == fld]
            if len(ent) != 1 or ent[0][4] != old: return None
            recs.append((pn, i, q, ent[0][2], ent[0][3]))
        del e
    except Exception: return None
    finally:
        shutil.rmtree(td, ignore_errors=True)
        if saved is None: os.environ.pop('PART', None)
        else: os.environ['PART'] = saved
    pn = recs[0][0]
    if recs[1][0] != pn or pn not in dm: return None
    a, b = cfb.CFB(src_buf).streams(), cfb.CFB(nb).streams()
    A = b''.join(bytes(m['raw']) for m in wlpart.Partition(rvtw.Stream(a[pn].data)).mem); B = b''.join(bytes(m['raw']) for m in wlpart.Partition(rvtw.Stream(b[pn].data)).mem)
    X = bytearray(A); nm = rvtedit._u16(new); om = rvtedit._u16(old)
    for _p, i, q, f0, f1 in sorted(recs, key=lambda t: -t[1]):
        if bytes(A[f0:f1]) != om or not (i < f0 < f1 <= q): return None
        rec = bytearray(A[i:q]); rec[f0 - i:f1 - i] = nm; L = len(rec) - hs
        if struct.unpack_from('<I', A, i + 4 + W + 4)[0] != q - i - hs or struct.unpack_from('<I', A, q)[0] != q - i - hs: return None      # the layout this proof assumes must hold in the source
        struct.pack_into('<I', rec, 4 + W + 4, L); struct.pack_into('<I', rec, 4 + W, zlib.adler32(bytes(rec[4 + W + 8:])) & 0xffffffff)
        X[i:q + 4] = bytes(rec) + struct.pack('<I', L)
    if bytes(X) != B: return None
    lo, hi = min(t[1] for t in recs), max(t[2] for t in recs)
    return hi - lo + 8192

def _copair_readback(src_buf, nb, done):
    """c4x-opusyears 227: a type rename also rewrites the name of its FamSymSurrogate (Revit renames both: strict twins j208/j210/j213). Declare
    the surrogate as modified ONLY when, read back from the files: in the source it pointed at the type and carried the type's old name, and
    in the output it points at the type, carries exactly the new name, and the type carries that name too. Anything else raises VerifyFailed."""
    import rvt_xcache, tempfile
    sg = _import()
    tmp = tempfile.mkdtemp(prefix='rvtballet-copair-'); bad = []
    try:
        pa, pb = os.path.join(tmp, 'a.rvt'), os.path.join(tmp, 'b.rvt')
        with open(pa, 'wb') as f: f.write(src_buf)
        with open(pb, 'wb') as f: f.write(nb)
        ra, rb = rvt_xcache.get_x(pa)['recs'], rvt_xcache.get_x(pb)['recs']
        def tname(r, e): return [((v.get('fields', {}).get('m_symbolInfo') or {}).get('obj') or {}).get('m_name') if k[1] != 'Family' else v.get('fields', {}).get('m_name') for k, v in r.items() if k[0] == e and k[1] in ('FamilySymbol', 'SysMullionFamSym', 'Family')]      # c4x-opusyears 237: Family + FamilySurrogate pair too
        def sur(r, s): return [v.get('fields', {}) for k, v in r.items() if k in ((s, 'FamSymSurrogate'), (s, 'FamilySurrogate'))]
        for sid, teid, new in sorted(set(done)):
            sa, sb, ta, tb = sur(ra, sid), sur(rb, sid), tname(ra, teid), tname(rb, teid)
            if not (len(sa) == len(sb) == len(ta) == len(tb) == 1): bad.append('surrogate %d / type %d: not exactly one record each in source and output' % (sid, teid)); continue
            if str(sa[0].get('m_elemId')) != 'EID(%d)' % teid or str(sb[0].get('m_elemId')) != 'EID(%d)' % teid: bad.append('surrogate %d does not point at type %d' % (sid, teid))
            if sa[0].get('m_name') != ta[0]: bad.append('surrogate %d name %r did not mirror type %d %r in the source' % (sid, sa[0].get('m_name'), teid, ta[0]))
            if sb[0].get('m_name') != new or tb[0] != new: bad.append('surrogate %d / type %d names in the output are %r / %r, expected %r' % (sid, teid, sb[0].get('m_name'), tb[0], new))
            if {k: v for k, v in sa[0].items() if k != 'm_name'} != {k: v for k, v in sb[0].items() if k != 'm_name'}: bad.append('surrogate %d: a field other than its name changed' % sid)
    finally:
        import shutil; shutil.rmtree(tmp, ignore_errors=True)
    if bad: raise sg.VerifyFailed('co-renamed surrogate read-back failed: %s' % '; '.join(bad[:3]), {'n_unexpected': len(bad), 'unexpected': bad[:20]})
    return sorted({s for s, _, _ in done})


def _frame_check(src_buf, nb):
    """frame-layer gate (c7x-opusyears 2026-11-22): every Partitions stream the save changed must not gain frame mismatches (piece code / X1 / X2 of the 32-byte
    member frames vs the payload-derived model, tools/rvt_frames_regen.py). Revit VM evidence: stale X1/X2 made Revit REJECT (e25c 2025, cp 2024) and the same
    stale X1 is the signature of the silent drop of chained ADDs (rst_basic 2023 r1/r2); validator 0 false PASS / 0 false BAD on 18 VM-judged files. Only
    changed streams are checked (cost ~5 s per 7 MB file for all streams). Opt-out for experiments: RVTBALLET_FRAME_CHECK=0. Fails closed if the model cannot run."""
    if os.environ.get('RVTBALLET_FRAME_CHECK', '1') != '1' or bytes(src_buf) == bytes(nb): return
    tbad = []
    try:
        import cfb, sys as _s
        _t = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'tools')
        if _t not in _s.path: _s.path.insert(0, _t)
        import rvt_frames_regen as _fr
        A = cfb.CFB(bytes(src_buf)).streams(); B = cfb.CFB(bytes(nb)).streams(); W = _fr.id_width(B)
        bad = []
        for n, e in B.items():
            if not n.startswith('Partitions/') or (n in A and bytes(A[n].data) == bytes(e.data)): continue
            mo = _fr.stream_mismatches(n, bytes(e.data), W)
            if not mo: continue
            ms = _fr.stream_mismatches(n, bytes(A[n].data), W) if n in A else []
            if len(mo) > len(ms): bad += mo[:3]
        if os.environ.get('RVTBALLET_TERM_CHECK', '1') == '1':      # c7x-opusyears 2026-11-23: a chain terminator must END its member (Revit flushes the member after it); a re-cut that left one mid-member = Revit 2021 CorruptModelException with rule-clean frames (j51)
            import rvt_terminator_check as _tc
            for n, e in B.items():
                if not n.startswith('Partitions/') or (n in A and bytes(A[n].data) == bytes(e.data)): continue
                vo = _tc.stream_violations(bytes(e.data), W)
                if vo and len(vo) > len(_tc.stream_violations(bytes(A[n].data), W) if n in A else []): tbad += [(n,) + v for v in vo[:3]]
                so = _tc.stream_split_violations(bytes(e.data), W) if os.environ.get('RVTBALLET_SPLIT_CHECK', '1') == '1' else []      # rule (d), default ON since 2026-11-23: a record split across members ends its member (42/42 split records, 4 samples 2020-2026; sweep 0 violations on 77 corpus samples and 324 VM-judged outputs)
                if so and len(so) > len(_tc.stream_split_violations(bytes(A[n].data), W) if n in A else []): tbad += [(n,) + v for v in so[:3]]
                co = _tc.stream_cut_violations(bytes(e.data), W) if os.environ.get('RVTBALLET_CUT_CHECK', '1') == '1' else []      # rule (c), default ON since 2026-11-23 (c4x-opusyears): a member that ends mid-record is FULL (131072/131080/131084 for 4-byte ids, 131072/131088 for 8-byte ids; 2384/2384 on 68 samples); sweep over 309 VM-judged outputs: 0 PASS flagged, 1 FAIL flagged (2024 cp_ip, 262160 B member) that rules (b)/(d) missed
                if co and len(co) > len(_tc.stream_cut_violations(bytes(A[n].data), W) if n in A else []): tbad += [(n,) + v for v in co[:3]]
    except Exception as ex:
        raise OutputUnreadable('frame-layer check could not run (%s: %s): the output is not confirmed to have consistent partition frames; nothing was written' % (type(ex).__name__, str(ex)[:120]))
    if bad: raise OutputUnreadable('frame-layer check: the output has partition member frames that disagree with their contents (%s): Revit rejects such files or silently drops elements; nothing was written' % '; '.join('%s gap %d frame %s model %s' % b for b in bad[:3]))
    if tbad: raise OutputUnreadable('member-layout check: the output has a record-chain terminator or the end of a split record in the middle of a partition member, or a member cut inside a record before it is full (%s); Revit ends a member there (it refused such a file as corrupt); nothing was written' % '; '.join('%s member %d record at %d, %d bytes follow' % b for b in tbad[:3]))


def _light_readback(src_buf, nb, ops):
    """read-back of the edited elements at RECORD level, without the reader's whole-model dump: for every by-name parameter edit, the element's parameter entries (name, value) before and after must be the same list except
    for exactly one VALUE entry (the edited one). Catches the 'edit left the element with half of its parameters' class (QUEUE severity-1 emoji case) on models where the full read-back does not fit in memory."""
    tg = [o for o in ops if o.get('op') in ('set_string', 'set_num') and o.get('param')]
    if not tg: return
    sg = _import(); import tempfile, shutil
    from . import edit as _ed
    for p in (_ed.EL, _ed.WL, os.path.expanduser('~/rvt-research')):
        if p not in sys.path: sys.path.insert(0, p)
    os.environ.setdefault('RVT_GEOM', '1')
    import rvtedit
    d = tempfile.mkdtemp(prefix='rvtballet-lrb-'); a = os.path.join(d, 'a.rvt'); b = os.path.join(d, 'b.rvt'); bad = []; saved = os.environ.get('PART')
    try:
        open(a, 'wb').write(src_buf); open(b, 'wb').write(nb)
        for o in tg:
            os.environ.pop('PART', None); probe = rvtedit.Edit(a); lp = probe.latest_partition(o['eid']); del probe
            if lp: os.environ['PART'] = str(lp)
            def entries(f):
                ed = rvtedit.Edit(f); t = ed.g.e.trace(o['eid']); J = ed.g.e.m.parts[t[0]]['joined']      # compare the field BYTES: the logged value is cut at 60 chars (c3x-opusmoves 2026-11-23: a change past char 60 of another value was invisible)
                r = [(l[1], bytes(J[l[2]:l[3]])) for l in t[3] if l[1].startswith('ParamValue') and l[1].endswith(('.m_value', '.m_paramId'))]; del ed; return r
            try: x, y = entries(a), entries(b)
            except Exception as e: bad.append('element %d: could not be read back at record level (%s)' % (o['eid'], type(e).__name__)); continue
            diff = [i for i in range(min(len(x), len(y))) if x[i] != y[i]]
            if len(x) != len(y): bad.append('element %d lost or gained parameter entries (%d -> %d)' % (o['eid'], len(x), len(y)))
            elif len(diff) != 1 or not x[diff[0]][0].endswith('.m_value'): bad.append('element %d: %d parameter entries changed (exactly one value entry may)' % (o['eid'], len(diff)))
    finally:
        shutil.rmtree(d, ignore_errors=True)
        if saved is None: os.environ.pop('PART', None)
        else: os.environ['PART'] = saved
    if bad: raise sg.VerifyFailed('record-level read-back of the edited element(s) failed: %s' % '; '.join(bad[:3]), {'n_unexpected': len(bad), 'unexpected': bad[:20]})


def _note_derived(ss, mid, r):
    n = ss.derived.pop(mid, 0)
    if n: r.setdefault('warnings', []).append('%d other element(s) show the edited parameter too (the reader derives it from the edited element, e.g. a view\'s Detail Level on its viewports): they were declared as changed together with the edit' % n)


def expectations(ops, deleted=None):
    """what a successful save promises, in a form an INDEPENDENT checker (tools/rvt_expect_check.py: Revit API readback) can replay: per element, a parameter value, a location shift (feet), a rotation (degrees)
    or absence. From the composed ops, so a move +2 / -2 that cancels is not promised."""
    from .edit import compose
    out = []
    for o in compose(list(ops)):
        e = o['eid']
        if o['op'] == 'set_num' and o.get('param'): out.append({'eid': e, 'kind': 'param', 'name': o['param'], 'value': o['value'], 'type': o.get('kind', 'Double')})
        elif o['op'] == 'set_string' and o.get('param'): out.append({'eid': e, 'kind': 'param', 'name': o['param'], 'value': o['value'], 'type': 'String'})
        elif o['op'] == 'move': out.append({'eid': e, 'kind': 'move', 'd': [o['dx'], o['dy'], o['dz']]})
        elif o['op'] == 'rotate': out.append({'eid': e, 'kind': 'rotate', 'deg': o['deg']})
    for e in (deleted or []): out.append({'eid': int(e), 'kind': 'absent'})
    return out


import re as _re
_VIEWNAME_KEYS = {'View Name', 'View Name|String', 'Panel Schedule Name', 'Sheet Name'}
_LOCMARK_KEYS = {'Column Location Mark', 'Column Location Mark|String'}
_LEVELNAME_KEYS = {'Associated Level', 'Associated Level|String', 'Level', 'Level|String'}     # bare level name echoes (views' Associated Level, elements' Level)
_LEVELREF_KEYS = {'Work Plane|String', 'Host|String', 'Work Plane', 'Host'}
_ECHO_ALIAS = {'Name': ('View Name',), 'View Name': ('Name',)}


_LEVELELEV_KEYS = {'Elevation from Level', 'Coefficient of Utilization', 'Offset From Attachment At Top'}


def _assembly_echo(n, x, y):
    """{'Assembly Description|String'} when the edited parameter is Assembly Code and the reader's derived description of the NEW code is exactly the Uniformat table entry (the table the reader derives it from), or is absent because the new code is not in that table; else empty. Found by c6x-rvtwrite (2024 HVAC): any Assembly Code edit changed this derived description and the read-back refused every such save."""
    k = 'Assembly Description|String'
    if n != 'Assembly Code' or not isinstance(y.get(n), str): return set()
    rr = os.path.expanduser('~/rvt-research')
    if rr not in sys.path: sys.path.insert(0, rr)
    try: import rvt_params; tab = getattr(rvt_params, '_ASSEMBLY_DESC', {})
    except Exception: return set()
    want = tab.get(y[n])
    if want is None: return {k} if k not in y else set()
    return {k} if y.get(k) == want else set()


def _offset_echo(n, x, y):
    """{'Unconnected Height|Double'} when the edited parameter is Top Offset / Base Offset and that derived height changed by exactly +delta / -delta (strict, 1e-6); else empty"""
    k = 'Unconnected Height|Double'
    if n not in ('Top Offset', 'Base Offset') or not all(isinstance(v, float) for v in (x.get(n), y.get(n), x.get(k), y.get(k))): return set()
    d = y[n] - x[n]
    return {k} if abs((y[k] - x[k]) - (d if n == 'Top Offset' else -d)) < 1e-6 else set()


_ELEV_DRIVERS = ('Elevation from Level', 'Offset from Host', 'Height Offset From Level')


def vertical_echo(x, y, o):
    """c4x-rvtwrite2 items 188-190: keys that a pure vertical move (dz only) of a placed instance changes legitimately. The reader shows the one stored elevation number under several names (Elevation from Level, Offset from Host, Total Connected ... all +dz on a Snowdon FamilyInstance; Revit 2026 probe: the location z moved by exactly dz, x/y unchanged, opens clean). Strict: dx and dy are zero, dz is non-zero, every key in the result is numeric and changed by exactly +dz (1e-6), and at least one real driver (_ELEV_DRIVERS) is among them; otherwise nothing is allowed and the gate refuses as before."""
    dz = o.get('dz') or 0.0
    if o.get('op') != 'move' or o.get('dx') or o.get('dy') or not dz: return set()
    ech = {k for k in set(x) | set(y) if isinstance(x.get(k), float) and isinstance(y.get(k), float) and abs((y[k] - x[k]) - dz) <= 1e-6 * max(1.0, abs(dz)) + 1e-6}
    return ech if ech & set(_ELEV_DRIVERS) else set()


def derived_echoes(src_buf, nb, ops):
    """ids of UNEDITED elements whose reader view changed only because the reader shows the edited element's parameter on them too (a view's Detail Level on its viewports / elevation arrows, a family's Section Shape on its
    symbols; QUEUE 64). Strict rule: the element changed in exactly ONE parameter, the edited parameter name, from exactly the edited element's old value to exactly its new value. Anything else stays an undeclared
    change and is refused by the gate. Numeric / string parameter edits only."""
    tg = [o for o in ops if o.get('op') in ('set_string', 'set_num') and o.get('param')]
    rn = [o for o in ops if o.get('op') == 'set_string' and o.get('field') == 'DBView.m_viewName']
    lvmv = [o for o in ops if o.get('op') == 'move' and o.get('dz') and not o.get('dx') and not o.get('dy')]      # pure vertical move: may be a Level elevation edit
    from . import edit as _edf
    fr = [(o, q) for o in ops if o.get('op') == 'set_string' and o.get('field') == 'FamilyBase.m_name' for q in _edf.FAMRENAME_DONE if q[0] == o['eid'] and q[2] == o['value']]      # c4x-opusyears 237
    if not tg and not rn and not lvmv and not fr and not any(o.get('field') == 'DatumPlane.m_text' for o in ops): return []
    g = lambda x: (x.get('params', x) if isinstance(x, dict) else {})
    try: a, b = _read_params(src_buf), _read_params(nb)
    except Exception: return []
    edited = {o['eid'] for o in tg + rn + lvmv} | {o['eid'] for o in ops if o.get('op') == 'set_string' and o.get('field') == 'DatumPlane.m_text'}; out = set()
    for o in rn:      # view rename: dependents (Viewer, Viewport, Sheet) show the name under these keys; EVERY changed key must be one of them and go exactly old -> new
        x, y = g(a.get(o['eid'])), g(b.get(o['eid'])); old, new = x.get('View Name'), y.get('View Name')
        if old is None or new is None or old == new: continue
        for e, d0 in a.items():
            if e in edited or e not in b: continue
            p0, p1 = g(d0), g(b[e]); ch = {k for k in set(p0) | set(p1) if p0.get(k) != p1.get(k)}
            if ch and ch <= _VIEWNAME_KEYS and all(p0.get(k) == old and p1.get(k) == new for k in ch): out.add(e)
    for o, (_f, old, new) in fr:      # family rename (j237 strict twin: Revit changes the family's types exactly like this, same element hash): an unedited element whose ONLY changed key is its Family Name, exactly old -> new (family names are unique, case-insensitive, checked by the writer)
        for e, d0 in a.items():
            if e in edited or e not in b or e == _f: continue
            p0, p1 = g(d0), g(b[e]); ch = {k for k in set(p0) | set(p1) if p0.get(k) != p1.get(k)}
            if ch and ch <= {'Family Name', 'Family Name|String'} and all(p0.get(k) == old and p1.get(k) == new for k in ch): out.add(e)
    for o in [o for o in ops if o.get('op') == 'set_string' and o.get('field') == 'DatumPlane.m_text']:    # level rename: hosted elements show 'Level : <name>' under Work Plane / Host (strict: every changed key of the dependent is one of them and goes exactly 'Level : old' -> 'Level : new')
        x, y = g(a.get(o['eid'])), g(b.get(o['eid'])); ck = {k: (x.get(k), y.get(k)) for k in set(x) | set(y) if x.get(k) != y.get(k)}
        pairs = {v for v in ck.values() if isinstance(v[0], str) and isinstance(v[1], str)}
        if len(pairs) != 1: continue
        old, new = next(iter(pairs))
        for e, d0 in a.items():
            if e in edited or e not in b: continue
            p0, p1 = g(d0), g(b[e]); ch = {k for k in set(p0) | set(p1) if p0.get(k) != p1.get(k)}
            if ch and ch <= _LEVELREF_KEYS and all(p0.get(k) == 'Level : ' + old and p1.get(k) == 'Level : ' + new for k in ch): out.add(e)
            elif ch and ch <= _LEVELNAME_KEYS and all(p0.get(k) == old and p1.get(k) == new for k in ch): out.add(e)
            elif ch and ch <= _LOCMARK_KEYS and all(isinstance(p0.get(k), str) and isinstance(p1.get(k), str) and _re.sub(r'(^|-)' + _re.escape(old) + r'(?=$|-|\()', lambda m: m.group(1) + new, p0[k]) == p1[k] != p0[k] for k in ch): out.add(e)      # grid rename: column location mark 'A(610)-W1(-17678)' carries the grid name before '('
    for o in lvmv:      # Level elevation +dz: instances placed on it keep their absolute Z, so the reader's 'Elevation from Level' falls by exactly dz (plus ~1e-14 rounding noise on two derived keys). Strict: ONLY those keys, that exact delta
        x, y = g(a.get(o['eid'])), g(b.get(o['eid'])); dz = o['dz']
        if (a.get(o['eid']) or {}).get('class') != 'Level' or not isinstance(x.get('Elevation'), float) or not isinstance(y.get('Elevation'), float) or abs(y['Elevation'] - x['Elevation'] - dz) > 1e-6: continue
        for e, d0 in a.items():
            if e in edited or e not in b: continue
            p0, p1 = g(d0), g(b[e]); ch = {k for k in set(p0) | set(p1) if p0.get(k) != p1.get(k)}
            if not ch or 'Elevation from Level' not in ch or not ch <= _LEVELELEV_KEYS: continue
            v0, v1 = p0.get('Elevation from Level'), p1.get('Elevation from Level')
            if not (isinstance(v0, float) and isinstance(v1, float) and abs(v1 - v0 + dz) < 1e-6): continue
            if all(abs(p0.get(k) or 0) < 1e-9 and abs(p1.get(k) or 0) < 1e-9 for k in ch - {'Elevation from Level'}): out.add(e)
    for o in tg:
        n = o['param']; x, y = g(a.get(o['eid'])), g(b.get(o['eid']))
        if n not in x or n not in y or x[n] == y[n]: continue
        old, new = x[n], y[n]
        for e, d0 in a.items():
            if e in edited or e not in b: continue
            p0, p1 = g(d0), g(b[e])
            if p0 == p1: continue
            for m in (n,) + tuple(_ECHO_ALIAS.get(n, ())):      # a renamed view shows up as 'View Name' on its Viewer / Viewport elements
                ch = {k for k in set(p0) | set(p1) if p0.get(k) != p1.get(k)}
                if p0.get(m) == old and p1.get(m) == new and ch and ch <= {m, 'Type ' + m} and all(p0.get(k) == old and p1.get(k) == new for k in ch): out.add(e); break      # 'Type IfcGUID' is the same stored value shown under its type alias (SegmentCenterLine 1379375 of a duct has no parameter entries of its own; c4x-rvtmatrix 2026-11-02)
    return sorted(out)


_RB_MEMO = []


def _read_params(buf):
    """reader view (rvt_params.params) of the element parameters of these bytes, memoised for the last two buffers"""
    import hashlib, tempfile, shutil
    k = hashlib.sha256(buf).digest()
    for kk, v in _RB_MEMO:
        if kk == k: return v
    rr = os.path.expanduser('~/rvt-research')
    if rr not in sys.path: sys.path.insert(0, rr)
    import rvt_params
    v = _rp_disk_get(k)
    if v is None:
        d = tempfile.mkdtemp(prefix='rvtballet-rb-')
        try:
            f = os.path.join(d, 'x.rvt'); open(f, 'wb').write(buf); v = rvt_params.params(f)
        finally:
            shutil.rmtree(d, ignore_errors=True)
            g = sys.modules.get('rvt_geometry')      # its per-PATH caches (decoded records / docs) are never evicted and every read-back uses a fresh temp path: ~90 MB retained per save until the memory guard refused (found by c2x-rvtwrite2)
            if g is not None: getattr(g, '_ctx', {}).clear(); getattr(g, '_docs', {}).clear(); getattr(g, '_DO_CACHE', {}).clear()
        _rp_disk_put(k, v)
    _RB_MEMO.insert(0, (k, v)); del _RB_MEMO[2:]
    return v


_SHEET_KEYS = ('Sheet Number', 'Sheet Name', 'Detail Number')


def _sheet_unplace_only(pa, pb, removed, eid):
    """c1x-rvtdel 132: un-placing a view (its viewport deleted with a sheet) legitimately turns its derived Sheet Number / Sheet Name / Detail Number readouts into '---' / '-' / empty (measured equal to Revit's own Delete of Structural 2024 sheet S000: 6 views). True only when the elements gone include a Viewport and EVERY differing key is one of those three."""
    if not removed: return False
    diff = {k for k in set(pa) | set(pb) if pa.get(k) != pb.get(k)}
    return bool(diff) and all(k.split('|')[0] in _SHEET_KEYS for k in diff) and all(pb.get(k) in (None, '', '---', '-') for k in diff)


def _rp_file(key):
    d = _disk_dir()
    return os.path.join(d, 'rp-%s-%s.rpk' % (key.hex(), _reader_stamp())) if d else None


def _rp_disk_get(key):
    """reader params of the bytes with this sha256, cached on disk (checksummed, keyed by content hash AND reader code stamp); any damage is a miss"""
    import hashlib, pickle
    f = _rp_file(key)
    try:
        raw = open(f, 'rb').read()
        if len(raw) < 32 or hashlib.sha256(raw[32:]).digest() != raw[:32]: return None
        return pickle.loads(raw[32:])
    except Exception: return None


def _rp_disk_put(key, v, keep=6):
    import hashlib, pickle
    f = _rp_file(key)
    if not f: return
    try:
        os.makedirs(os.path.dirname(f), exist_ok=True); body = pickle.dumps(v, 4); t = f + '.%d.tmp' % os.getpid()
        with open(t, 'wb') as o: o.write(hashlib.sha256(body).digest() + body)
        os.replace(t, f); d = os.path.dirname(f)
        old = sorted((os.path.join(d, n) for n in os.listdir(d) if n.endswith('.rpk')), key=os.path.getmtime)
        for x in old[:-keep]: os.remove(x)
    except Exception: pass


def _same_mark_base(old, new):
    """a column location mark is 'GRID' or 'GRID(offset mm)'; a move changes only the offset ('D-1' -> 'D-1(610)', and 'W(137)-16(1162)' -> 'W(137)-16(1467)' when it already had one): same base text, different or added trailing offset"""
    import re
    new = str(new); strip = lambda t: re.sub(r'\(-?\d+(\.\d+)?\)$', '', t)
    off = lambda t: re.sub(r'''\(-?[\d'" /.\-]+\)''', '', t)      # every offset group removed: 'D-3' -> 'D(1'-0")-3(1'-0")' (diagonal move off a grid intersection, 606069), imperial 'C(6'-4 3/4")-8(9'-6 1/2")' -> '...(10'-6 1/2")' (HSS 617623); the grid names must still be identical
    return bool(old) and (new.startswith(old) or strip(old) == strip(new) or off(old) == off(new))


def _tris_of(buf, eid):
    """flat list of the triangle vertices (feet) of one FamilyInstance from the geometry reader, [] if none"""
    import sys, tempfile
    for lib in (os.path.expanduser('~/rvt-research'), os.path.expanduser('~/rvt-research/write-lab')):
        if lib not in sys.path: sys.path.insert(0, lib)
    import rvt_geometry as G
    fd, tmp = _mk_tmp_rte()
    try:
        os.write(fd, buf); os.close(fd)
        r = G.element_geometry(tmp, eid)
        if not (isinstance(r, dict) and r.get('class') == 'FamilyInstance'): return []
        return [v for sl in r.get('solids', ()) if isinstance(sl, dict) for tr in sl.get('triangles', ()) for v in tr]
    finally:
        try: os.remove(tmp)
        except OSError: pass
        try: G._ctx.pop(tmp, None)
        except Exception: pass


def _rot_fit(a, b):
    """best-fit rotation about the vertical axis (degrees) taking vertex list a to b (translation removed), the largest xy residual and the largest z change"""
    import math
    ca = [sum(v[i] for v in a) / len(a) for i in (0, 1)]; cb = [sum(v[i] for v in b) / len(b) for i in (0, 1)]; sd = sc = 0.0
    for p, q in zip(a, b):
        x, y, u, w = p[0] - ca[0], p[1] - ca[1], q[0] - cb[0], q[1] - cb[1]; sd += x * u + y * w; sc += x * w - y * u
    th = math.atan2(sc, sd); c, sn = math.cos(th), math.sin(th)
    res = max(math.hypot(c * (p[0] - ca[0]) - sn * (p[1] - ca[1]) - (q[0] - cb[0]), sn * (p[0] - ca[0]) + c * (p[1] - ca[1]) - (q[1] - cb[1])) for p, q in zip(a, b))
    return math.degrees(th), res, max(abs(p[2] - q[2]) for p, q in zip(a, b))


def _inst_trf(buf, eid):
    """Trf.m_3x3 (9 doubles, row-major) of one element record read with the edit-lab record tracer, or None. For a FamilyInstance the columns are the instance axes in world coordinates: a rotation about the world vertical axis by t makes M_new = Rz(t) . M_old"""
    import sys, tempfile, struct
    for lib in (os.path.expanduser('~/rvt-research'), os.path.expanduser('~/rvt-research/write-lab'), os.path.expanduser('~/rvt-research/edit-lab')):
        if lib not in sys.path: sys.path.insert(0, lib)
    import rvtedit
    d = tempfile.mkdtemp(prefix='rvtballet-trf-'); p = os.path.join(d, 'x.rvt')
    try:
        with open(p, 'wb') as f: f.write(buf)
        ed = rvtedit.Edit(p); log = ed.g.e.trace(eid)[3]
        for l in log:
            if l[1] == 'Trf.m_3x3' and l[3] - l[2] == 72: return struct.unpack_from('<9d', _own_body(ed, eid), l[2])
        return None
    finally:
        import shutil; shutil.rmtree(d, True)


def _is_rotation(m):
    """finite, orthonormal 3x3 (row-major 9-tuple), determinant +-1, tolerance 1e-6"""
    import math
    if not all(math.isfinite(x) and abs(x) <= 1.0 + 1e-6 for x in m): return False
    r = (m[0:3], m[3:6], m[6:9])
    return all(abs(sum(r[i][k] * r[j][k] for k in range(3)) - (1.0 if i == j else 0.0)) < 1e-6 for i in range(3) for j in range(3))


def _rotz_residual(m0, m1, deg):
    """largest entry of |M1 . M0^T - Rz(deg)| (M0 orthonormal, row-major 3x3 as 9-tuples)"""
    import math
    a = math.radians(deg); c, s = math.cos(a), math.sin(a); R = ((c, -s, 0.0), (s, c, 0.0), (0.0, 0.0, 1.0))
    A = [m1[0:3], m1[3:6], m1[6:9]]; B = [m0[0:3], m0[3:6], m0[6:9]]
    return max(abs(sum(A[i][k] * B[j][k] for k in range(3)) - R[i][j]) for i in range(3) for j in range(3))


def _bbox_class(buf, eid):
    """element class name from the geometry reader, '' if unknown"""
    return _bbox_classes(buf, [eid])[eid]


_BBOX_CACHE = [None, None]      # [buffer, {eid: class}] of the last file indexed: the save-time checks ask per op, each ask used to rebuild the whole index


def _bbox_classes(buf, eids):
    """{eid: class name or ''} for several elements with ONE geometry index of the file (one per element made a 20-element selection take 30 s and a 4000-element one about an hour)"""
    import sys, tempfile
    if _BBOX_CACHE[0] is buf and isinstance(buf, bytes): return {e: _BBOX_CACHE[1].get(e, '') for e in eids}      # same bytes object (identity, held by the cache so it cannot be reused)
    for lib in (os.path.expanduser('~/rvt-research'), os.path.expanduser('~/rvt-research/write-lab')):
        if lib not in sys.path: sys.path.insert(0, lib)
    import rvt_geometry as G
    fd, tmp = _mk_tmp_rte()
    try:
        os.write(fd, buf); os.close(fd)
        r = G.file_geometry_index(tmp); idx = {e: str(c) for e, c in r.items()}; (_BBOX_CACHE.__setitem__(0, buf), _BBOX_CACHE.__setitem__(1, idx)) if isinstance(buf, bytes) else None; return {e: idx.get(e, '') for e in eids}
    finally:
        try: os.remove(tmp)
        except OSError: pass
        try: G._ctx.pop(tmp, None)
        except Exception: pass


def _mk_tmp_rte():
    """temp .rte for the geometry checks: in a private per-user dir, named with the owner pid; files whose owner process is gone (kill -9 / abort leaked them, input-sized each) are swept on the next call. Falls back to a plain temp file when the dir is unusable."""
    import tempfile, re
    try:
        d = os.path.join(tempfile.gettempdir(), 'rvtballet-tmp-%d' % os.getuid()); os.makedirs(d, mode=0o700, exist_ok=True)
        for f in os.listdir(d):
            m = re.match(r'p(\d+)-.*\.rte$', f)
            if not m: continue
            try: os.kill(int(m.group(1)), 0)
            except ProcessLookupError:
                try: os.remove(os.path.join(d, f))
                except OSError: pass
            except OSError: pass
        return tempfile.mkstemp(prefix='p%d-' % os.getpid(), suffix='.rte', dir=d)
    except OSError:
        return tempfile.mkstemp(suffix='.rte')


def _own_body(ed, eid):
    """the element's own partition body (trace offsets index it; ed.g.bj is only the PART/first partition, c7x-rvtmove item 28)"""
    try: return ed.g.e.m.parts[ed.g.e.trace(eid)[0]]['joined']
    except Exception: return ed.g.bj


def _trf_origin(buf, eid, field='Trf.m_or'):
    """first Trf.m_or (3 finite doubles) of one element record read with the edit-lab record tracer, or None. For an SWall this is the placement origin: a move by (dx,dy,dz) adds exactly that (measured on the 2024 cols2 wall: (0,0,0) -> (1,2,0.5))"""
    import sys, tempfile, struct, math
    for lib in (os.path.expanduser('~/rvt-research'), os.path.expanduser('~/rvt-research/write-lab'), os.path.expanduser('~/rvt-research/edit-lab')):
        if lib not in sys.path: sys.path.insert(0, lib)
    import rvtedit
    d = tempfile.mkdtemp(prefix='rvtballet-trf-'); p = os.path.join(d, 'x.rvt')
    try:
        with open(p, 'wb') as f: f.write(buf)
        ed = rvtedit.Edit(p)
        tr = ed.g.e.trace(eid)
        try: body = ed.g.e.m.parts[tr[0]]['joined']      # offsets are relative to the element's own partition (2020 files: ed.g.bj is another buffer and read garbage, c7x-rvtmove item 25)
        except Exception: body = ed.g.bj
        for l in tr[3]:
            if l[1] == field and l[3] - l[2] == 24:
                v = struct.unpack_from('<3d', body, l[2])
                return v if all(math.isfinite(x) and abs(x) < 1e7 for x in v) else None
        return None
    finally:
        import shutil; shutil.rmtree(d, True)


def _origin_field(src_buf, eid):
    """record field that witnesses a move of this class: TextNote carries TextElement.m_orig (no Trf)"""
    c = _bbox_class(src_buf, eid)
    return 'Viewport.m_offset' if c == 'Viewport' else 'TextElement.m_orig' if c == 'TextNote' else 'Plane.m_origin' if c == 'Grid' else 'Trf.m_or'


def _box_same(b0, b1):
    """True when two reader boxes are equal up to float noise (1e-9 ft): a cached tessellation in symbol coordinates that did not follow the move (c5x-rvtread 66: Structural 2024 el 673054 shifted ~1e-14). Such a box is no witness either way; the record origin check decides."""
    try: return all(abs(b1[i][k] - b0[i][k]) <= 1e-9 for i in (0, 1) for k in range(3))
    except (TypeError, IndexError, KeyError): return b1 == b0


def _origin_move_bad(src_buf, nb, o):
    """box not rebuilt by the writer: the record origin must shift by exactly the declared displacement (c2x-rvtsave: dx=7 bytes passed under declared dx=1). Returns a list of problems."""
    d = (o.get('dx', 0.0), o.get('dy', 0.0), o.get('dz', 0.0))
    try: fl_ = _origin_field(src_buf, o['eid']); w0 = _trf_origin(src_buf, o['eid'], fl_); w1 = _trf_origin(nb, o['eid'], fl_) if w0 else None
    except Exception: w0 = w1 = None
    if w0 is None or w1 is None: return ['moved element %d: box not rebuilt and no readable record origin, so the move cannot be verified (refused)' % o['eid']]
    if any(abs((w1[i] - w0[i]) - d[i]) > 1e-6 * max(1.0, abs(d[i])) + 1e-6 for i in range(3)): return ['moved element %d: record origin shifted by (%s), not the requested (%.4g, %.4g, %.4g)' % ((o['eid'], ', '.join('%.9g' % (w1[i] - w0[i]) for i in range(3))) + d)]
    return []

def _wall_line_origin(buf, eid):
    """first GLine.m_origin (3 finite doubles) of an SWall record = the wall's location line, or None. A wall move must shift it by exactly (dx,dy,dz): the placement Trf.m_or alone moves a cell pattern origin only (cols2 walls 301553-301556: the wall does not move, and 301556 then fails to open in Revit 2024, InsufficientResources)"""
    import sys, tempfile, struct, math
    for lib in (os.path.expanduser('~/rvt-research'), os.path.expanduser('~/rvt-research/write-lab'), os.path.expanduser('~/rvt-research/edit-lab')):
        if lib not in sys.path: sys.path.insert(0, lib)
    import rvtedit
    d = tempfile.mkdtemp(prefix='rvtballet-gl-'); p = os.path.join(d, 'x.rvt')
    try:
        with open(p, 'wb') as f: f.write(buf)
        ed = rvtedit.Edit(p)
        for l in ed.g.e.trace(eid)[3]:
            if l[1] == 'GLine.m_origin' and l[3] - l[2] == 24:
                v = struct.unpack_from('<3d', _own_body(ed, eid), l[2])
                return v if all(math.isfinite(x) and abs(x) < 1e7 for x in v) else None
        return None
    finally:
        import shutil; shutil.rmtree(d, True)


def _wall_line_dir(buf, eid):
    """first GLine.m_dirVec (3 finite doubles) of an SWall record, or None (c1x-rvtdiff 2026-11-16: the gate accepted a wall rotate that turned the plane origins but left GLine and the plane vectors unrotated)"""
    import sys, tempfile, struct, math
    for lib in (os.path.expanduser('~/rvt-research'), os.path.expanduser('~/rvt-research/write-lab'), os.path.expanduser('~/rvt-research/edit-lab')):
        if lib not in sys.path: sys.path.insert(0, lib)
    import rvtedit
    d = tempfile.mkdtemp(prefix='rvtballet-gd-'); p = os.path.join(d, 'x.rvt')
    try:
        with open(p, 'wb') as f: f.write(buf)
        ed = rvtedit.Edit(p)
        for l in ed.g.e.trace(eid)[3]:
            if l[1] == 'GLine.m_dirVec' and l[3] - l[2] == 24:
                v = struct.unpack_from('<3d', _own_body(ed, eid), l[2])
                return v if all(math.isfinite(x) and abs(x) < 10 for x in v) else None
        return None
    finally:
        import shutil; shutil.rmtree(d, True)


def _bbox_of(buf, eid):
    """bounding box [[x0,y0,z0],[x1,y1,z1]] (feet) of one FamilyInstance read from bytes via the geometry reader, or None (other classes / no box)"""
    import sys, tempfile
    for lib in (os.path.expanduser('~/rvt-research'), os.path.expanduser('~/rvt-research/write-lab')):
        if lib not in sys.path: sys.path.insert(0, lib)
    import rvt_geometry as G
    fd, tmp = _mk_tmp_rte()
    try:
        os.write(fd, buf); os.close(fd)
        r = G.element_geometry(tmp, eid)
        bb = r.get('bbox') if isinstance(r, dict) and r.get('class') == 'FamilyInstance' else None      # only FamilyInstance boxes are exact translations: a wall's box carries join extensions that change with the move
        return [list(map(float, bb[0])), list(map(float, bb[1]))] if bb else None
    finally:
        try: os.remove(tmp)
        except OSError: pass
        try: G._ctx.pop(tmp, None)
        except Exception: pass


def _pair(fn, src_buf, nb, *a):
    """(value in the source, value in the output). A reader failure on the SOURCE means no witness (None, None); a failure on the OUTPUT keeps the source value and returns None for the output, so the caller refuses instead of skipping the check (fail-closed, e.g. a full disk truncating the temp copy)"""
    try: v0 = fn(src_buf, *a)
    except Exception: return None, None
    if not v0: return v0, None
    try: return v0, fn(nb, *a)
    except Exception: return v0, None


def _readback(src_buf, nb, ops):
    """the gate declares an edited element 'modified', so ANY change inside it passes verify. Read the edited elements back from the produced bytes: the edited parameter must hold the requested value (strings: exactly;
    numbers: changed), no other parameter of the element may change (except reader aliases carrying the new value) and the parameter count must not shrink. Severity-1 found by c3x-rvtmatrix: an emoji value left the
    element with 13 of 26 parameters and the gate said OK. A reader failure here refuses the save (nothing written)."""
    tg = [o for o in ops if o.get('op') in ('set_string', 'set_num') and o.get('param')]; mv = [o for o in ops if o.get('op') in ('move', 'rotate')]
    fl = [o for o in ops if o.get('op') == 'set_string' and not o.get('param')]   # field (name) edits: not visible as a parameter, so only presence and untouched parameters are checked
    dl = [o for o in ops if o.get('op') == 'delete']
    ct = [o for o in ops if o.get('op') == 'change_type']      # type changes: the instance must report the requested type id afterwards
    tn = [o for o in ops if o.get('op') == 'set_type_num']      # type parameter edits: the type must report the new value, every other type parameter unchanged
    sg = _import()
    _hb = []
    if os.environ.get("RVTBALLET_HEADER_CHECK", "1") == "1":      # c9x-rvtcat 2026-11-17: category/owner view/family/class of every edited element must be unchanged (a category rewrite inside a declared edit passed every other gate)
        from .headercheck import header_diff
        try: _hb = header_diff(src_buf, nb, {o["eid"] for o in ops if o.get("eid") is not None and o.get("op") != "delete"})
        except Exception as e: raise OutputUnreadable("the element headers could not be compared (%s: %s); nothing was written" % (type(e).__name__, e)) from e
        if not _hb and any(o.get("eid") is not None for o in ops):      # whole-model layer: no element outside the edited ids may change its resolved category / owner view / family / class, no Family body category may change
            from .headercheck import deep_check_bufs
            try: _hb = deep_check_bufs(src_buf, nb, {o["eid"] for o in ops if o.get("eid") is not None})
            except Exception as e: raise OutputUnreadable("the whole-model category check failed (%s: %s); nothing was written" % (type(e).__name__, e)) from e
    if _hb: raise sg.VerifyFailed("read-back of the edited element(s) failed: %s" % "; ".join(_hb[:3]), {"n_unexpected": len(_hb), "unexpected": _hb[:20]})
    if not tg and not mv and not fl and not dl and not ct and not tn: return
    g = lambda x: (x.get('params', x) if isinstance(x, dict) else {})
    sg = _import()
    try: a, b = _read_params(src_buf), _read_params(nb)
    except Exception as e: raise OutputUnreadable('the edited parameters could not be read back (%s: %s); nothing was written' % (type(e).__name__, e)) from e
    bad = []
    for o in tn:
        if o['eid'] not in b: bad.append('type %d missing in the output' % o['eid']); continue
        x, y = g(a.get(o['eid'])), g(b.get(o['eid'])); nm = o.get('param')
        if len(y) < len(x): bad.append('type %d lost parameters (%d -> %d)' % (o['eid'], len(x), len(y)))
        if nm is not None:
            kk = nm if nm in y else (nm + '|Double' if nm + '|Double' in y else nm)      # type parameters are keyed 'Caption|Double' by the reader
            if not isinstance(y.get(kk), (int, float)) or abs(float(y[kk]) - o['value']) > 1e-9 * max(1.0, abs(o['value'])): bad.append('type %d: %s reads %r, not the requested %r' % (o['eid'], nm, y.get(kk), o['value']))
            for k in set(x) | set(y):
                if k != kk and x.get(k) != y.get(k):
                    # c6x-opusfams: the reader can expose the SAME stored slot under a second name (a learned positional rule maps built-in 'Width' -1001301 to
                    # m_pParams*.m_params[0], which on HVAC 2024/2026 type 28232 is the family parameter Height). Such an alias reads exactly the edited bytes:
                    # old value == the edited key's old value and new value == the requested value. Only one 8-byte value changes in the record (set_type_param),
                    # so it is not a collateral change; anything else still refuses.
                    if isinstance(y.get(k), float) and isinstance(x.get(k), float) and x.get(k) == x.get(kk) and abs(y[k] - o['value']) <= 1e-9 * max(1.0, abs(o['value'])) and (not k.endswith('|Double') or k == nm + '|Double'): continue      # c6x-opusfams 2022 rme_basic 583381: same caption keyed both 'Width' and 'Width|Double'
                    bad.append('type %d: untouched parameter %s changed (%r -> %r)' % (o['eid'], k, x.get(k), y.get(k)))
    for o in ct:
        if o['eid'] not in b: bad.append('type-changed element %d missing in the output' % o['eid']); continue
        x, y = g(a.get(o['eid'])), g(b.get(o['eid']))
        if str(y.get('Type Id')) != str(o['type_eid']): bad.append('type-changed element %d: Type Id is %s, not the requested %d' % (o['eid'], y.get('Type Id'), o['type_eid']))
        if len(y) < len(x): bad.append('type-changed element %d lost parameters (%d -> %d)' % (o['eid'], len(x), len(y)))
    for o in mv:      # a move changes placement only: the element must still be there with exactly its parameters
        if o['eid'] not in b: bad.append('moved element %d missing in the output' % o['eid'])
        else:
            x, y = g(a.get(o['eid'])), g(b.get(o['eid']))
            # the column location mark is derived from the position ('D-1' -> 'D-1(610)' = offset from grid D-1): a move legitimately appends the offset (seen on 2017 columns)
            own = {t['param'] for t in tg if t['eid'] == o['eid']}      # parameters a set op on the SAME element changes on purpose are verified by the set-op check below, not here
            lvl = o['op'] == 'move' and _bbox_class(src_buf, o['eid']) == 'Level'      # a level move changes exactly its Elevation, by dz (checked below)
            if lvl:
                e0, e1 = x.get('Elevation'), y.get('Elevation'); dz = o.get('dz', 0.0)
                if o.get('dx') or o.get('dy'): bad.append('moved level %d: only a vertical move (dz) is a level move' % o['eid'])
                elif not isinstance(e0, (int, float)) or not isinstance(e1, (int, float)) or abs((e1 - e0) - dz) > 1e-6 * max(1.0, abs(dz)) + 1e-6: bad.append('moved level %d: Elevation %r -> %r, not the requested shift of %.6g ft' % (o['eid'], e0, e1, dz))
            vech = vertical_echo(x, y, o) if not lvl else set()      # pure vertical move of a placed instance: elevation-type parameters (and the reader's aliases of the same stored number) change by exactly dz
            ch = [k for k in set(x) | set(y) if k not in own and k not in vech and not (lvl and k == 'Elevation') and x.get(k) != y.get(k) and not (k.startswith('Column Location Mark') and isinstance(x.get(k), str) and _same_mark_base(x[k], y.get(k)))]
            if ch: bad.append('moved element %d: parameters changed (%s)' % (o['eid'], ', '.join('%s: %s -> %s' % (k, str(x.get(k))[:24], str(y.get(k))[:24]) for k in sorted(ch)[:6])))
            if o['op'] == 'move' and not any(r.get('op') == 'rotate' and r['eid'] == o['eid'] for r in mv):      # the displacement itself: the element's bounding box must shift by exactly (dx, dy, dz) (feet); skipped only when the geometry reader has no box for the SOURCE element
                b0, b1 = _pair(_bbox_of, src_buf, nb, o['eid'])
                if b0 is not None:
                    d = (o['dx'], o['dy'], o['dz'])
                    if b1 is None: bad.append('moved element %d: no geometry in the output' % o['eid'])
                    elif _box_same(b0, b1) and nb != src_buf: bad.extend(_origin_move_bad(src_buf, nb, o))      # box unchanged but the output differs from the source: the cached tessellation of some elements (HVAC duct 1365188) is not rebuilt by the writer although Revit moves the element exactly (+2 ft, API readback); not a witness. Byte-identical output is still refused below
                    elif any(abs((b1[i][k] - b0[i][k]) - d[k]) > 1e-6 * max(1.0, abs(d[k])) + 1e-6 for i in (0, 1) for k in range(3)): bad.append('moved element %d: displacement in the output is not the requested (%.4g, %.4g, %.4g); measured box shift (%s)' % ((o['eid'],) + d + (' | '.join(', '.join('%.9g' % (b1[i][k] - b0[i][k]) for k in range(3)) for i in (0, 1)),)))
    for o in [r for r in mv if r['op'] == 'move']:      # no witness, no move: only classes whose displacement the gate can measure (instance box or record origin; wall / dimension origin below) are accepted. SketchPlane and GeoLocation moves used to pass on 'bytes differ' alone (c6x-rvtmatrix 2026-11-04; a project-location shift nobody can read back)
        if any(r.get('op') == 'rotate' and r['eid'] == o['eid'] for r in mv): continue
        try: cl = _bbox_class(src_buf, o['eid'])
        except Exception: cl = ''
        if cl in ('ProfileRoof', 'Floor', 'Ceiling', 'StairsElement', 'BaseRailing') and os.environ.get({'BaseRailing': 'RVTBALLET_ENABLE_RAILMOVE', 'ProfileRoof': 'RVTBALLET_ENABLE_ROOFMOVE', 'Floor': 'RVTBALLET_ENABLE_FLOORMOVE', 'Ceiling': 'RVTBALLET_ENABLE_CEILINGMOVE', 'StairsElement': 'RVTBALLET_ENABLE_STAIRMOVE'}[cl], '0' if cl in ('StairsElement', 'BaseRailing') else '1') == '1':      # c2x-opusmoves q139: Ceiling witness on by default (the edit layer limits the default to 2024-2026);      # c7x-opusmoves: witnessed by the bounding-box shift check above (header outline + zone cache); no box = no witness
            try: _ow = outline_shift(src_buf, nb, o['eid'])
            except Exception as _x: _ow = None; bad.append('moved element %d: %s outline/zone boxes could not be read (%s), so the move cannot be verified (refused)' % (o['eid'], cl, str(_x)[:100]))
            if _ow is not None:
                _d = (o['dx'], o['dy'], o['dz']); _pairs = list(zip(_ow['base']['outline'], _ow['out']['outline'])) + list(zip(_ow['base']['zone'], _ow['out']['zone']))
                if not _ow['base']['outline'] or not _ow['base']['zone'] or len(_ow['base']['zone']) != len(_ow['out']['zone']): bad.append('moved element %d: %s has no header outline / zone box pair to witness the move (refused)' % (o['eid'], cl))
                elif any(abs((v1[i] - v0[i]) - _d[i % 3]) > 1e-6 * max(1.0, abs(_d[i % 3])) + 1e-6 for v0, v1 in _pairs for i in range(6)): bad.append('moved element %d: %s outline/zone boxes did not shift by the requested (%.4g, %.4g, %.4g)' % (o['eid'], cl, *_d))
        elif cl == 'ElementGroup' and os.environ.get('RVTBALLET_ENABLE_GROUPMOVE') == '1':      # c7x-opusmoves queue 46: group move by rule (Revit twins c7grpmv24c/25/26, VM 6/6 PASS): group outline + zone box and every member must shift by d
            from . import edit as _edg
            _mem = sorted(set(_edg.MOVE_EXTRA)); _d = (o['dx'], o['dy'], o['dz'])
            _sh = lambda v0, v1: any(abs((v1[i] - v0[i]) - _d[i % 3]) > 1e-6 * max(1.0, abs(_d[i % 3])) + 1e-6 for i in range(6))
            if len(ops) != 1 or not _mem: bad.append('moved group %d: a group move is verified only as the single edit of a save, with its members known (refused)' % o['eid'])
            else:
                try: _ow = outline_shift(src_buf, nb, o['eid'])
                except Exception as _x: _ow = None; bad.append('moved group %d: outline/zone boxes could not be read (%s) (refused)' % (o['eid'], str(_x)[:100]))
                if _ow is not None:
                    _pairs = list(zip(_ow['base']['outline'], _ow['out']['outline'])) + list(zip(_ow['base']['zone'], _ow['out']['zone']))
                    if not _ow['base']['outline'] or not _ow['base']['zone'] or len(_ow['base']['zone']) != len(_ow['out']['zone']): bad.append('moved group %d: no header outline / zone box pair to witness the move (refused)' % o['eid'])
                    elif any(_sh(v0, v1) for v0, v1 in _pairs): bad.append('moved group %d: outline/zone boxes did not shift by the requested (%.4g, %.4g, %.4g)' % (o['eid'], *_d))
                for _m in _mem:
                    try: _b0, _b1 = _pair(_bbox_of, src_buf, nb, _m)
                    except Exception: _b0 = _b1 = None
                    if _b0 is not None:
                        if _b1 is None or _sh([*_b0[0], *_b0[1]], [*_b1[0], *_b1[1]]): bad.append('moved group %d: member %d box did not shift by the requested move' % (o['eid'], _m))
                        continue
                    _w0, _w1 = _pair(_trf_origin, src_buf, nb, _m)
                    if _w0 is None or _w1 is None or any(abs((_w1[i] - _w0[i]) - _d[i]) > 1e-6 * max(1.0, abs(_d[i])) + 1e-6 for i in range(3)): bad.append('moved group %d: member %d has no box and no readable origin shift (refused)' % (o['eid'], _m))
        elif cl and cl not in ('FamilyInstance', 'ImportInstance', 'SWall', 'LinearDimString', 'RvtLinkInstance', 'TextNote', 'Level', 'Grid', 'Viewport'): bad.append('moved element %d: class %s has no readable displacement witness, so the move cannot be verified (refused)' % (o['eid'], cl))
        elif cl in ('FamilyInstance', 'ImportInstance', ''):      # '' = the class index does not list the element (older files): box or record origin must witness
            try: has_box = _bbox_of(src_buf, o['eid']) is not None
            except Exception: has_box = False
            if not has_box:
                w0, w1 = _pair(_trf_origin, src_buf, nb, o['eid'])
                d = (o.get('dx', 0.0), o.get('dy', 0.0), o.get('dz', 0.0))
                if w0 is None or w1 is None or any(abs((w1[i] - w0[i]) - d[i]) > 1e-6 * max(1.0, abs(d[i])) + 1e-6 for i in range(3)): bad.append('moved element %d: no box and no readable record origin shift, so the move cannot be verified (refused)' % o['eid'])
    for o in [r for r in mv if r['op'] == 'rotate']:      # the rotation itself: the element's mesh must be turned by exactly o['deg'] about the vertical axis (rigid, z unchanged); FamilyInstance only, skipped when the geometry reader has no mesh for the SOURCE element
        try: t0 = _tris_of(src_buf, o['eid']); t1 = _tris_of(nb, o['eid']) if t0 else None
        except Exception: t0, t1 = None, None
        try: gd0 = _wall_line_dir(src_buf, o['eid']); gd1 = _wall_line_dir(nb, o['eid']) if gd0 else None
        except Exception: gd0, gd1 = None, None
        if gd0 is not None:      # wall: the location line direction must turn by exactly the requested angle (and the line origin must not stay behind while the planes turn)
            import math
            _th = math.radians(o['deg']); _ex = (math.cos(_th) * gd0[0] - math.sin(_th) * gd0[1], math.sin(_th) * gd0[0] + math.cos(_th) * gd0[1])
            if gd1 is None or abs(gd1[0] - _ex[0]) > 1e-6 or abs(gd1[1] - _ex[1]) > 1e-6: bad.append('rotated wall %d: the location line direction in the output is not the source turned by %.4g deg (the wall record would be inconsistent)' % (o['eid'], o['deg'])); continue
            if abs(math.remainder(o['deg'], 360.0)) > 1e-9:
                _go0 = _wall_line_origin(src_buf, o['eid']); _go1 = _wall_line_origin(nb, o['eid'])
                if _go0 is not None and _go1 is not None and max(abs(_go1[i] - _go0[i]) for i in range(2)) < 1e-9: bad.append('rotated wall %d: the location line origin did not move although the wall was rotated (refused)' % o['eid']); continue
        q0, q1 = _pair(_inst_trf, src_buf, nb, o['eid'])
        if q0 is not None and not _is_rotation(q0): q0 = None      # the tracer did not land on a real orientation matrix in this file (garbage / NaN / scaled): no witness
        w0, w1 = _pair(_trf_origin, src_buf, nb, o['eid'])
        if w0 is not None and w1 is None: bad.append('rotated element %d: the instance origin could not be read from the output, so the rotation cannot be verified (refused)' % o['eid'])
        if w0 is not None and w1 is not None:      # rotation is about the instance origin: the origin must shift by exactly the declared moves of this element (none = zero); a hidden translation passed the mesh fit (c2x-rvtmove, tests/test_save_move_then_rotate.py)
            dd = [sum(m.get(k, 0.0) for m in mv if m['op'] == 'move' and m['eid'] == o['eid']) for k in ('dx', 'dy', 'dz')]
            if any(abs((w1[i] - w0[i]) - dd[i]) > 1e-6 * max(1.0, abs(dd[i])) + 1e-6 for i in range(3)): bad.append('rotated element %d: the instance origin moved by (%.4g, %.4g, %.4g) ft, declared (%.4g, %.4g, %.4g)' % ((o['eid'],) + tuple(w1[i] - w0[i] for i in range(3)) + tuple(dd))); continue
        if q0 is not None:      # the record's own orientation matrix: independent of what the geometry reader can show
            if q1 is None or _rotz_residual(q0, q1, o['deg']) > 1e-6: bad.append('rotated element %d: the orientation matrix in the output is not the source turned by %.4g deg about the vertical axis' % (o['eid'], o['deg'])); continue
        if not t0: continue
        if not t1 or len(t1) != len(t0): continue      # the reader returns a DIFFERENT mesh for the output (2019/2022 sample instances: type geometry in local coordinates once the saved tessellation is dropped, 1368 -> 1239 vertices): no witness, not a failure (measured by tools/rvtrot_years.py); equal-count meshes are always compared
        if t1 == t0 and nb != src_buf: continue      # cached tessellation not rebuilt (same exemption as moves); byte-identical output is refused below
        import math
        th, res, dz = _rot_fit(t0, t1); err = abs(math.remainder(th - o['deg'], 360.0))
        if err > 1e-3 or res > 1e-4 or dz > 1e-5: bad.append('rotated element %d: the output is turned by %.4g deg (residual %.2g ft, dz %.2g), not the requested %.4g' % (o['eid'], th, res, dz, o['deg']))
    for o in [r for r in mv if r['op'] == 'move']:      # walls and linear dimensions: the placement origin in the record must move by exactly the requested displacement (the geometry reader has no mesh for a moved wall, and the box carries join extensions)
        if any(r.get('op') == 'rotate' and r['eid'] == o['eid'] for r in mv): continue
        try:
            if _bbox_class(src_buf, o['eid']) not in ('SWall', 'LinearDimString', 'RvtLinkInstance', 'TextNote', 'Grid', 'Viewport'): continue
            fl_ = _origin_field(src_buf, o['eid'])
        except Exception: fl_ = False
        w0, w1 = _pair(_trf_origin, src_buf, nb, o['eid'], fl_) if fl_ is not False else (None, None)
        d = (o['dx'], o['dy'], o['dz'])
        if w0 is None and _bbox_class(src_buf, o['eid']) == 'RvtLinkInstance': bad.append('moved Revit link instance %d: no readable record origin (Trf.m_or), so the move cannot be verified (refused)' % o['eid']); continue
        if _bbox_class(src_buf, o['eid']) == 'SWall':      # the location line itself must move (the Trf origin alone is not a wall move)
            g0, g1 = _pair(_wall_line_origin, src_buf, nb, o['eid'])
            if g0 is not None and (g1 is None or any(abs((g1[i] - g0[i]) - d[i]) > 1e-6 * max(1.0, abs(d[i])) + 1e-6 for i in range(3))): bad.append('moved wall %d: the wall location line in the output is not the source moved by (%.4g, %.4g, %.4g) (only a pattern origin moved)' % ((o['eid'],) + d)); continue
        if _bbox_class(src_buf, o['eid']) == 'Viewport':      # the label origin must move with the placement offset
            l0, l1 = _pair(_trf_origin, src_buf, nb, o['eid'], 'Viewport.m_labelOrigin')
            if w0 is None or l0 is None or l1 is None or any(abs((l1[i] - l0[i]) - d[i]) > 1e-6 * max(1.0, abs(d[i])) + 1e-6 for i in range(3)): bad.append('moved viewport %d: placement offset or label origin in the output is not the source moved by (%.4g, %.4g, %.4g)' % ((o['eid'],) + d)); continue
        if w0 is None and _bbox_class(src_buf, o['eid']) == 'TextNote': bad.append('moved text note %d: no readable TextElement.m_orig, so the move cannot be verified (refused)' % o['eid']); continue
        if w0 is None: continue
        if w1 is None or any(abs((w1[i] - w0[i]) - d[i]) > 1e-6 * max(1.0, abs(d[i])) + 1e-6 for i in range(3)): bad.append('moved element %d: the placement origin in the output is not the source moved by (%.4g, %.4g, %.4g)' % ((o['eid'],) + d))
    for o in dl:      # a declared deletion must really have happened: the gate accepts a manifest that names a still-present element as deleted (tests/test_save_escape_delete.py)
        if o['eid'] in a and o['eid'] in b: bad.append('element %d was declared deleted but is still in the output' % o['eid'])
    if dl:      # a delete must not touch the elements that survive: every element present before and after reads back with identical parameters (measured 0 drift: 2024 Construction wall delete)
        _own = {o['eid'] for o in tg + fl + mv} | (set(derived_echoes(src_buf, nb, ops)) if tg else set());      # c2x-opusmoves q140: moved/rotated elements of the same save are checked by the move check above (parameters except the move's own), so a level move next to a ceiling delete is not delete drift
        _drift = [e for e in a if e in b and e not in _own and g(a[e]) != g(b[e]) and not _sheet_unplace_only(g(a[e]), g(b[e]), set(a) - set(b), e)]      # the elements this same save edits by name are checked by the read-back above, not blamed on the delete (item 146)
        if _drift: bad.append('delete changed the parameters of %d surviving element(s) (e.g. %s)' % (len(_drift), ', '.join(str(e) for e in _drift[:3])))
        _rm = set(a) - set(b)      # c7x-opusmoves 2026-11-28: a member whose group is deleted in the same save leaves no stale member id (Revit's own HVAC 2024 sheet 1363532 delete removes member 1421763 AND group 1421764, twin c3xdel_sheet1363532); only a SURVIVING group (or any design option) is refused
        _gm = {e: w for e, w in membership(src_buf, _rm).items() if any((x.startswith('group ') and int(x.split()[1]) not in _rm) or x.startswith('design option') for x in w)}
        if _gm:      # HVAC 2024: deleting group member 1421734 was accepted and left it in ElementGroup 1421744's member set (a stale id); Revit semantics for deleting a group member are not reproduced, so refuse
            e0 = sorted(_gm)[0]; bad.append('delete would remove element %d which belongs to a group or design option (%s): the group keeps a stale member id; ungroup/edit in Revit instead' % (e0, '; '.join(_gm[e0])))
        _nest = {e: [int(i) for i in x.split(': ')[1].split(',')] for e, w in membership(src_buf, set(a) - set(b)).items() for x in w if x.startswith('nested in ')}
        _nest = {e: [i for i in ps if i not in set(a) - set(b)] for e, ps in _nest.items()}
        _nest = {e: ps for e, ps in _nest.items() if ps}
        if _nest:      # Facades 2024: child 593274 listed in parent 593273's m_subInstTable; deleting it alone leaves the parent's raw sub list dangling (no parameter shows it)
            e0 = sorted(_nest)[0]; bad.append('delete would remove element %d, a nested sub-component of surviving element(s) %s: the parent keeps a stale sub-component entry; delete the parent instead' % (e0, ','.join(str(i) for i in _nest[e0])))
        if os.environ.get('RVTBALLET_SURVIVOR_PARENTS', '1') == '1':      # c7x-opusmoves 2026-11-23: a survivor naming a removed id in its header parent lists is deleted by Revit on load (silent extra delete)
            try: _sp = survivor_parents(src_buf, nb)
            except Exception as e: raise OutputUnreadable('the survivors of the delete could not be checked for header parents (%s: %s); nothing was written' % (type(e).__name__, str(e)[:150])) from e
            if _sp: bad.append('delete leaves %d surviving element(s) that name a removed element in their header parent list (e.g. %d names %d in %s): Revit would delete them too when it opens the file' % (len({x[0] for x in _sp}), _sp[0][0], _sp[0][2], _sp[0][1]))
        _gone = set(a) - set(b)      # dangling references: no survivor may mention a removed id as a numeric value unless it already did before (2025 Snowdon: a LegendComponent referenced the deleted CompoundCeilingType, which the in-use count guard missed)
        if _gone:
            import re as _re
            _num = _re.compile(r"(?<=: )(\d{2,12})(?=[,}\]])|(?<=, )(\d{2,12})(?=[,}\]])")
            _dang = []
            for e, d in b.items():
                if e not in a: continue
                _was = {int(x) for t in _num.findall(repr(a[e])) for x in t if x}
                for t in _num.findall(repr(d)):
                    for x in t:
                        if x and int(x) in _gone and int(x) != e and int(x) not in _was: _dang.append((e, int(x)))
            if _dang: bad.append('delete leaves %d dangling reference(s) to removed elements (e.g. element %d mentions removed %d)' % (len(_dang), _dang[0][0], _dang[0][1]))
    for o in fl:
        if o['eid'] not in b: bad.append('field-edited element %d missing in the output' % o['eid'])
        else:
            x, y = g(a.get(o['eid'])), g(b.get(o['eid'])); ch = [k for k in set(x) | set(y) if x.get(k) != y.get(k) and y.get(k) != o['value']]   # reader aliases (e.g. Type Name) may carry the new name
            if o.get('pid') is not None and x == y: bad.append('element %d: the edit by parameter id %s is not visible in the reader view of the output, so the written value cannot be verified' % (o['eid'], o['pid']))
            if ch: bad.append('field-edited element %d: parameters changed (%s)' % (o['eid'], ', '.join('%s: %r -> %r' % (k, str(x.get(k))[:20], str(y.get(k))[:20]) for k in sorted(ch))[:200]))
    for o in tg:
        x, y = g(a.get(o['eid'])), g(b.get(o['eid'])); n = o['param']
        if o['eid'] not in b: bad.append('element %d missing in the output' % o['eid']); continue
        _ae = _assembly_echo(n, x, y)      # derived Assembly Description of the new Assembly Code (table-exact), may also disappear when the code is not in the table
        if len(y) + len([k for k in _ae if k in x and k not in y]) < len(x): bad.append('element %d lost parameters (%d -> %d)' % (o['eid'], len(x), len(y))); continue
        ch = {k for k in set(x) | set(y) if x.get(k) != y.get(k)}
        if n not in ch and not (n in x and x[n] == o['value']): bad.append('element %d: parameter %r unchanged by the edit' % (o['eid'], n))
        if o['op'] == 'set_string' and y.get(n) != o['value']: bad.append('element %d: %r reads back %r, not the requested value' % (o['eid'], n, str(y.get(n))[:30]))
        if o['op'] == 'set_num' and isinstance(y.get(n), (int, float)) and isinstance(o.get('value'), (int, float)) and abs(float(y[n]) - float(o['value'])) > 1e-6 * max(1.0, abs(float(o['value']))):      # severity: a wrong NUMBER inside the declared element used to pass (c1x-rvtmatrix 2026-11-02)
            bad.append('element %d: %r reads back %r, not the requested %r' % (o['eid'], n, y.get(n), o['value']))
        sib = {q.get('param') for q in tg if q['eid'] == o['eid'] and q is not o}      # parameters the same save edits on this element: each is verified by its own iteration, so they are not 'other' changes (c6x-rvtmatrix item 8)
        _d = _offset_echo(n, x, y) | _ae      # Top/Base Offset: the reader's derived 'Unconnected Height|Double' moves by exactly the offset delta (Revit-verified readback of the same quantity)
        if [k for k in ch - {n} - sib - _d if y.get(k) != y.get(n)]: bad.append('element %d: %d other parameter(s) changed (%s)' % (o['eid'], len(ch - {n} - sib), ', '.join('%s: %s -> %s' % (k, str(x.get(k))[:12], str(y.get(k))[:12]) for k in sorted(ch - {n} - sib, key=str)[:4])))
    if bad: raise sg.VerifyFailed('read-back of the edited element(s) failed: %s' % '; '.join(bad[:3]), {'n_unexpected': len(bad), 'unexpected': bad[:20]})


def _cloud_gate(*paths):
    from . import plat
    for f in paths:
        if f and plat.fsio.is_cloud_placeholder(f):
            raise CloudPlaceholder('the file is an online-only cloud placeholder (OneDrive/Dropbox) that is not downloaded yet; make it available offline first, then retry (nothing written): ' + f)


CHANGETYPE_DEP_REASONS = ('supports ', 'joined to ', 'connected to ', 'hosts ', 'attached to support ', 'joined family instance ', 'nesting parent of ', 'nested in ')      # c4x-opusyears 140


def risky_membership(mem, ops):
    """keep group / design-option reasons always; 'hosted on N' only for move/rotate ops on that element (a parameter edit of a hosted element does not change where it sits)"""
    moved = {o['eid'] for o in ops if o.get('op') in ('move', 'rotate')}; out = {}
    retyped = {o['eid'] for o in ops if o.get('op') == 'change_type'} if os.environ.get('RVTBALLET_CHANGETYPE_DEPS') != '1' else set()      # c4x-opusyears 140: a type change resizes the element; Revit adjusts attached/joined/connected/hosted-in elements (research bypass RVTBALLET_CHANGETYPE_DEPS=1)
    deleted = {o['eid'] for o in ops if o.get('op') == 'delete'}      # a deleted element still named by a dimension witness leaves 100+ raw mentions (Structural 2024 wall 585072); Revit's own cascade is unrecorded, so refuse until the paired VM run says
    for e, why in mem.items():
        w = [x for x in why if not x.startswith(('hosted on ', 'hosts ', 'joined to ', 'connected to ', 'supports ', 'dimensioned by ', 'level constrains ', 'grid constrains ', 'referenced by ', 'nested in ', 'nesting parent of ', 'joined family instance ', 'on a grid intersection ', 'associated with sketch curves ', 'attached to support ', 'member of system ')) or (e in moved and not x.startswith('member of system ')) or (e in deleted and x.startswith(('dimensioned by ', 'nested in ', 'joined family instance ', 'member of system '))) or (e in retyped and x.startswith(CHANGETYPE_DEP_REASONS))]      # Revit 2024 VM: Facades column 593361 (joined to 2) deleted alone = CorruptModelException 'needs to be recovered', gate had accepted it; beams without joins open clean
        if w: out[e] = w
    return out


def _roof_comove_exempt(mem, ops, d):
    """c7x-opusmoves q161 (proposal q153 in NEEDS-FROM-SAVEGATE): a plan move of a ProfileRoof that hosts exactly one element is the roof
    co-move rule of edit._move_roof (default on 2024-2026 since q151; judge1 strict VM PASS 9/9 by SAVE AS, hosted panel == Revit twin;
    the edit layer refuses pinned / grouped / referenced / room-storing / other-partition hosted instances itself). SAVE! refused it only
    because the generic dependents rule flags any 'hosts N' on a moved element. Exempt exactly that shape: move (not rotate), class
    ProfileRoof, the single reason 'hosts 1 element(s)', 2024-2026 file, RVTBALLET_ROOF_COMOVE not '0'. Every other reason still refuses."""
    if os.environ.get('RVTBALLET_ROOF_COMOVE', '1') == '0': return mem
    mv = {o['eid'] for o in ops if o.get('op') == 'move' and not o.get('dz')}; rot = {o['eid'] for o in ops if o.get('op') == 'rotate'}
    cand = [e for e, why in mem.items() if e in mv and e not in rot and list(why) == ['hosts 1 element(s)']]
    if not cand: return mem
    try:
        from .edit import _src_year
        if _src_year(d.path) not in (2024, 2025, 2026): return mem
    except Exception: return mem
    return {e: why for e, why in mem.items() if not (e in cand and _bbox_class(d.buf, e) == 'ProfileRoof')}


def rotate_connected_refusal(mem, ops):
    """c8x-rvtjudge2 2026-11-17 (Revit 2022 VM oracle, judge1 TWIN): a 30 deg ROTATE of family instance 731025, connected to only 4 MEP elements (below CONNECTED_MOVE_REFUSE), opened clean and read back right, but made PipingSystem 730260 report Volume 89.98 -> 0 (stable over two opens); the Revit-made twin (same rotate inside Revit) leaves the system unchanged. A move of the same element passes. So a rotate of any element with connector links is refused. Returns (eid, n) or None."""
    rot = {o['eid'] for o in ops if o.get('op') == 'rotate'}
    hits = sorted((e, int(x.split()[2])) for e, why in mem.items() if e in rot for x in why if x.startswith('connected to '))
    return hits[0] if hits else None


CONNECTED_MOVE_REFUSE = 1       # connected-MEP count from which a move/rotate is refused. Was 10 (23 hung Revit 2025, 3 'passed' under the old judge). c4x-opusyears j93 strict twin (Revit 2021 VM, rme_basic): fittings 508063 (connected to 4) and 479053 (connected to 3) moved by the product path opened clean, but Revit's own move also changes 8 / 6 connected ducts and fittings that our output leaves stale (semantic ESCAPE). So any connected element is refused.


def group_warning(ss, mid, buf):
    """warning text when a pending edit touches a group member / group instance / design-option element (None otherwise). Revit evidence (rac_advanced 2024, in-place move of one array-group member): the file opens, audits and regenerates cleanly, but that instance no longer matches the other 15 instances of its group type, so the copy is not what the user meant."""
    from .edit import compose
    ops = compose(list(ss.edits(mid).ops))      # what is really applied (a move +2 / -2 that cancels is not a move)
    if not ops: return None
    try: mem = risky_membership(membership(buf, {o['eid'] for o in ops}), ops)
    except Exception as e:
        if any(o.get('op') in ('move', 'rotate', 'delete', 'change_type') for o in ops):      # c4x-opusyears 141: the dependents refusals (connected/joined/attached/group, strict-twin evidence) need membership; a 3 GB scope crashed the worker on 2021 rme_basic and SAVE AS then wrote a move with only this warning
            from .edit import EditError
            raise EditError('could not check the dependents of the edited elements (%s): move/rotate/delete/change_type refused, nothing was written (retry with more free memory)' % str(e)[:150])
        return 'could not check whether the edited elements belong to a group or design option (%s): verify the copy in Revit' % e
    jm = sorted(e for e, why in mem.items() if any(x.startswith('joined to ') for x in why) and e in {o['eid'] for o in ops if o.get('op') in ('move', 'rotate')})
    if jm:      # Revit VM oracle (Snowdon Structural 2024 column 606069, joined to 4): the copy opens clean but the API shows shift 0, the edit is silently ignored/regenerated away
        from .edit import EditError
        raise EditError('element %d: move/rotate refused, it is joined to other elements; Revit opens the copy but ignores the new location (VM readback shift 0, measured). Unjoin it first, or move a non-joined element' % jm[0])
    jd = sorted(e for e, why in mem.items() if any(x.startswith('joined family instance ') for x in why) and e in {o['eid'] for o in ops if o.get('op') == 'delete'})
    if jd:      # Revit 2024 VM: Facades column 593361 (joined to 2) deleted alone: gate accepted, Revit CorruptModelException 'needs to be recovered'
        from .edit import EditError
        raise EditError('element %d: delete refused, it is a family instance joined to other elements; a copy with only this record removed failed to open in Revit (CorruptModelException, measured). Unjoin it first, or delete a non-joined element' % jd[0])
    ct = sorted(e for e, why in mem.items() if e in {o['eid'] for o in ops if o.get('op') == 'change_type'} and any(x.startswith(CHANGETYPE_DEP_REASONS) for x in why))
    if ct and os.environ.get('RVTBALLET_CHANGETYPE_DEPS') != '1':      # c4x-opusyears 140: Revit resizes the element and regenerates what is attached/joined/connected/hosted in it (same class as the strict-twin FAILs j89s attached framing, j93/j100 connected networks); a type-id swap leaves them stale
        from .edit import EditError
        raise EditError('element %d: change_type refused, it has dependents Revit would regenerate for the new type (%s); nothing was changed' % (ct[0], '; '.join(x for x in mem[ct[0]] if x.startswith(CHANGETYPE_DEP_REASONS))[:200]))
    rc = rotate_connected_refusal(mem, ops)
    if rc:
        from .edit import EditError
        raise EditError("element %d: rotate refused, it is connected to %d MEP element(s); in the Revit 2022 VM a rotate of an element connected to 4 MEP elements made a piping system read Volume 0 while Revit's own rotate does not (measured). Move it instead, or disconnect it first" % rc)
    cm = sorted((int(x.split()[2]), e) for e, why in mem.items() if e in {o['eid'] for o in ops if o.get('op') in ('move', 'rotate')} for x in why if x.startswith('connected to '))
    if cm and cm[-1][0] >= CONNECTED_MOVE_REFUSE:      # Revit 2025 VM (Snowdon Electrical): a move of eid 1403442 (connected to 23 MEP elements) was accepted by the gate but Revit hung/crashed 3/3 at dx 0.25 and 2.0 (dx 0.01 opened); instances connected to 3 passed. Revit regenerates the connected network, the writer moves one record
        from .edit import EditError
        raise EditError('element %d: move/rotate refused, it is connected to %d MEP element(s); Revit regenerates the connected network (its own move also moves or resizes the connected ducts/pipes/fittings, measured), and a copy with only this record moved leaves them stale or hung Revit in the VM. Disconnect it first, or move an unconnected element' % (cm[-1][1], cm[-1][0]))
    if not mem: return None
    e0 = sorted(mem)[0]
    return 'element %d is part of a group or design option, or is a moved element with dependents (hosted doors/windows, dimensions, level-relative elements) (%s): Revit opens such a copy without complaint, but a group member then differs from the other instances of its group type, a moved window/door can end up off its host wall, and dimensions or level-relative elements are not updated; check the copy in Revit before relying on it' % (e0, '; '.join(mem[e0]))


def noop_numeric_warnings(ops):
    """c4x-rvtwrite2 item 174: 'Unconnected Height' is stored on every wall but Revit ignores it when the wall top is constrained to a level (Revit 2026 API readback unchanged after an accepted, clean, exact-readback edit). The save cannot see the constraint, so say it."""
    return ['element %s: Unconnected Height was changed in the file, but if this wall\'s top is attached to a level Revit ignores that stored value and the wall keeps its height; change Top Offset / Base Offset instead, or verify in Revit' % o.get('eid') for o in ops if o.get('op') == 'set_num' and o.get('param') == 'Unconnected Height']


# Per-operation year gate for Revit 2020-2023 (c7x-opusyears). The savegate year list (RVT_WRITABLE) is year-wide, so a pre-2024 year can not be enabled
# without enabling every op. This table lets ONLY the listed ops through, and ONLY when RVTBALLET_PRE2024_OPS=1 (default OFF until 3 files per year are VM-green).
# Evidence per op (Autodesk samples, Revit VM judged): set_string 2020-2023 (Construction/rme templates), move of a family instance 2020-2023 (rst_basic/rme_basic).
PRE2024_OPS = {'2020': {'set_string', 'move', 'set_num', 'set_room_bounding'}, '2021': {'set_string', 'move', 'set_num', 'set_room_bounding'}, '2022': {'set_string', 'move', 'set_num', 'set_room_bounding'}, '2023': {'set_string', 'move', 'set_num', 'set_room_bounding', 'rotate'}}      # 2023 rotate: judge1 PASS on 3 Autodesk files (Arch_Link column, Technical_school planting, rme_basic column), env-gated only, not default-on; set_num: research generators widened it in-process; the env path now matches
# DEFAULT ON (no env needed), SAVE AS only (never save_overwrite / save_as_light / raw bytes: _guard refuses those for 2020-2023): ops with >= 3 Autodesk files
# VM-green in that year plus hostile-string and in-place verdicts (c6x-opusyears 2026-11-22; set_string 2022 and 2023: Construction, rst_basic, Precast CHS; judge1 full readback).
PRE2024_DEFAULT_SAVEAS = {'2020': {'set_string'}, '2021': {'set_string', 'set_num'}, '2022': {'set_string', 'set_num'}, '2023': {'set_string', 'set_num'}}      # 2020/2021 added c5x-opusyears: 3 VM-green files each (2020 rst_basic/Commercial/rme_basic, 2021 rst_basic/Construction/Precast CHS) + hostile + in-place PASS; 2020 test run on remote-host (DS_YEARS=2020, rst_basic > 3 GB)
PRE2024_DEFAULT_NUM_PARAMS = {'Width on side 2', 'Width Factor'}      # c5x-opusyears: set_num default-on 2021-2023 covers ONLY these parameters: 3 Autodesk files per year VM-green (rst_basic Width Factor j15, Construction j19 + Precast CHS j28 'Width on side 2'); negative sizes refused by validate_op; tests/test_pre2024_default_setnum.py
PRE2024_DEFAULT_OVERWRITE = {'2020': {'set_string'}, '2021': {'set_string'}, '2022': {'set_string'}, '2023': {'set_string'}}      # c5x-opusyears: SAVE! (overwrite) of 2020-2023, ONLY when the user switched SAVE! on (Config.allow_overwrite / RVTBALLET_ALLOW_OVERWRITE=1; off by default for every year) and with the same scope as the SAVE AS default (Comments, .rvt/.rte, non-workshared). Evidence: product in-place SAVE! VM-green on 3 Autodesk files per year (j32 + jnext/j15: 2020 rst_basic/Commercial/Residential, 2021-2023 Construction/rst_basic/Precast CHS), kill -9 / disk-full / backup+restore offline PASS per year; tests/test_pre2024_overwrite_optin.py
def _buf_year(buf):
    import re
    from .edit import WL      # cfb lives in write-lab; edit.py only adds it to sys.path lazily, so a fresh process (open of a 2020-2023 file) had ModuleNotFoundError here
    if WL not in sys.path: sys.path.insert(0, WL)
    import cfb
    try: d = bytes(cfb.CFB(bytes(buf)).streams()['BasicFileInfo'].data)
    except Exception: return None
    for off in (0, 1):      # the UTF-16 text can start at an odd byte (as segedit.file_version)
        y = _bfi_year(d[off:].decode('utf-16le', 'ignore'))
        if y: return y
    return None
def _bfi_year(t):
    """year string from BasicFileInfo text, anchored on 'Autodesk Revit NNNN' / 'Format: NNNN' (as segedit.file_version); c2x-opusmoves 2026-11-27:
    the bare first 20xx can be a central-file path ('\\2026\\') or a build string, which widened RVT_WRITABLE with the wrong year (savegate reads its own anchored year, so a misread was a refusal, never an escape)"""
    import re
    m = re.search(r'(?:Autodesk Revit|Format:)\s*(20[12]\d)', t)
    if m: return m.group(1)
    return None      # no anchored year: the open is not widened (savegate then refuses a 2020-2023 save)
def _release_frozen(fn):
    """c5x-opusyears: gc.freeze() calls inside a save (rvt_fast extract, fastquery Engine before its worker fork) move every object of that save, cyclic
    garbage included, into the permanent generation, which is never collected: a long-lived viewer grew ~0.22 GB per 5 MB save (0.72 -> 2.71 GB over 10).
    The readers keep their fast path during the save; when the save entry point returns, the permanent generation goes back to the collector and is collected.
    tests/test_save_memory_not_retained.py"""
    import functools
    @functools.wraps(fn)
    def w(*a, **k):
        prev = os.environ.get('RVT_CORE_NOCACHE'); os.environ['RVT_CORE_NOCACHE'] = '1'      # c5x-opusyears: a save only decodes TEMP copies; rvt_fast cached each as a .rvtc keyed by path/mtime/inode (never reused, never pruned): 2 saves of a 5 MB template left 12 files / 109 MB, a remote-host HOME reached 79 GB. Workers inherit the switch. tests/test_save_no_cache_litter.py
        try: return fn(*a, **k)
        finally:
            if prev is None: os.environ.pop('RVT_CORE_NOCACHE', None)
            else: os.environ['RVT_CORE_NOCACHE'] = prev
            import gc
            if gc.get_freeze_count(): gc.unfreeze(); gc.collect()
            if sys.platform.startswith('linux'):      # c5x-opusyears: give the save's freed heap back to the OS: on a 4 MB 2022 template the viewer kept 0.55 GB after SAVE AS, 0.21 GB after malloc_trim (repeated partition decompressions fragment glibc's heap; nothing is referenced)
                try: import ctypes; ctypes.CDLL('libc.so.6').malloc_trim(0)
                except Exception: pass
    return w
def _pre2024_gate(fn):
    import functools
    @functools.wraps(fn)
    def w(ss, mid, src, *a, **k):
        if ss is None: return fn(ss, mid, src, *a, **k)      # no session: the wrapped function's own early refusals (cloud placeholder) run first
        env = os.environ.get('RVTBALLET_PRE2024_OPS') == '1'
        ow = fn.__name__ == 'save_overwrite' and bool(getattr(ss.cfg, 'allow_overwrite', False))      # SAVE! only when the user switched it on
        if k.get('new_bytes') is not None or not (env or fn.__name__ == 'save_as' or ow): return fn(ss, mid, src, *a, **k)
        sg = _import(); ops = list(ss.edits(mid).ops)
        if sg is None or not ops: return fn(ss, mid, src, *a, **k)
        d0 = ss.doc(mid, src); y = str(d0.version) if str(d0.version) in PRE2024_OPS else None      # year sniffed by savegate at open: no second CFB parse of a large buffer on every SAVE AS
        ok = PRE2024_OPS.get(y) if env else (PRE2024_DEFAULT_OVERWRITE if ow else PRE2024_DEFAULT_SAVEAS).get(y)
        why = None
        if not env and os.path.splitext(src)[1].lower() not in ('.rvt', '.rte'): ok = None; why = 'the default edits for this year cover project and template files only (.rvt, .rte)'      # c5x-opusyears: default-on evidence is project/template files only; a 2022 family (.rfa) was saved by default with no Revit evidence
        if not env and ok and not (worksharing_state(d0.buf) or '').startswith('Not enabled'): ok = None; why = 'this is a workshared file (central or local copy): pre-2024 workshared saves are not Revit-verified'      # c5x-opusyears: default-on evidence is non-workshared files only (17 of 25 real 2020-2023 files are workshared)
        if not env and any(o.get('op') == 'set_string' and not (o.get('kind') == 'AString' and o.get('field') == 'ParamValueAString.m_value' and o.get('param') == 'Comments') for o in ops): ok = None      # default-on covers only the VM-evidenced form (a named text PARAMETER value); raw field writes (type names, ...) still need the env
        if not env and any(o.get('op') == 'set_num' and o.get('param') not in PRE2024_DEFAULT_NUM_PARAMS for o in ops): ok = None      # default-on numbers: only the VM-evidenced parameters (raw fields have no param name)
        if not ok or any(o.get('op') not in ok for o in ops):
            d0._pre2024_why = why      # c7x-opusyears: _guard names the real reason (a workshared 2023 real file was told 'another op, raw bytes, ...')
            return fn(ss, mid, src, *a, **k)      # not approved: _guard refuses the write of a pre-2024 document
        from savegate import adapters
        old = adapters.RVT_WRITABLE; adapters.RVT_WRITABLE = tuple(old) + (y,); d = ss.doc(mid, src); d._pre2024_ok = True
        try: return fn(ss, mid, src, *a, **k)
        finally: adapters.RVT_WRITABLE = old; d._pre2024_ok = False
    return w

@_release_frozen
@_pre2024_gate
def save_as(ss, mid, src, dest, overwrite=False, new_bytes=None, manifest=None):
    """SAVE AS: never touches the source. new_bytes defaults to the loaded bytes (identity save)."""
    if os.path.exists(dest) and (os.path.normcase(os.path.realpath(dest)) == os.path.normcase(os.path.realpath(src)) or os.path.samefile(dest, src)): raise BadDest('destination is the source file (use SAVE to overwrite)')      # library-level guard: SAVE AS must never reach the in-place path (workshared/group/layout gates live in save_overwrite)
    _keep_ext(src, dest)
    _cloud_gate(src, dest); ss.progress.pop(mid, None); _stage(ss, mid, 'applying edits'); check_memory_early(src); d = ss.doc(mid, src); d.adapter.report = lambda t: _stage(ss, mid, t); _refuse_damaged(d)
    if new_bytes is None and os.environ.get('RVTBALLET_ALLOW_WORKSHARED') != '1' and not (worksharing_state(d.buf) or '').startswith('Not enabled'):
        # c7x-opusmoves q63: geometry edits (move/rotate/delete/copy/add) on a workshared model: Revit 2024 refuses the same move on the same file (VM j109: "Can't obtain permission
        # to edit the element: The Central Model is inaccessible") and the writer does not maintain element ownership / worksharing bookkeeping, so the copy is not Revit-equivalent
        from .edit import compose as _compose
        _geo = sorted({o.get('op') for o in _compose(list(ss.edits(mid).ops))} - {'set_string', 'set_num'})
        if _geo: raise Workshared('SAVE AS refused: %s on a workshared model (Worksharing: %s) is not supported: Revit itself refuses this edit without element ownership, and the writer does not maintain worksets or ownership. Parameter edits are still allowed. Nothing was written.' % ('/'.join(_geo), worksharing_state(d.buf) or 'unreadable'))
    check_memory(src, d.buf)      # TooBig (507) before any work; the UI then offers the labelled limited verification
    gw = group_warning(ss, mid, d.buf) if new_bytes is None else None
    explicit = new_bytes is not None
    new_bytes, manifest = _pending(ss, mid, d, new_bytes, manifest); _refuse_bad_output(new_bytes, ref=d.buf); _stage(ss, mid, 'verifying and writing')
    exp = [] if explicit else expectations(ss.edits(mid).ops, [int(k[3:]) for k in manifest.get('deleted', ())])
    r = result_json(_guard(_import().save_as, d, new_bytes, dest, manifest, overwrite=overwrite))
    if exp: r['expectations'] = exp      # replayable by tools/rvt_expect_check.py through the Revit API
    if gw: r.setdefault('warnings', []).append(gw)
    if not explicit: r.setdefault('warnings', []).extend(noop_numeric_warnings(ss.edits(mid).ops))
    lc = layout_changes(d.buf, new_bytes) if new_bytes is not d.buf else []
    if lc is None: r.setdefault('warnings', []).append('the page-layout check could not run: this output is NOT confirmed to keep the layout of the source')
    elif lc: r.setdefault('warnings', []).extend('page layout of %s changed (%s -> %s, %+d bytes): this layout is NOT confirmed to open in Revit; verify the copy in Revit before relying on it' % (k, la, lb, dz) for k, la, lb, dz in lc)
    _note_derived(ss, mid, r)
    return r


@_release_frozen
def save_as_light(ss, mid, src, dest, overwrite=False):
    """SAVE AS with LIMITED verification (rvtballet.lightverify) for models too large for the element-level verify. Explicit opt-in, SAVE AS only: never used for overwrite."""
    from .lightverify import light_verify
    _keep_ext(src, dest)
    _cloud_gate(src, dest); ss.progress.pop(mid, None); _stage(ss, mid, 'applying edits'); d = ss.doc(mid, src, precheck=False); _refuse_damaged(d)
    # c4x-opusyears: the light path skipped group_warning and the delete/move read-backs of _readback; geometry ops are refused below, group_warning still runs.
    from .edit import compose as _compose
    _unver = sorted({o.get('op') for o in _compose(list(ss.edits(mid).ops))} - {'set_string', 'set_num'})
    if _unver:      # c4x-opusyears 109: _light_readback reads back only by-name parameter edits; a move/rotate/delete/add got NO read-back, and a delete skipped the
        # survivor / dangling-reference / group / nested checks of _readback (2024 HVAC: deleting connected fitting 1467511 leaves 3 ducts naming it in m_deletion; Revit deletes such survivors on open)
        from .lightverify import LightVerifyFailed
        raise LightVerifyFailed('limited SAVE AS refused: limited verification can only read back parameter edits, not %s; the full verification is needed for those (it needs more memory). Nothing was written.' % '/'.join(_unver))
    gw = group_warning(ss, mid, d.buf)      # parameter edits only from here: refusals raise, a group member / unknown membership becomes a warning as on SAVE AS
    new_bytes, manifest = _pending(ss, mid, d, None, None, light=True); _refuse_bad_output(new_bytes, ref=d.buf); n = len(ss.edits(mid).ops)
    _stage(ss, mid, 'limited verification (structure only)'); rep = light_verify(d.buf, new_bytes, max(1, n))
    _stage(ss, mid, 'writing'); r = result_json(_guard(_import().save_as, d, new_bytes, dest, manifest, overwrite=overwrite, verify=False))
    r['verify'] = rep; r['limited_verification'] = True
    if gw: r.setdefault('warnings', []).append(gw)
    lc = layout_changes(d.buf, new_bytes)
    lw = ['the page-layout check could not run: this output is NOT confirmed to keep the layout of the source'] if lc is None else ['page layout of %s changed (%s -> %s, %+d bytes): NOT confirmed to open in Revit' % (k, la, lb, dz) for k, la, lb, dz in (lc or [])]
    r['warnings'] = r.get('warnings', []) + lw + ['LIMITED verification only (no element-level comparison): the output is structurally consistent with the source (all untouched streams identical, only %d gzip member(s) of the edited partition changed) but it is NOT confirmed that only the declared elements changed or that Revit accepts it. Open the copy in Revit before relying on it.' % rep['changed_members']]
    return r


@_release_frozen
@_pre2024_gate
def save_overwrite(ss, mid, src, force=False, new_bytes=None, manifest=None):
    """SAVE! : overwrite the source (needs allow_overwrite + open gate; Conflict if the file changed since load unless force)"""
    _cloud_gate(src); _network_gate(src); ss.progress.pop(mid, None); _stage(ss, mid, 'applying edits'); check_memory_early(src); d = ss.doc(mid, src); d.adapter.report = lambda t: _stage(ss, mid, t); _refuse_damaged(d)
    ws = worksharing_state(d.buf)      # c5x-opusyears: before check_memory: a workshared model must get the 'workshared' answer (it can never be overwritten), not a TooBig that suggests closing programs and retrying
    if not (ws or '').startswith('Not enabled') and os.environ.get('RVTBALLET_ALLOW_WORKSHARED') != '1':
        raise Workshared('overwrite refused: the model is %s (Worksharing: %s); worksets and the central link are not maintained by the writer. Use SAVE AS and check the copy in Revit; the file was not touched.' % ('workshared' if ws else 'of unknown worksharing state', ws or 'unreadable'))
    check_memory(src, d.buf)
    if os.path.islink(d.path): d.path = os.path.realpath(d.path)      # SAVE! of a symlinked source must replace the real file and keep the link (savegate replaces the link itself otherwise)
    from .edit import compose
    ops = compose(list(ss.edits(mid).ops)) if new_bytes is None else []
    if ops and os.environ.get('RVTBALLET_ALLOW_GROUP_EDIT') != '1':
        _stage(ss, mid, 'checking groups and design options')
        try: mem = risky_membership(membership(d.buf, {o['eid'] for o in ops}), ops)
        except OSError as e: raise DiskError('overwrite refused: disk error while checking the edited elements (%s); the file was not touched. Free disk space or use SAVE AS elsewhere.' % e)
        except Exception as e: raise GroupOrOption('overwrite refused: could not check whether the edited elements belong to a group or design option (%s); the file was not touched. Use SAVE AS.' % e)
        if mem: mem = _roof_comove_exempt(mem, ops, d)
        if mem:
            e0 = sorted(mem)[0]
            raise GroupOrOption('overwrite refused: element %d is part of a group or design option, or is a moved element with dependents (hosted elements, dimensions, level-relative elements) (%s); such edits can leave an inconsistent model that Revit still opens. Use SAVE AS and check the copy; the file was not touched.' % (e0, '; '.join(mem[e0])))
    new_bytes, manifest = _pending(ss, mid, d, new_bytes, manifest); _refuse_bad_output(new_bytes, ref=d.buf); _stage(ss, mid, 'verifying and writing')
    lc = layout_changes(d.buf, new_bytes) if new_bytes is not d.buf else []
    if lc is None and os.environ.get('RVTBALLET_ALLOW_LAYOUT_CHANGE') != '1': raise LayoutChanged('overwrite refused: the page-layout check could not run, so the output is not known to keep the source layout. Use SAVE AS (override: RVTBALLET_ALLOW_LAYOUT_CHANGE=1).')
    if lc and os.environ.get('RVTBALLET_ALLOW_LAYOUT_CHANGE') != '1':
        raise LayoutChanged('overwrite refused: the page layout of %s would change (%s -> %s, %+d bytes) and this is not confirmed to open in Revit. Use SAVE AS and check the copy (override: RVTBALLET_ALLOW_LAYOUT_CHANGE=1).' % (lc[0][0], lc[0][1], lc[0][2], lc[0][3]))
    try: nlink = os.stat(d.path).st_nlink
    except OSError: nlink = 1
    if nlink > 1 and os.environ.get('RVTBALLET_ALLOW_HARDLINKS') != '1':
        raise HardLinked('overwrite refused: the file has %d hard links; the save would replace this name only and leave the other name(s) with the OLD content. The file was not touched. Use SAVE AS, or set RVTBALLET_ALLOW_HARDLINKS=1 if you accept the divergence' % nlink)
    exp = expectations(ops, [int(k[3:]) for k in manifest.get('deleted', ())]) if ops else []
    r = result_json(_guard(_import().save, d, new_bytes, manifest, force=force))
    if exp: r['expectations'] = exp      # same as SAVE AS: replayable by tools/rvt_expect_check.py / rvt_judge1 (c4x-rvtmatrix item 261: the in-place response used to carry none)
    _note_derived(ss, mid, r)
    if ops: r.setdefault('warnings', []).extend(noop_numeric_warnings(ops))
    if nlink > 1: r.setdefault('warnings', []).append('the file had %d hard links: the save replaced this name only, the other name(s) still hold the OLD content' % nlink)
    del ss.edits(mid).ops[:ss.applied.pop(mid, 0)]          # only the ops that were applied are in the file now
    if not ss.edits(mid).ops:
        from . import editstore; editstore.sync(src, [], None)      # nothing pending any more: the stored copy goes
    return r


def backups(src):
    sg = _import()
    import time
    src = os.path.realpath(src)      # backups of a symlinked source are made for the real file
    return [{'n': i, 'name': n, 'path': p, 'size': sz, 'mtime': time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(os.stat(p).st_mtime))}
            for i, (n, p, sz) in enumerate(sg.list_backups(src))]


def restore_backup(ss, mid, src, n=0):
    """put backup n (0 = newest) back over the source (savegate backs the current file up first); the doc is re-opened so the fingerprint matches"""
    if isinstance(n, bool) or not isinstance(n, int) or n < 0: raise ValueError('backup number must be a non-negative integer')      # a negative n indexed from the end of the list
    sg = _import(); ss.close(mid); ops = ss.edits(mid).ops; kept = list(ops); src = os.path.realpath(src)      # a symlinked source is restored in its real file
    try:
        from savegate import atomic as _at
        from savegate.errors import ReadOnlyTarget
        if os.path.exists(src) and _at.is_readonly(src): raise ReadOnlyTarget('%s is read-only: restoring would overwrite a file marked read-only; clear the flag first (nothing was changed)' % src)      # save refuses read-only targets (409 read_only); restore replaces the file too, so it must obey the same flag
        used = sg.restore(src, n)
    except BaseException:
        ops[:] = kept; raise           # a refused restore (corrupt/missing backup, lock) left the file as it was: the user's pending edits stay too
    ops.clear()                        # pending edits were recorded against the old content: only a restore that happened drops them
    from . import editstore; editstore.sync(src, [], None)
    from savegate.atomic import sha256_file
    return {'ok': True, 'restored_from': used, 'sha256': sha256_file(src)[:12], 'size': os.path.getsize(src)}


def recoverable(ss):
    """edit journals of sessions that never closed (crash / kill), excluding this server's own live sessions"""
    sg = _import(); live = {d.journal.path for d in ss.docs.values() if d.journal}
    out = []
    for p, ents in sg.recover():
        if p in live: continue
        src = next((e.get('source') for e in ents if e.get('kind') == 'open'), None)
        out.append({'journal': p, 'source': src, 'entries': len(ents), 'last': ents[-1].get('kind'), 'stage': ents[-1].get('stage') or ents[-1].get('kind')})
    return out


def sync_edits(ss, mid, src):
    """persist the pending edit list (see editstore); called after every change of it"""
    from . import editstore
    d = ss.docs.get(mid)
    sha = d.fingerprint.sha256 if d is not None and getattr(d, 'fingerprint', None) else None
    if sha is None and ss.edits(mid).ops: return             # no loaded document = no fingerprint to bind the ops to: do not store unbound ops
    editstore.sync(src, ss.edits(mid).ops, sha)


def recover_edits(ss, mid, src):
    """replay the stored ops of this file through add_edit (trial replay each); all or nothing"""
    from . import editstore
    d = ss.doc(mid, src); ops, why = editstore.load(src, d.fingerprint.sha256)
    if why: raise StaleEdits(why)
    if not ops: return {'ok': True, 'n': len(ss.edits(mid).ops), 'recovered': 0}
    e = ss.edits(mid); before = list(e.ops)
    try:
        add_edits(ss, mid, src, ops)
    except BaseException:
        e.ops[:] = before; sync_edits(ss, mid, src); raise
    return {'ok': True, 'n': len(e.ops), 'recovered': len(ops)}


def _refuse_dim_moves(buf, ops):
    """a LinearDimString move changes the record origin (the gate sees it) but Revit 2024 reads identical dimension segment origins afterwards (c2x-rvtmatrix, Snowdon Plumbing VM): the viewer must not promise it"""
    from .edit import EditError
    mv = [o for o in ops if o.get('op') == 'move']
    if not mv: return
    try: cls = _bbox_classes(buf, list({o['eid'] for o in mv}))
    except Exception: cls = {}
    for o in mv:
        if True:
            cl = cls.get(o['eid'], '')
            if cl == 'LinearDimString': raise EditError('element %d is a dimension: Revit does not honour a moved dimension record, so the move is refused' % o['eid'])


def _refuse_edit_of_deleted(prior, new_ops):
    """an edit on an element that an earlier queued op deletes can never take effect (the delete wins); accepting it would report success for an edit that is silently dropped"""
    from .edit import EditError
    gone = {o.get('eid') for o in prior if o.get('op') == 'delete'}
    tgt = lambda o: [o.get(k) for k in ('type_eid', 'target') if isinstance(o.get(k), int)]      # c4x-opusyears 177: ids an op points AT (change_type, set_type_material, set_type_eid)
    named = {t for o in prior if o.get('op') != 'delete' for t in tgt(o)}
    for o in new_ops:
        if o.get('op') != 'delete' and o.get('eid') in gone: raise EditError('element %s is already queued for deletion: edit it before deleting it, or undo the delete first; nothing was recorded' % o.get('eid'))
        if o.get('op') != 'delete' and any(t in gone for t in tgt(o)): raise EditError('element %s is queued for deletion in this save: an edit cannot point at it; nothing was recorded' % [t for t in tgt(o) if t in gone][0])
        if o.get('op') == 'delete' and o.get('eid') in named: raise EditError('element %s is the new type/material/target of an edit queued in this save: deleting it would leave that edit pointing at a removed element; nothing was recorded' % o.get('eid'))
        if o.get('op') == 'delete': gone.add(o.get('eid'))
        else: named.update(tgt(o))


@_release_frozen
def add_edit(ss, mid, src, op):
    """record an edit after a trial replay on the loaded bytes (so an op the writer cannot apply is refused now, not at save time)"""
    from .edit import apply_full, validate_op
    op = validate_op(op)
    from .edit import EditError
    try: d = ss.doc(mid, src); _refuse_dim_moves(d.buf, [op]); e = ss.edits(mid); _refuse_edit_of_deleted(e.ops, [op]); _, deleted = apply_full(d.buf, e.ops + [op])
    except ValueError as ex:      # the reader's own refusal of a damaged file ('file truncated: ...'): a clean 409, not a bare 500
        if 'truncated' in str(ex).lower() or 'corrupt' in str(ex).lower(): raise SourceDamaged('the model file is damaged (%s); nothing was written' % str(ex)[:160])
        raise
    except EditError as ex:      # c5x-opusyears: setting a parameter BACK to its value in the file undoes the pending edits of that parameter (it was refused while the earlier edit stayed queued, so a later save wrote the value the user had cleared); tests/test_edit_revert_to_source_value.py
        key = lambda o: (o.get('eid'), o.get('op'), o.get('param'), o.get('param_id'), o.get('field'))
        if 'already has the value' not in str(ex) or op.get('op') != 'set_string' or not any(key(o) == key(op) for o in e.ops): raise
        rest = [o for o in e.ops if key(o) != key(op)]; _, deleted = apply_full(d.buf, rest) if rest else (None, [])
        e.ops[:] = rest; sync_edits(ss, mid, src)
        return {'ok': True, 'n': len(e.ops), 'ops': e.ops, 'manifest': e.manifest(deleted), 'reverted': True}
    e.ops.append(op); sync_edits(ss, mid, src)
    return {'ok': True, 'n': len(e.ops), 'ops': e.ops, 'manifest': e.manifest(deleted)}


def add_edits(ss, mid, src, ops):
    """record several edits after ONE trial replay of the whole list (add_edit replays everything per call: about 20 s each on a 28 MB model). All or none: a refusal of any op leaves the recorded edits as they were."""
    from .edit import apply_full, validate_op
    ops = [validate_op(o) for o in ops]
    try: d = ss.doc(mid, src); _refuse_dim_moves(d.buf, ops); e = ss.edits(mid); _refuse_edit_of_deleted(e.ops, ops); _, deleted = apply_full(d.buf, e.ops + ops)
    except ValueError as ex:
        if 'truncated' in str(ex).lower() or 'corrupt' in str(ex).lower(): raise SourceDamaged('the model file is damaged (%s); nothing was written' % str(ex)[:160])
        raise
    e.ops.extend(ops); sync_edits(ss, mid, src)
    return {'ok': True, 'n': len(e.ops), 'ops': e.ops, 'manifest': e.manifest(deleted)}


class BadDest(Exception): pass


class StaleEdits(Exception): pass


def _keep_ext(src, dest):
    """c5x-opusyears 2026-11-22: a SAVE AS copy keeps the source's Revit extension (case aside). Revit decides project / template / family by the
    extension and rejects a mislabeled copy ("not a valid .rvt file"; the CLI already refused any change); the default save path wrote a 2022 template's
    bytes as .rvt, .rfa and as an extension-less file. tests/test_saveas_extension_kept.py"""
    se, de = os.path.splitext(src)[1].lower(), os.path.splitext(dest)[1].lower()
    if se in ('.rvt', '.rte', '.rfa', '.rft') and de != se:
        raise BadDest('destination extension %s differs from the source %s: Revit decides project / template / family by the extension and would reject the copy; keep %s' % (de or '(none)', se, se))


def check_dest(dest, src):
    """SAVE AS destination sanity, before anything is read or verified. Raises BadDest."""
    if not isinstance(dest, str) or not dest.strip(): raise BadDest('destination path required')
    if '\0' in dest or len(dest) > 4096: raise BadDest('destination path is invalid (NUL or too long)')
    if not os.path.isabs(dest): raise BadDest('destination must be an absolute path')
    if os.path.basename(dest) in ('', '.', '..') or dest.endswith(('/', os.sep)): raise BadDest('destination must name a file')
    if os.path.realpath(dest) != os.path.realpath(src) and os.path.splitext(dest)[1].lower() not in ('.rvt', '.rte', '.rfa', '.rft'): raise BadDest('destination must end in .rvt, .rte, .rfa or .rft')
    _keep_ext(src, dest)      # c5x-opusyears: same extension as the source (was: same kind only, so a template .rte passed as a project .rvt)
    from . import plat
    _bn = plat.fsio.bad_filename(os.path.basename(dest))
    if _bn: raise BadDest(_bn)
    d = os.path.dirname(dest)
    if not os.path.isdir(d): raise BadDest('destination folder does not exist: %s' % d)
    if os.path.lexists(dest) and not os.path.isfile(dest) and not os.path.islink(dest): raise BadDest('destination exists and is not a regular file')
    same = os.path.normcase(os.path.realpath(dest)) == os.path.normcase(os.path.realpath(src))
    try: same = same or (os.path.exists(dest) and os.path.samefile(dest, src))      # case-insensitive filesystems, hard links
    except OSError: pass
    if same: raise BadDest('destination is the source file (use SAVE to overwrite)')
    return dest


class HardLinked(Exception):
    """SAVE! source has more than one hard link: an atomic replace would split the names"""


class NetworkFS(Exception):
    """SAVE! source is on a network share or FUSE mount: rename/flush are not atomic there and sync clients may upload a half-written file"""


def _network_gate(path):
    from . import plat
    k = plat.fsio.network_fs_kind(path)
    if k and os.environ.get('RVTBALLET_ALLOW_NETWORK_OVERWRITE') != '1':
        raise NetworkFS('the model is on a network or FUSE file system (%s): rename and flush are not atomic there, so SAVE! is refused and the file was not touched. Use SAVE AS to a local folder, or set RVTBALLET_ALLOW_NETWORK_OVERWRITE=1 if you accept that risk' % k)


class CloudPlaceholder(Exception):
    """source or destination is an online-only OneDrive/Dropbox file"""


class LayoutChanged(Exception):
    """overwrite refused: the page layout of a stream differs from the source (not confirmed to open in Revit)"""


def layout_changes(src_bytes, out_bytes):
    """streams whose page layout (full pages, last-page capacity) or size differs: [(stream, (full, cap_last) src -> out, size delta)]. Returns None when the check could not run (write-lab modules missing / parse error): callers must treat None as UNKNOWN, never as clean."""
    try:
        from .edit import WL
        if WL not in sys.path: sys.path.insert(0, WL)
        import cfb, rvtw
        a = cfb.CFB(src_bytes).streams(); b = cfb.CFB(out_bytes).streams(); out = []
        for k in a:
            if k not in b or a[k].data == b[k].data or not k.startswith('Partitions/'): continue
            sa, sb = rvtw.Stream(a[k].data), rvtw.Stream(b[k].data)
            la, lb = (sa.full, getattr(sa, 'cap_last', None)), (sb.full, getattr(sb, 'cap_last', None))
            if la != lb or len(a[k].data) != len(b[k].data): out.append((k, la, lb, len(b[k].data) - len(a[k].data)))
        return out
    except Exception:
        return None


def _gc_after(fn):
    """item 49: the reader contexts a read-back builds are reference cycles; collecting once the call has returned (its locals gone) keeps rss flat over chained in-place saves (without it ~200 MB per save stayed allocated until the memory guard refused)"""
    import functools, gc
    @functools.wraps(fn)
    def w(*a, **k):
        try: return fn(*a, **k)
        finally: gc.collect()
    return w


_read_params = _gc_after(_read_params); _readback = _gc_after(_readback)
