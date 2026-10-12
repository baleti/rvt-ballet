"""Persistent artefact cache: ~/.cache/rvt-sheets/<key>/ with
  doc.json            sheet/view summary (+ which artefacts exist)
  sheet_<id>.svg      full sheets           view_<id>.svg   views
  thumb_<kind>_<id>.png  320 px thumbnails  meta.json       file, key parts, timings
key = sha1(file content sha1 | reader version | rvtsheets version | SETTINGS_VERSION): any change of the file, the reader (~/rvt-research
rvt*.py, g103_get.py, json tables) or this package's code gives a new directory (old ones can be deleted freely).
~/.cache/rvt-sheets/READY.json lists prepared files (warm)."""
import os, json, glob, hashlib, time, subprocess, shutil

ROOT = os.environ.get('RVT_SHEETS_CACHE', os.path.expanduser('~/.cache/rvt-sheets'))
HERE = os.path.dirname(os.path.abspath(__file__))
READER_DIR = os.environ.get('RVT_READER_DIR', os.path.expanduser('~/rvt-research'))
SETTINGS_VERSION = '1'          # bump when output-affecting settings change (pixel sizes, tolerances...)


def _hash_files(files):
    h = hashlib.sha1()
    for f in sorted(files):
        try: h.update(os.path.basename(f).encode()); h.update(open(f, 'rb').read())
        except OSError: pass
    return h.hexdigest()[:12]


def code_version():
    return _hash_files(glob.glob(os.path.join(HERE, '*.py')) + glob.glob(os.path.join(HERE, 'data', '*.json')))


def reader_version():
    return _hash_files(glob.glob(os.path.join(READER_DIR, 'rvt*.py')) + glob.glob(os.path.join(READER_DIR, 'g103_get.py'))
                       + glob.glob(os.path.join(READER_DIR, '*_names.json')))


def file_hash(path):
    """content sha1, memoised per (path, size, mtime) in ROOT/filehash.json"""
    os.makedirs(ROOT, exist_ok=True)
    idx_fn = os.path.join(ROOT, 'filehash.json')
    try: idx = json.load(open(idx_fn))
    except Exception: idx = {}
    st = os.stat(path); k = '%s|%d|%d' % (os.path.abspath(path), st.st_size, int(st.st_mtime))
    if k in idx: return idx[k]
    h = hashlib.sha1()
    with open(path, 'rb') as fh:
        for b in iter(lambda: fh.read(1 << 22), b''): h.update(b)
    idx[k] = h.hexdigest()
    tmp = idx_fn + '.%d' % os.getpid(); json.dump(idx, open(tmp, 'w')); os.replace(tmp, idx_fn)
    return idx[k]


class Cache:
    def __init__(self, path):
        self.path = os.path.abspath(path)
        self.parts = {'file': file_hash(self.path), 'reader': reader_version(), 'code': code_version(), 'settings': SETTINGS_VERSION}
        self.key = hashlib.sha1(json.dumps(self.parts, sort_keys=True).encode()).hexdigest()[:16]
        self.dir = os.path.join(ROOT, self.key); os.makedirs(self.dir, exist_ok=True)

    def fn(self, name): return os.path.join(self.dir, name)
    def has(self, name): return os.path.exists(self.fn(name))
    def read(self, name, mode='r'): return open(self.fn(name), mode).read()

    def write(self, name, data):
        tmp = self.fn(name) + '.%d.tmp' % os.getpid()
        with open(tmp, 'wb' if isinstance(data, bytes) else 'w') as fh: fh.write(data)
        os.replace(tmp, self.fn(name))

    def doc(self):
        try: return json.loads(self.read('doc.json'))
        except Exception: return None

    def thumb(self, kind, eid, width=320):
        """PNG thumbnail of a cached SVG (rsvg-convert); None when unavailable"""
        src = self.fn('%s_%d.svg' % (kind, eid)); dst = 'thumb_%s_%d.png' % (kind, eid)
        if self.has(dst): return self.fn(dst)
        if not os.path.exists(src) or not shutil.which('rsvg-convert'): return None
        try:
            subprocess.run(['rsvg-convert', '-w', str(width), '-b', 'white', src, '-o', self.fn(dst) + '.tmp'], check=True, timeout=120, capture_output=True)
            os.replace(self.fn(dst) + '.tmp', self.fn(dst)); return self.fn(dst)
        except Exception: return None


def mark_ready(cache, summary, seconds, port=8810):
    fn = os.path.join(ROOT, 'READY.json')
    try: ready = json.load(open(fn))
    except Exception: ready = {}
    ready[cache.path] = {'key': cache.key, 'parts': cache.parts, 'sheets': len(summary['sheets']), 'views': len(summary['views']),
                         'warm_seconds': round(seconds, 1), 'prepared': time.strftime('%Y-%m-%d %H:%M:%S'),
                         'demo': '%s serve %s --port %d' % (os.path.join(os.path.dirname(HERE), 'rvt-sheets'), cache.path, port)}
    tmp = fn + '.%d' % os.getpid(); json.dump(ready, open(tmp, 'w'), indent=1); os.replace(tmp, fn)
