"""Element-level snapshot for RvtAdapter(elements_fn=...): decodes the output with the pure-Python reader and
returns {element_id: comparable} (class + geometry bbox/confidence + solids hash). Heavy for big files: run the
save verification for RVT on a worker host; for the small writer scenes it takes seconds."""
from .envpath import env_dir
import os, sys, tempfile, hashlib, json, re

MIRRORS = {}      # c4x-opusyears 221: sha256(file) -> name-mirror pairs, filled by the record pass of _elements (see mirror_pairs)


def _mirror_from_recs(recs):
    """{element id: [surrogate id, element name, surrogate name]} for every type (m_symbolInfo.m_name + m_partitionSurrogateId) or
    family (m_name + m_surrogateId) whose surrogate record (FamSymSurrogate / FamilySurrogate) points back at it (m_elemId).
    Revit renames both halves together (VM twins j208/j210/j213/j237), so a pair whose names agree in the source must still agree."""
    nm, sur = {}, {}
    for (eid, c), r in recs.items():
        f = r.get('fields') or {}
        if c in ('FamSymSurrogate', 'FamilySurrogate'):
            m = re.search(r'EID\((\d+)\)', str(f.get('m_elemId')))
            if m and isinstance(f.get('m_name'), str): sur[eid] = (int(m.group(1)), f['m_name'])
            continue
        si = f.get('m_symbolInfo'); n = si.get('obj', {}).get('m_name') if isinstance(si, dict) and isinstance(si.get('obj'), dict) else f.get('m_name')
        if not isinstance(n, str): continue
        for k in ('m_partitionSurrogateId', 'm_surrogateId'):
            m = re.search(r'EID\((\d+)\)', str(f.get(k)))
            if m: nm[eid] = (int(m.group(1)), n); break
    return {a: [s, n, sur[s][1]] for a, (s, n) in nm.items() if s in sur and sur[s][0] == a}


def mirror_pairs(buf, reader_dir=None):
    """name-mirror pairs of a file (memoized by SHA-256; decoded on demand when the element snapshot came from the disk cache)"""
    h = hashlib.sha256(buf).hexdigest()
    if h in MIRRORS: return MIRRORS[h]
    reader_dir = reader_dir or os.environ.get('SAVEGATE_RVT_READER') or os.path.expanduser('~/rvt-research')
    if reader_dir not in sys.path: sys.path.insert(0, reader_dir)
    import rvt_xcache
    fd, p = tempfile.mkstemp(suffix='.rvt'); os.close(fd)
    try:
        with open(p, 'wb') as f: f.write(buf)
        MIRRORS[h] = _mirror_from_recs(rvt_xcache.get_x_ro(p)['recs'])
    finally: os.remove(p)
    while len(MIRRORS) > 8: MIRRORS.pop(next(iter(MIRRORS)))
    return MIRRORS[h]


def _geom_one(a):
    p, eid = a
    import rvt_geometry as G
    try:
        r = G.element_geometry(p, eid)
        return eid, '|' + json.dumps([r.get('class'), r.get('confidence'), r.get('bbox'), r.get('transform')], default=repr, sort_keys=True) + '|' + hashlib.sha1(json.dumps(r.get('solids'), default=repr, sort_keys=True).encode()).hexdigest()
    except MemoryError:      # c6x-opusfams 2026-11-26: the same '|ERR MemoryError' on both sides hid that element's geometry from the compare: fail the snapshot (save refuses as too big)
        raise
    except Exception as e:
        return eid, '|ERR ' + type(e).__name__


def _cache_path(buf, flags):
    base = env_dir('SAVEGATE_CACHE') or os.path.join(os.environ.get('XDG_CACHE_HOME', os.path.expanduser('~/.cache')), 'savegate')
    return os.path.join(base, 'elsnap', hashlib.sha256(buf).hexdigest()[:32] + flags + '.json')


