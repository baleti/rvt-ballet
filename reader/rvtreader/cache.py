"""Optional capped LRU sidecar cache of extraction results, keyed by content hash + mode + reader version. Off unless used.
    c = Cache('~/.cache/rvtreader', max_mb=200); res, code = c.extract(path)
Entries are one small JSON file each; on every put the oldest-used entries are evicted until the total is under the cap. Never raises on cache problems."""
import json, os, tempfile
from . import __version__
from .catalog import sha1_of


class Cache:
    def __init__(self, directory, max_mb=200):
        self.dir = os.path.expanduser(directory); self.max = int(max_mb * 1048576)
        try: os.makedirs(self.dir, exist_ok=True)
        except OSError: pass

    def key(self, path, text_only):
        return '%s-%d-%s-v%s.json' % (sha1_of(path), int(bool(text_only)), 'rvt', __version__)

    def get(self, path, text_only=False):
        fn = os.path.join(self.dir, self.key(path, text_only))
        try:
            with open(fn, encoding='utf-8') as fh: d = json.load(fh)
            os.utime(fn)   # LRU: a hit refreshes the use time
            d['file'] = path
            return d['res'], d['code']
        except Exception:
            return None

    def put(self, path, res, code, text_only=False):
        try:
            fn = os.path.join(self.dir, self.key(path, text_only))
            fd, tmp = tempfile.mkstemp(dir=self.dir, suffix='.tmp')
            with os.fdopen(fd, 'w', encoding='utf-8') as fh: json.dump(dict(res=res, code=code), fh, ensure_ascii=False)
            os.replace(tmp, fn); self.evict()
        except Exception:
            pass

    def evict(self):
        ents = []
        for n in os.listdir(self.dir):
            if n.endswith('.json'):
                st = os.stat(os.path.join(self.dir, n)); ents.append((st.st_mtime, st.st_size, n))
        total = sum(e[1] for e in ents)
        for mt, sz, n in sorted(ents):
            if total <= self.max: break
            try: os.remove(os.path.join(self.dir, n)); total -= sz
            except OSError: pass

    def extract(self, path, **kw):
        text_only = False
        hit = self.get(path, text_only)
        if hit: return hit
        from .api import extract_isolated
        res, code = extract_isolated(path, **kw)
        if code in (0, 3): self.put(path, res, code, text_only)   # errors/timeouts are not cached
        return res, code