def elements(buf, reader_dir=None, with_geometry=True, with_params=True, with_records=True):
    """Snapshot of every element; results are cached on disk by the SHA-256 of the file (a second Save of the same source, or the
    source of a chain of saves, costs nothing), geometry runs in SAVEGATE_RVT_WORKERS fork workers (default min(4, cpus))."""
    cp = _cache_path(buf, '%d%d%d' % (with_geometry, with_params, with_records))
    try: return {int(k): v for k, v in json.load(open(cp)).items()}
    except (OSError, ValueError): pass
    out = _elements(buf, reader_dir, with_geometry, with_params, with_records)
    try:
        os.makedirs(os.path.dirname(cp), exist_ok=True); t = cp + '.%d.tmp' % os.getpid()
        json.dump(out, open(t, 'w')); os.replace(t, cp)
        old = sorted((os.path.join(os.path.dirname(cp), f) for f in os.listdir(os.path.dirname(cp)) if f.endswith('.json')), key=os.path.getmtime)
        for f in old[:-8]: os.remove(f)        # keep the 8 newest snapshots
    except OSError: pass
    return out


def _geom_workers():
    """fork workers for the geometry pass: SAVEGATE_RVT_WORKERS, default min(4, cpus). Under a finite RLIMIT_AS (the rvt-ballet verification worker caps
    itself to the memory still free) the default is 1: every forked worker inherits the SAME cap, so 4 workers could take ~5x the budget computed for one
    process, and the cgroup OOM killer then kills the saving process (SIGKILL, no clean refusal) instead of the worker failing with MemoryError
    (c2x-opusadds 2026-12-03: set-string on a 28 MB Revit 2025 file under a 6 GB scope, killed in verify)."""
    v = os.environ.get('SAVEGATE_RVT_WORKERS')
    if v: return int(v)
    try:
        import resource
        if resource.getrlimit(resource.RLIMIT_AS)[0] != resource.RLIM_INFINITY: return 1
    except Exception: pass
    return min(4, os.cpu_count() or 1)


def _elements(buf, reader_dir=None, with_geometry=True, with_params=True, with_records=True):
    reader_dir = reader_dir or os.environ.get('SAVEGATE_RVT_READER') or os.path.expanduser('~/rvt-research')
    if reader_dir not in sys.path: sys.path.insert(0, reader_dir)
    import rvt_geometry as G
    fd, p = tempfile.mkstemp(suffix='.rvt'); os.close(fd)
    try:
        with open(p, 'wb') as f: f.write(buf)
        idx = G.file_geometry_index(p)
        out = {}
        geo = {}
        if with_geometry:
            n = _geom_workers()
            if n > 1 and len(idx) > 200 and hasattr(os, 'fork'):
                import multiprocessing as mp
                from concurrent.futures import ProcessPoolExecutor
                # c6x-opusfams 2026-11-26: Pool.imap_unordered waits FOREVER when a worker dies abruptly (memory cap, guard kill, segfault): an RVT
                # save hung > 1 h with nothing written. ProcessPoolExecutor raises BrokenProcessPool instead, so the snapshot fails and the save refuses.
                with ProcessPoolExecutor(n, mp_context=mp.get_context('fork')) as pool:
                    geo = dict(pool.map(_geom_one, [(p, e) for e in idx], chunksize=64))
            else:
                geo = dict(_geom_one((p, e)) for e in idx)
        for eid, cls in idx.items():
            out[eid] = str(cls) + geo.get(eid, '')
        if with_records:    # every decoded record field per element (text notes, tags and other classes without geometry or parameters)
            import rvt_xcache
            x = rvt_xcache.get_x_ro(p); acc = {}
            MIRRORS[hashlib.sha256(buf).hexdigest()] = _mirror_from_recs(x['recs'])      # c4x-opusyears 221: same decode, no second pass
            while len(MIRRORS) > 8: MIRRORS.pop(next(iter(MIRRORS)))
            for (eid, c), r in x['recs'].items():
                acc.setdefault(eid, []).append((c, hashlib.sha1(repr(r.get('fields')).encode()).hexdigest()))
            for eid, lst in acc.items():
                if eid in out: out[eid] += '|R' + hashlib.sha1(repr(sorted(lst)).encode()).hexdigest()
        if with_params:     # parameter values (stored + derived) per element: a parameter-only edit must show up too
            import rvt_params
            pr = rvt_params.params(p)
            for eid, d in pr.items():
                if eid in out: out[eid] += '|P' + hashlib.sha1(json.dumps(d, default=repr, sort_keys=True).encode()).hexdigest()
        return out
    finally:
        os.remove(p)
